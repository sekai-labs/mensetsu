"""Bounded per-task attempt lifecycle shared by orchestration nodes.

Every task gets: one ``task.started``, one ``task.retrying`` per failed bounded
attempt (with optional recovery/reflection mode), and exactly one terminal event.
The last permitted attempt is a permission-bounded reflection attempt when
``reflection_on_final`` is set; the runtime, not the prompt, enforces the grant.
"""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from src.agents.registry import AgentDefinition, registry
from src.agents.runtime_support import (
    FAILURE_TIMEOUT,
    AgentRecoveryContext,
    describe_blocked_outcome,
    failure_category_is_blocking,
)
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.retry import run_with_recovery
from src.orchestration.common.task_events import emit_task_retrying
from src.orchestration.common.task_lifecycle import (
    begin_task,
    block_task,
    fail_task,
)

T = TypeVar("T")

ExecuteTask = Callable[
    [int, "AgentRecoveryContext | None"], Awaitable[tuple[Any, T]]
]

logger = logging.getLogger("mensetsu.orchestration.task_runner")


@dataclass(slots=True)
class TaskRunOutcome(Generic[T]):
    """Outcome of a bounded task attempt loop."""

    succeeded: bool
    execution: Any | None
    output: T | None
    attempt: int
    failure: dict[str, Any] | None = None
    error: BaseException | None = None
    last_strategy: str | None = None

    @property
    def failure_is_blocking(self) -> bool:
        """Whether the recorded failure category requires human intervention.

        Returns:
            True when a failure exists and its category is blocking, else
            False (including when no failure was recorded).
        """
        return bool(self.failure and failure_category_is_blocking(self.failure["category"]))


async def run_task_attempts(
    *,
    ledger: Any,
    run_id: str,
    task: WorkflowTask,
    agent_id: str,
    execute: ExecuteTask[T],
    max_attempts: int = 2,
    definition: AgentDefinition | None = None,
    reflection_on_final: bool = True,
    emit_retry_mode: bool = False,
    log_label: str | None = None,
) -> TaskRunOutcome[T]:
    """Run an agent task with bounded retries, recovery hints, and one final reflection.

    On success the task row is left ``running`` with the winning ``attempt`` set;
    callers persist their domain-specific output via :func:`complete_task`.
    On terminal failure the task is persisted as ``blocked`` for actionable
    categories or ``failed`` for transient/timeout/provider/cancelled failures,
    matching the terminal event.
    """
    definition = definition or registry.get(agent_id)
    first_attempt = await begin_task(ledger, run_id, task, agent_id)
    label = log_label or f"Task {task.id} ({agent_id})"

    async def operation(
        offset: int, recovery_context: AgentRecoveryContext | None
    ) -> tuple[Any, T]:
        """Persist the attempt number, then execute one agent attempt.

        Args:
            offset: Zero-based retry offset within this bounded run.
            recovery_context: Recovery advice for this attempt, or None.

        Returns:
            Tuple of the execution record and the operation output.
        """
        task.attempt = first_attempt + offset
        await ledger.save_task(task)
        return await execute(task.attempt, recovery_context)

    async def on_retry(
        offset: int, error: BaseException, next_context: AgentRecoveryContext
    ) -> None:
        """Emit a retry event and back off before the next attempt.

        The retry delay grows linearly with the offset (1s, 2s, ...). The
        recovery mode is included in the event only when requested.

        Args:
            offset: Zero-based offset of the attempt that failed.
            error: Error raised by the failed attempt; logged for diagnosis.
            next_context: Recovery context prepared for the next attempt.
        """
        next_attempt = first_attempt + offset + 1
        delay_ms = 1000 * (offset + 1)
        logger.warning(f"{label} attempt {next_attempt - 1} failed: {error}")
        await emit_task_retrying(
            ledger,
            run_id,
            task.id,
            next_attempt,
            delay_ms,
            next_context.mode if emit_retry_mode else None,
        )
        await asyncio.sleep(delay_ms / 1000.0)

    outcome = await run_with_recovery(
        agent_id,
        operation,
        max_attempts=max_attempts,
        definition=definition,
        reflection_on_final=reflection_on_final,
        on_retry=on_retry,
    )

    if outcome.succeeded:
        execution, output = outcome.value  # type: ignore[misc]
        return TaskRunOutcome(
            succeeded=True,
            execution=execution,
            output=output,
            attempt=first_attempt + outcome.attempts - 1,
            last_strategy=outcome.last_strategy,
        )

    assert outcome.error is not None
    terminal_attempt = first_attempt + outcome.attempts - 1
    blocked = describe_blocked_outcome(
        agent_id,
        outcome.error,
        attempts=terminal_attempt,
        definition=definition,
        last_strategy=outcome.last_strategy,
    )
    if failure_category_is_blocking(blocked["category"]):
        logger.warning(f"{label} blocked ({blocked['category']}): {blocked['reason']}")
        await block_task(ledger, run_id, task, blocked, terminal_attempt)
    else:
        is_timeout = blocked["category"] == FAILURE_TIMEOUT
        terminal_status = "timeout" if is_timeout else "failed"
        logger.warning(
            f"{label} {terminal_status} ({blocked['category']}): {blocked['reason']}"
        )
        await fail_task(
            ledger,
            run_id,
            task,
            terminal_attempt,
            blocked["reason"],
            can_retry=False,
            output_data={"failure": blocked},
            status=terminal_status,
        )
    return TaskRunOutcome(
        succeeded=False,
        execution=None,
        output=None,
        attempt=terminal_attempt,
        failure=blocked,
        error=outcome.error,
        last_strategy=outcome.last_strategy,
    )
