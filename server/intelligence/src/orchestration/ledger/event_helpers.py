"""Execution event append, history, live publication, and log queries."""
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from src.contracts.v1 import (
    ExecutionEvent,
)

logger = logging.getLogger("mensetsu.orchestration.ledger")


def _event_severity(event_type: str) -> str:
    """Map an event type to the log severity used for its mirrored log line.

    Args:
        event_type: Dotted event type such as ``task.failed``.

    Returns:
        ``error`` for failed events, ``warn`` for retrying/cancelled events,
        ``debug`` for agent activity, and ``info`` otherwise.
    """
    if event_type.endswith(".failed"):
        return "error"
    if event_type.endswith((".retrying", ".cancelled")):
        return "warn"
    if event_type == "agent.activity":
        return "debug"
    return "info"


def _describe_event(event_type: str, data: dict[str, Any]) -> str:
    """Build a human-readable one-line summary of an event payload.

    Picks the most specific subject and detail fields available in ``data``.

    Args:
        event_type: Dotted event type included as the summary prefix.
        data: Event payload used to locate subject and detail fields.

    Returns:
        The event type, optional subject, and detail joined by ``" | "``;
        detail is truncated to 500 characters.
    """
    subject = (
        data.get("tool_name")
        or data.get("agent_id")
        or data.get("assigned_agent")
        or data.get("task_id")
        or data.get("execution_id")
        or ""
    )
    detail = (
        data.get("error")
        or data.get("description")
        or data.get("output_summary")
        or data.get("summary")
        or data.get("objective")
        or data.get("reason")
        or ""
    )
    parts = [event_type]
    if subject:
        parts.append(str(subject))
    if detail:
        parts.append(str(detail)[:500])
    return " | ".join(parts)


EventPublisher = Callable[[str, str], Awaitable[None]]
_event_publisher: EventPublisher | None = None


def set_event_publisher(publisher: EventPublisher | None) -> None:
    """Install or clear the process-wide live event publisher.

    Args:
        publisher: Callable receiving ``(run_id, serialized_event)``, or None
            to disable live publication.
    """
    global _event_publisher
    _event_publisher = publisher


async def publish_committed_event(evt: ExecutionEvent) -> None:
    """Publish a committed event to subscribers without failing the append.

    Publication is best effort: when no publisher is configured it is a no-op,
    and publisher errors are logged and swallowed because the event is already
    durable in history.

    Args:
        evt: Event that was committed and should be broadcast.
    """
    publisher = _event_publisher
    if publisher is None:
        return
    try:
        await publisher(evt.run_id, evt.model_dump_json())
    except Exception as pe:
        logger.warning(
            f"Live publish failed for {evt.type} seq={evt.seq} (history replay still has it): {pe}"
        )




