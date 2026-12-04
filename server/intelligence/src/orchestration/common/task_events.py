"""Task lifecycle event emitters shared by orchestration workflows."""
from typing import Any

from src.contracts.v1 import TaskFailedPayload, WorkflowTask


def _task_failed_payload(task: WorkflowTask, error: str) -> dict[str, Any]:
    """Serialize the canonical failed-task payload for event persistence.

    Args:
        task: Task whose id and current attempt are reported.
        error: Error message recorded with the failure.

    Returns:
        JSON-ready payload produced by ``TaskFailedPayload``.
    """
    return TaskFailedPayload(
        task_id=task.id,
        attempt=task.attempt,
        error=error,
    ).model_dump()


async def emit_task_started(
    ledger: Any,
    run_id: str,
    task_id: str,
    attempt: int,
    assigned_agent: str,
) -> None:
    """Append a ``task.started`` lifecycle event to the run ledger.

    Args:
        ledger: Ledger exposing ``append_event_transactional``.
        run_id: Workflow run receiving the event.
        task_id: Task that began executing.
        attempt: One-based attempt number.
        assigned_agent: Agent id that claimed the task.
    """
    await ledger.append_event_transactional(
        run_id=run_id,
        event_type="task.started",
        task_id=task_id,
        payload={
            "task_id": task_id,
            "attempt": attempt,
            "assigned_agent": assigned_agent,
        },
    )


async def emit_task_completed(
    ledger: Any,
    run_id: str,
    task_id: str,
    duration_ms: float,
    output_summary: str,
) -> None:
    """Append a ``task.completed`` event with timing and a summary.

    Args:
        ledger: Ledger exposing ``append_event_transactional``.
        run_id: Workflow run receiving the event.
        task_id: Task that completed.
        duration_ms: Wall-clock execution time in milliseconds.
        output_summary: Short human-readable result description.
    """
    await ledger.append_event_transactional(
        run_id=run_id,
        event_type="task.completed",
        task_id=task_id,
        payload={
            "task_id": task_id,
            "duration_ms": duration_ms,
            "output_summary": output_summary,
        },
    )


async def emit_task_retrying(
    ledger: Any,
    run_id: str,
    task_id: str,
    next_attempt: int,
    delay_ms: int,
    mode: str | None = None,
) -> None:
    """Append a ``task.retrying`` event describing the next scheduled attempt.

    Args:
        ledger: Ledger exposing ``append_event_transactional``.
        run_id: Workflow run receiving the event.
        task_id: Task being retried.
        next_attempt: Attempt number that will be executed next.
        delay_ms: Backoff delay before that attempt, in milliseconds.
        mode: Optional retry mode label (for example ``transient``); omitted
            from the payload when ``None``.
    """
    payload: dict[str, Any] = {
        "task_id": task_id,
        "next_attempt": next_attempt,
        "delay_ms": delay_ms,
    }
    if mode is not None:
        payload["mode"] = mode
    await ledger.append_event_transactional(
        run_id=run_id,
        event_type="task.retrying",
        task_id=task_id,
        payload=payload,
    )


async def emit_task_failed(
    ledger: Any,
    run_id: str,
    task_id: str,
    attempt: int,
    error: str,
    can_retry: bool = False,
) -> None:
    """Append a ``task.failed`` event, recording whether retry is possible.

    Args:
        ledger: Ledger exposing ``append_event_transactional``.
        run_id: Workflow run receiving the event.
        task_id: Task that failed.
        attempt: Attempt number that failed.
        error: Error message to surface to observers.
        can_retry: Whether scheduling policy may retry the task.
    """
    await ledger.append_event_transactional(
        run_id=run_id,
        event_type="task.failed",
        task_id=task_id,
        payload={
            "task_id": task_id,
            "attempt": attempt,
            "error": error,
            "can_retry": can_retry,
        },
    )


async def emit_task_blocked(
    ledger: Any,
    run_id: str,
    task_id: str,
    blocked: dict[str, Any],
    attempt: int,
    can_retry: bool = False,
) -> None:
    """Append a ``task.blocked`` event merging structured block details.

    Args:
        ledger: Ledger exposing ``append_event_transactional``.
        run_id: Workflow run receiving the event.
        task_id: Task that is blocked.
        blocked: Structured reason payload (e.g. missing inputs or approval).
        attempt: Attempt number at which the task blocked.
        can_retry: Whether the task may resume after the block is resolved.
    """
    await ledger.append_event_transactional(
        run_id=run_id,
        event_type="task.blocked",
        task_id=task_id,
        payload={
            **blocked,
            "task_id": task_id,
            "attempt": attempt,
            "can_retry": can_retry,
        },
    )
