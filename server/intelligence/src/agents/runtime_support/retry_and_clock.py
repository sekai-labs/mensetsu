"""LLM configuration scope, retry policy, and execution budget primitives."""
import asyncio
import contextlib
import contextvars

import openai
from langchain.agents.middleware import wrap_model_call

from src.orchestration import limits as limits_module

from .context_vars import logger
from .recovery_errors import (
    LLM_MAX_SERVER_RETRY_AFTER_S,
    LLM_RETRY_DELAYS_S,
    LLM_RETRYABLE_STATUS,
)


def is_retryable_llm_error(err: BaseException) -> bool:
    """Decide whether an LLM call failure is worth retrying.

    Timeouts, connection failures and rate limits are retryable; status errors
    are retryable only for known transient codes or server-side 5xx responses.

    Args:
        err: Exception raised by the model call.

    Returns:
        True when the same request has a reasonable chance of succeeding.
    """
    if isinstance(err, (asyncio.TimeoutError, TimeoutError, openai.APITimeoutError, openai.APIConnectionError)):
        return True
    if isinstance(err, openai.RateLimitError):
        return True
    if isinstance(err, openai.APIStatusError):
        return err.status_code in LLM_RETRYABLE_STATUS or err.status_code >= 500
    return False


def llm_retry_delay(err: BaseException, default_delay: float) -> float:
    """Choose the backoff delay, honoring a bounded server Retry-After header.

    The server value only wins when it is positive and within
    ``LLM_MAX_SERVER_RETRY_AFTER_S``; otherwise the configured default is used.

    Args:
        err: Exception raised by the model call.
        default_delay: Fallback delay in seconds.

    Returns:
        Seconds to wait before retrying.
    """
    response = getattr(err, "response", None)
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("retry-after") if hasattr(headers, "get") else None
    try:
        server_delay = float(raw) if raw is not None else None
    except ValueError:
        server_delay = None
    if server_delay is not None and 0 < server_delay <= LLM_MAX_SERVER_RETRY_AFTER_S:
        return max(server_delay, default_delay)
    return default_delay


def build_llm_retry_middleware(label: str):
    """Create a model-call middleware that retries transient LLM failures.

    Retries follow ``LLM_RETRY_DELAYS_S`` and pause the execution budget clock
    while backing off so retries do not consume the agent's active time.

    Args:
        label: Agent/execution label used in warning logs.

    Returns:
        A ``wrap_model_call`` middleware callable.
    """
    @wrap_model_call
    async def llm_retry_middleware(request, handler):
        """Retry the wrapped model call until success or a non-retryable error.

        Args:
            request: Model call request passed through to ``handler``.
            handler: Next middleware/handler in the chain.

        Returns:
            The model response from the first successful attempt.

        Raises:
            Exception: The original error when it is non-retryable or retries
                are exhausted.
        """
        for attempt, delay in enumerate((*LLM_RETRY_DELAYS_S, None), start=1):
            try:
                return await handler(request)
            except Exception as llm_err:
                if delay is None or not is_retryable_llm_error(llm_err):
                    raise
                wait_s = llm_retry_delay(llm_err, delay)
                logger.warning(
                    f"{label}: model call attempt {attempt} failed "
                    f"({llm_err.__class__.__name__}: {str(llm_err)[:200]}); retrying in {wait_s:.0f}s"
                )
                with budget_pause("llm retry backoff"):
                    await asyncio.sleep(wait_s)
        raise RuntimeError("Unreachable model retry loop")

    return llm_retry_middleware


