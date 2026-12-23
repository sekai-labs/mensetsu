"""Task-row and lifecycle-event helpers shared by orchestration nodes."""
from typing import Any

from src.contracts.v1 import WorkflowTask
from src.orchestration.common.task_events import (
    emit_task_blocked,
    emit_task_completed,
    emit_task_failed,
    emit_task_started,
)


async def begin_task(
    ledger: Any,
    run_id: str,
    task: WorkflowTask,
    agent_id: str,
) -> int:
    """Assign the next attempt, persist the running task, and emit ``task.started``."""
    attempt = await ledger.next_task_attempt(run_id, task.id)
    task.attempt = attempt
    await ledger.save_task(task)
    await emit_task_started(ledger, run_id, task.id, attempt, agent_id)
    return attempt


async def complete_task(
    ledger: Any,
    run_id: str,
    task: WorkflowTask,
    execution: Any | None,
    duration_ms: float,
    output_summary: str,
    output_data: dict[str, Any] | None = None,
) -> None:
    """Persist a completed task and emit ``task.completed``."""
    task.status = "completed"
    if output_data is not None:
        task.output_data = output_data
    if execution is not None:
        if isinstance(execution, (list, tuple)):
            task.execution_ids.extend(item.id for item in execution)
        else:
            task.execution_ids.append(execution.id)
    await ledger.save_task(task)
    await emit_task_completed(ledger, run_id, task.id, duration_ms, output_summary)


async def block_task(
    ledger: Any,
    run_id: str,
    task: WorkflowTask,
    blocked: dict[str, Any],
    attempt: int,
) -> None:
    """Persist a genuinely blocked task and emit ``task.blocked``."""
    task.status = "blocked"
    task.error = f"blocked: {blocked['reason']}"
    existing_output = task.output_data if isinstance(task.output_data, dict) else {}
    task.output_data = {**existing_output, "blocked": blocked}
    await ledger.save_task(task)
    await emit_task_blocked(ledger, run_id, task.id, blocked, attempt)


async def fail_task(
    ledger: Any,
    run_id: str,
    task: WorkflowTask,
    attempt: int,
    error: str,
    *,
    can_retry: bool = False,
    output_data: dict[str, Any] | None = None,
    status: str = "failed",
) -> None:
    """Persist a terminal failure (or timeout) and emit ``task.failed``."""
    task.status = status  # type: ignore[assignment]
    task.error = error
    if output_data is not None:
        existing_output = task.output_data if isinstance(task.output_data, dict) else {}
        task.output_data = {**existing_output, **output_data}
    await ledger.save_task(task)
    await emit_task_failed(ledger, run_id, task.id, attempt, error, can_retry)
