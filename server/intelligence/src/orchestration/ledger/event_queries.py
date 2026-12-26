"""Execution event append, history, live publication, and log queries."""
import logging
from typing import Any

from pydantic import TypeAdapter

from src.contracts.v1 import (
    EventsHistoryPageResponse,
    ExecutionEvent,
    LogEntry,
    LogsPageResponse,
)
from src.orchestration.id_validator import validate_id

from .base import LedgerHostStub

logger = logging.getLogger("mensetsu.orchestration.ledger")


class EventQueriesMixin(LedgerHostStub):
    async def get_events_history(
        self, run_id: str, after_seq: int = 0, limit: int = 50
    ) -> EventsHistoryPageResponse:
        """Return events for a run after a given sequence number.

        Args:
            run_id: Id of the workflow run to query.
            after_seq: Return only events with a strictly greater sequence.
            limit: Maximum number of events to return.

        Returns:
            The page of events plus the run's current ``last_seq``;
            ``next_after_seq`` is set only when a full page was returned.
        """
        clean_run_id = validate_id(run_id, "run_id")
        query = """
        SELECT * FROM execution_event 
        WHERE run_id = type::record('workflow_run', $run_id) AND seq > $after_seq 
        ORDER BY seq ASC LIMIT $limit;
        """
        res = await self.db.execute_query(
            query, vars={"run_id": clean_run_id, "after_seq": after_seq, "limit": limit}
        )
        events: list[ExecutionEvent] = []
        adapter = TypeAdapter(ExecutionEvent)
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        row = dict(r)
                        row.pop("id", None)
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        events.append(adapter.validate_python(row))

        run = await self.get_workflow_run(clean_run_id)
        last_seq = run.last_seq if run else 0
        next_after_seq = events[-1].seq if len(events) == limit else None
        return EventsHistoryPageResponse(
            events=events, next_after_seq=next_after_seq, last_seq=last_seq
        )

    async def get_logs_page(
        self,
        run_id: str,
        cursor: str | None = None,
        limit: int = 50,
        severity: str | None = None,
        task_id: str | None = None,
        execution_id: str | None = None,
    ) -> LogsPageResponse:
        """Return one ascending page of execution logs for a run.

        Args:
            run_id: Id of the workflow run to query.
            cursor: Id of the last log of the previous page, or None for the
                first page.
            limit: Maximum number of entries to return.
            severity: Optional severity filter.
            task_id: Optional task id filter.
            execution_id: Optional execution id filter.

        Returns:
            A page whose ``next_cursor`` is set only when more entries exist.
        """
        clean_run_id = validate_id(run_id, "run_id")
        conditions = ["run_id = type::record('workflow_run', $run_id)"]
        vars_payload: dict[str, Any] = {"run_id": clean_run_id, "limit": limit + 1}

        if severity:
            conditions.append("severity = $severity")
            vars_payload["severity"] = severity
        if task_id:
            conditions.append("task_id = $task_id")
            vars_payload["task_id"] = task_id
        if execution_id:
            conditions.append("execution_id = $execution_id")
            vars_payload["execution_id"] = execution_id
        if cursor:
            conditions.append("id > type::record('execution_log', $cursor)")
            vars_payload["cursor"] = int(cursor)

        where_clause = " AND ".join(conditions)
        query = (
            "SELECT * FROM execution_log WHERE " + where_clause + " ORDER BY id ASC LIMIT $limit;"
        )
        res = await self.db.execute_query(query, vars=vars_payload)
        items: list[LogEntry] = []
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for idx, r in enumerate(item["result"]):
                        row = dict(r)
                        raw_id = row.get("id", idx + 1)
                        if isinstance(raw_id, str):
                            str_id = raw_id.replace("execution_log:", "")
                        else:
                            str_id = str(raw_id)
                        row["id"] = str_id
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        items.append(LogEntry.model_validate(row))

        next_cursor = None
        if len(items) > limit:
            items = items[:limit]
            next_cursor = str(items[-1].id)

        return LogsPageResponse(items=items, next_cursor=next_cursor)
