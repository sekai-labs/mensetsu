import asyncio
import contextlib
import contextvars
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable

logger = logging.getLogger("mensetsu.orchestration.limits")

WAIT_NOTICE_S = 1.0

holding_execution_slot: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "holding_execution_slot", default=False
)

WaitCallback = Callable[[str], Awaitable[None]]


def env_limit(name: str, default: int) -> int:
    """Read a positive integer limit from the environment.

    Args:
        name: Environment variable name.
        default: Value returned when the variable is unset or blank.

    Returns:
        The configured limit, or ``default``.

    Raises:
        ValueError: If the value is not an integer or is less than 1.
    """
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    value = int(raw)
    if value < 1:
        raise ValueError(f"{name} must be >= 1, got {value}")
    return value


def registry_agent_limit(agent_id: str) -> int:
    """Look up an agent's configured maximum concurrency in the registry.

    Args:
        agent_id: Registered agent identifier.

    Returns:
        The agent's ``max_concurrency`` value.

    Raises:
        KeyError: If the agent id is not present in the registry.
    """
    from src.agents.registry import registry

    return registry.get(agent_id).max_concurrency


def provider_key(model: object) -> str:
    """Build a stable concurrency key for an LLM client instance.

    Groups clients by concrete class and API base URL so that separate model
    instances pointing at the same provider share the inflight limit.

    Args:
        model: Client object exposing an optional ``openai_api_base``.

    Returns:
        Key of the form ``ClassName:base_url`` (base URL may be empty).
    """
    base_url = getattr(model, "openai_api_base", None) or ""
    return f"{type(model).__name__}:{base_url}"


class RunSlot:
    def __init__(self, limit: int):
        """Create a per-run concurrency slot.

        ``users`` is a reference count of coroutines currently using the slot,
        so the owning map entry can be dropped once the last user releases it.

        Args:
            limit: Maximum concurrent executions allowed for the run.
        """
        self.semaphore = asyncio.Semaphore(limit)
        self.users = 0


async def acquire_with_notice(
    sem: asyncio.Semaphore, label: str, on_wait: WaitCallback | None, notice_after_s: float
) -> None:
    """Acquire a semaphore, optionally firing a notice after a wait.

    When the semaphore is free, or no wait callback is given, acquisition is
    immediate. Otherwise a background timer invokes ``on_wait(label)`` once the
    wait exceeds ``notice_after_s``; callback failures are logged, not raised.

    Args:
        sem: Semaphore to acquire.
        label: Human-readable scope description passed to the callback.
        on_wait: Optional async callback invoked when the wait is long.
        notice_after_s: Seconds to wait before invoking the callback.
    """
    if on_wait is None or not sem.locked():
        await sem.acquire()
        return
    fired = asyncio.Event()

    async def notice() -> None:
        """Fire the wait callback once the notice delay elapses.

        Marks the wait as notified and swallows callback errors so a failed
        notice cannot break semaphore acquisition.
        """
        await asyncio.sleep(notice_after_s)
        fired.set()
        try:
            await on_wait(label)
        except Exception as e:
            logger.warning(f"Execution slot wait notice failed ({label}): {e}")

    notice_task = asyncio.create_task(notice())
    try:
        await sem.acquire()
    except BaseException:
        notice_task.cancel()
        raise
    if fired.is_set():
        await notice_task
        return
    notice_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await notice_task


@contextlib.asynccontextmanager
async def held(
    sem: asyncio.Semaphore, label: str, on_wait: WaitCallback | None, notice_after_s: float
) -> AsyncIterator[None]:
    """Async context manager acquiring a semaphore and releasing it on exit.

    Args:
        sem: Semaphore to hold for the context body.
        label: Human-readable scope description passed to the wait callback.
        on_wait: Optional async callback invoked when acquisition waits.
        notice_after_s: Seconds to wait before invoking the callback.

    Yields:
        None once the semaphore has been acquired; it is always released.
    """
    await acquire_with_notice(sem, label, on_wait, notice_after_s)
    try:
        yield
    finally:
        sem.release()


