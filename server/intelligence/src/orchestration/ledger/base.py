"""Shared primitives for the SurrealDB ledger repository."""
import asyncio
import logging
import random
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from src.db.client import SurrealDirectClient, SurrealQueryError

logger = logging.getLogger("mensetsu.orchestration.ledger")


def extract_rows(res: Any) -> list[dict[str, Any]]:
    """Flatten SurrealDB query results into a list of row dictionaries.

    SurrealDB returns one envelope per statement, each with a ``result``
    list. Non-list payloads, non-dict rows, and error envelopes are ignored.

    Args:
        res: Raw decoded response from :meth:`SurrealDirectClient.execute_query`.

    Returns:
        All row dictionaries across the statement results, in order.
    """
    rows: list[dict[str, Any]] = []
    for item in res if isinstance(res, list) else []:
        if isinstance(item, dict) and isinstance(item.get("result"), list):
            rows.extend(r for r in item["result"] if isinstance(r, dict))
    return rows


class LedgerHostStub:
    """Typing-only mixin host declaring shared ledger repository methods."""

    if TYPE_CHECKING:
        db: SurrealDirectClient

        def _row_to_run(self, row: dict[str, Any]) -> Any: ...
        async def get_workflow_run(self, run_id: str) -> Any: ...
        async def get_task(self, run_id: str, task_id: str) -> Any: ...
        async def save_task(self, task: Any) -> Any: ...
        async def list_events(self, run_id: str, after_seq: int = 0) -> Any: ...
        async def list_tasks(self, run_id: str) -> Any: ...
        async def list_delegations(self, run_id: str) -> Any: ...
        async def get_artifact(self, artifact_id: str) -> Any: ...
        def _normalize_id(self, value: Any, prefix: str = "") -> str: ...
        def _extract_rows(self, res: Any) -> list[dict[str, Any]]: ...
        def __getattr__(self, name: str) -> Any: ...


_EVENT_APPEND_LOCKS: WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[str, asyncio.Lock]
] = WeakKeyDictionary()


def event_append_lock(run_id: str) -> asyncio.Lock:
    """Return the per-run lock serializing in-process event appends.

    Concurrent transactions that increment ``workflow_run.last_seq`` contend on
    the same record. Serializing them in-process prevents SurrealDB lock waits
    from timing out before its conflict error can be retried; cross-process
    contention still goes through ``retry_on_write_conflict``.
    """
    loop = asyncio.get_running_loop()
    locks = _EVENT_APPEND_LOCKS.get(loop)
    if locks is None:
        locks = {}
        _EVENT_APPEND_LOCKS[loop] = locks
    lock = locks.get(run_id)
    if lock is None:
        lock = asyncio.Lock()
        locks[run_id] = lock
    return lock


WRITE_CONFLICT_MARKERS = ("can be retried", "transaction conflict")
PROGRESS_RETRY_ATTEMPTS = 5
DYNAMIC_EXPANDABLE_PHASES = ("running", "planning", "executing_plan")


def is_write_conflict(err: BaseException) -> bool:
    """Detect a retryable SurrealDB transaction write conflict.

    Args:
        err: Exception raised by a ledger query.

    Returns:
        True only for :class:`SurrealQueryError` whose message contains a
        known conflict marker ("can be retried" / "transaction conflict").
    """
    text = str(err).lower()
    return isinstance(err, SurrealQueryError) and any(m in text for m in WRITE_CONFLICT_MARKERS)


async def retry_on_write_conflict(operation, description: str, attempts: int):
    """Run an async ledger operation, retrying transient write conflicts.

    Each retry waits a random 20-200 ms to break contention between workers.
    Non-conflict errors and the final attempt are re-raised unchanged; a
    conflict that survives every attempt is logged before propagation.

    Args:
        operation: Zero-argument async callable performing the write.
        description: Operation label used in logs and error messages.
        attempts: Maximum number of invocations (at least 1).

    Returns:
        The value returned by the first successful invocation.

    Raises:
        Exception: The last write conflict if all attempts fail, or any
            non-conflict exception immediately.
        RuntimeError: If the loop ends without returning (defensive guard).
    """
    for attempt in range(1, attempts + 1):
        try:
            return await operation()
        except Exception as e:
            if not is_write_conflict(e) or attempt == attempts:
                if is_write_conflict(e):
                    logger.error(
                        f"{description}: write conflict persisted after {attempts} attempts: {e}"
                    )
                raise
            await asyncio.sleep(random.uniform(0.02, 0.2))
    raise RuntimeError(f"{description}: retry loop exited without result")


RUN_STATUSES = ("pending", "running", "completed", "failed", "cancelled")
TERMINAL_RUN_STATUSES = frozenset({"completed", "failed", "cancelled"})
NON_TERMINAL_RUN_STATUSES = tuple(
    status for status in RUN_STATUSES if status not in TERMINAL_RUN_STATUSES
)
TERMINAL_TASK_STATUSES = frozenset({"completed", "blocked", "cancelled", "skipped"})


WORKFLOW_RUN_ALLOWED_FIELDS = {
    "workflow_id",
    "workflow_name",
    "type",
    "status",
    "current_phase",
    "plan_revision",
    "final_revisions_used",
    "final_revision_target",
    "progress",
    "last_seq",
    "started_at",
    "completed_at",
    "duration_ms",
    "error_message",
    "degraded",
    "degraded_reasons",
}


class IdempotencyConflict(Exception):
    """An idempotency key was reused for a different create-run request."""


class FinalRevisionConflict(RuntimeError):
    """A run already reserved its single final revision for another stage."""


LOGGED_EVENT_DOMAINS = {"workflow", "task", "agent", "tool", "delegation", "advisor"}


class RepositoryBase:
    def __init__(self, db_client: SurrealDirectClient | None = None):
        """Initialize the repository, creating a default client when omitted.

        Args:
            db_client: Client to use; a new :class:`SurrealDirectClient` is
                constructed when ``None`` (for example in production wiring).
        """
        self.db = db_client or SurrealDirectClient()