class ExecutionBudgetClock:
    def __init__(self, label: str, budget_s: float):
        """Initialize an unstarted active-time budget clock.

        The clock tracks elapsed wall time minus explicitly paused intervals so
        waits for provider slots and retry backoff do not consume the budget.

        Args:
            label: Execution label used in log messages.
            budget_s: Allowed active seconds before the deadline expires.
        """
        self.label = label
        self.budget_s = budget_s
        self.timeout_cm: asyncio.Timeout | None = None
        self.started: float | None = None
        self.excluded_by_reason: dict[str, float] = {}
        self._pause_depth = 0
        self._pause_started: float | None = None
        self._pause_reason = ""

    def start(self, timeout_cm: asyncio.Timeout) -> None:
        """Attach the deadline context and record the start time.

        Args:
            timeout_cm: Living ``asyncio.Timeout`` whose deadline is rescheduled
                while the clock is paused.
        """
        self.timeout_cm = timeout_cm
        self.started = asyncio.get_running_loop().time()

    @property
    def excluded_s(self) -> float:
        """Total paused seconds accumulated across all pause reasons.

        Returns:
            Sum of the per-reason excluded durations.
        """
        return sum(self.excluded_by_reason.values())

    def active_elapsed_s(self) -> float:
        """Return non-paused elapsed time since the clock started.

        Includes any currently open pause interval, which is subtracted but not
        yet recorded in ``excluded_by_reason``.

        Returns:
            Active seconds, never negative; zero before ``start`` is called.
        """
        if self.started is None:
            return 0.0
        now = asyncio.get_running_loop().time()
        paused_now = now - self._pause_started if self._pause_started is not None else 0.0
        return max(0.0, now - self.started - self.excluded_s - paused_now)

    def remaining_s(self) -> float:
        """Return the active-time budget left, possibly negative.

        Returns:
            ``budget_s`` minus the active elapsed seconds.
        """
        return self.budget_s - self.active_elapsed_s()

    @contextlib.contextmanager
    def paused(self, reason: str):
        """Suspend the deadline while the caller performs excluded work.

        Pauses nest: only the outermost entry reschedules the timeout, and the
        resumed deadline is pushed out by the total paused duration.

        Args:
            reason: Pause category recorded in ``excluded_by_reason``.

        Yields:
            Control back to the caller while the clock is paused.
        """
        loop = asyncio.get_running_loop()
        cm = self.timeout_cm
        if self._pause_depth == 0:
            self._pause_started = loop.time()
            self._pause_reason = reason
            if cm is not None and cm.when() is not None and not cm.expired():
                cm.reschedule(None)
        self._pause_depth += 1
        try:
            yield
        finally:
            self._pause_depth -= 1
            if self._pause_depth == 0 and self._pause_started is not None:
                waited = loop.time() - self._pause_started
                outer_reason = self._pause_reason
                self._pause_started = None
                self.excluded_by_reason[outer_reason] = self.excluded_by_reason.get(outer_reason, 0.0) + waited
                if cm is not None and not cm.expired():
                    cm.reschedule(loop.time() + max(0.0, self.remaining_s()))
                if waited >= 1.0:
                    logger.info(f"{self.label}: {outer_reason} took {waited:.1f}s; deadline paused for it")


current_budget_clock_var: contextvars.ContextVar[ExecutionBudgetClock | None] = contextvars.ContextVar(
    "current_budget_clock", default=None
)


def budget_pause(reason: str):
    """Pause the ambient execution budget clock, if one is bound.

    Args:
        reason: Pause category passed to the clock.

    Returns:
        The clock's pause context manager, or a no-op context when no clock is
        active in this context.
    """
    clock = current_budget_clock_var.get()
    return clock.paused(reason) if clock is not None else contextlib.nullcontext()


def build_provider_slot_middleware(provider: str):
    """Create middleware that serializes calls through a provider slot limiter.

    Waiting for a slot is wrapped in a budget pause, so concurrency throttling
    does not count against the agent's active time.

    Args:
        provider: Provider key used to select the slot limiter.

    Returns:
        A ``wrap_model_call`` middleware callable.
    """
    @wrap_model_call
    async def provider_slot_middleware(request, handler):
        """Acquire a provider slot and forward the model call.

        Args:
            request: Model call request passed through to ``handler``.
            handler: Next middleware/handler in the chain.

        Returns:
            The wrapped model response.
        """
        async with limits_module.agent_limits.provider_slot(provider, wait_scope=lambda: budget_pause("provider slot wait")):
            return await handler(request)

    return provider_slot_middleware