class ConcurrencyLimits:
    def __init__(
        self,
        global_limit: int | None = None,
        per_run_limit: int | None = None,
        llm_inflight_limit: int | None = None,
        agent_limit: Callable[[str], int] | None = None,
        wait_notice_s: float = WAIT_NOTICE_S,
    ):
        """Configure global, per-run, LLM, and per-agent concurrency limits.

        Unset limits fall back to the corresponding environment variables or
        the built-in defaults. Semaphores are created lazily per event loop.

        Args:
            global_limit: Max concurrent executions across all runs.
            per_run_limit: Max concurrent executions within one run.
            llm_inflight_limit: Max concurrent in-flight LLM requests per
                provider key.
            agent_limit: Callable resolving an agent id to its max concurrency;
                defaults to the agent registry.
            wait_notice_s: Seconds to wait before emitting a wait notice.
        """
        self.global_limit = global_limit or env_limit("MAX_CONCURRENT_AGENTS", 8)
        self.per_run_limit = per_run_limit or env_limit("MAX_CONCURRENT_AGENTS_PER_RUN", 4)
        self.llm_inflight_limit = llm_inflight_limit or env_limit("LLM_MAX_INFLIGHT", 6)
        self.agent_limit = agent_limit or registry_agent_limit
        self.wait_notice_s = wait_notice_s
        self._loop: asyncio.AbstractEventLoop | None = None
        self._reset_state()

    def _reset_state(self) -> None:
        """Recreate all semaphores and drop per-run/agent/provider state.

        Called on construction and whenever the bound event loop changes,
        because asyncio primitives cannot be reused across loops.
        """
        self._global = asyncio.Semaphore(self.global_limit)
        self._runs: dict[str, RunSlot] = {}
        self._agents: dict[str, asyncio.Semaphore] = {}
        self._providers: dict[str, asyncio.Semaphore] = {}

    def _bind_loop(self) -> None:
        """Bind the limiter to the running event loop, resetting on change.

        Running in a different loop than the previously bound one recreates the
        semaphores so they are not shared across loops.
        """
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            self._loop = loop
            self._reset_state()

    def tracked_run_ids(self) -> list[str]:
        """Return the run ids that currently have active execution slots.

        Returns:
            Snapshot list of tracked run ids.
        """
        return list(self._runs)

    def _agent_semaphore(self, agent_id: str) -> tuple[asyncio.Semaphore, int]:
        """Get or create the concurrency semaphore for an agent.

        Args:
            agent_id: Agent identifier used to look up its limit.

        Returns:
            Tuple of the agent's semaphore and its resolved concurrency limit.
        """
        limit = self.agent_limit(agent_id)
        sem = self._agents.get(agent_id)
        if sem is None:
            sem = asyncio.Semaphore(limit)
            self._agents[agent_id] = sem
        return sem, limit

    def _claim_run_slot(self, run_id: str) -> RunSlot:
        """Get or create a run's slot and increment its user count.

        Args:
            run_id: Id of the run being entered.

        Returns:
            The run's slot, with its reference count incremented.
        """
        run_slot = self._runs.get(run_id)
        if run_slot is None:
            run_slot = RunSlot(self.per_run_limit)
            self._runs[run_id] = run_slot
        run_slot.users += 1
        return run_slot

    def _release_run_slot(self, run_id: str, run_slot: RunSlot) -> None:
        """Decrement a run slot's user count and drop it when unused.

        Args:
            run_id: Id of the run being exited.
            run_slot: Slot previously returned by ``_claim_run_slot``.
        """
        run_slot.users -= 1
        if run_slot.users == 0 and self._runs.get(run_id) is run_slot:
            del self._runs[run_id]

    @contextlib.asynccontextmanager
    async def execution_slot(
        self, run_id: str, agent_id: str, on_wait: WaitCallback | None = None
    ) -> AsyncIterator[None]:
        """Hold the global, per-run, and per-agent slots for an execution.

        Nested executions (already inside an execution slot in this context)
        only contend for the agent semaphore; otherwise the global and per-run
        slots are acquired too, in that order. The run slot's reference count is
        released on exit.

        Args:
            run_id: Id of the workflow run owning the execution.
            agent_id: Agent identifier whose concurrency limit applies.
            on_wait: Optional async callback invoked when a slot waits.

        Yields:
            None while the execution holds all applicable slots.
        """
        self._bind_loop()
        agent_sem, agent_max = self._agent_semaphore(agent_id)
        nested = holding_execution_slot.get()
        run_slot = None if nested else self._claim_run_slot(run_id)
        notice_s = self.wait_notice_s
        try:
            async with contextlib.AsyncExitStack() as stack:
                if run_slot is not None:
                    await stack.enter_async_context(
                        held(self._global, f"global limit {self.global_limit}", on_wait, notice_s)
                    )
                    await stack.enter_async_context(
                        held(
                            run_slot.semaphore,
                            f"per-run limit {self.per_run_limit}",
                            on_wait,
                            notice_s,
                        )
                    )
                await stack.enter_async_context(
                    held(agent_sem, f"{agent_id} limit {agent_max}", on_wait, notice_s)
                )
                token = holding_execution_slot.set(True)
                try:
                    yield
                finally:
                    holding_execution_slot.reset(token)
        finally:
            if run_slot is not None:
                self._release_run_slot(run_id, run_slot)

    @contextlib.asynccontextmanager
    async def provider_slot(
        self,
        provider: str,
        wait_scope: Callable[[], contextlib.AbstractContextManager] | None = None,
    ) -> AsyncIterator[None]:
        """Hold the in-flight LLM slot for one provider key.

        Args:
            provider: Provider key, typically from ``provider_key``.
            wait_scope: Optional context manager wrapped around a contended
                acquisition, e.g. to record a wait notice.

        Yields:
            None while the caller holds one of the provider's LLM slots.
        """
        self._bind_loop()
        sem = self._providers.get(provider)
        if sem is None:
            sem = asyncio.Semaphore(self.llm_inflight_limit)
            self._providers[provider] = sem
        if sem.locked() and wait_scope is not None:
            with wait_scope():
                await sem.acquire()
        else:
            await sem.acquire()
        try:
            yield
        finally:
            sem.release()


agent_limits = ConcurrencyLimits()
