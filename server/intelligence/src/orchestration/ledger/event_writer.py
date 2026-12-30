"""Execution event append, history, live publication, and log queries."""
import logging
import time
import uuid
from typing import Any, cast

from pydantic import TypeAdapter

from src.contracts.v1 import (
    ExecutionEvent,
)
from src.orchestration.id_validator import validate_id
from src.orchestration.ledger.base import (
    LOGGED_EVENT_DOMAINS,
    LedgerHostStub,
    event_append_lock,
    retry_on_write_conflict,
)
from src.orchestration.sanitizer import sanitize_data

from .event_helpers import _describe_event, _event_severity, publish_committed_event

logger = logging.getLogger("mensetsu.orchestration.ledger")


class EventWriterMixin(LedgerHostStub):
    async def append_event_transactional(
        self,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
        task_id: str | None = None,
        execution_id: str | None = None,
        parent_execution_id: str | None = None,
        tool_invocation_id: str | None = None,
        correlation_id: str | None = None,
        trace_id: str | None = None,
        event_id: str | None = None,
        max_retries: int = 30,
    ) -> ExecutionEvent:
        """Append an event transactionally, then publish and mirror it to logs.

        The event is persisted first; live publication and execution-log
        mirroring happen only for newly created events and never roll back the
        committed event. Log mirroring failures are logged and ignored.

        Args:
            run_id: Id of the workflow run receiving the event.
            event_type: Dotted event type, e.g. ``task.completed``.
            payload: Event payload; pydantic models are dumped before storage.
            task_id: Optional related task id.
            execution_id: Optional related agent execution id.
            parent_execution_id: Optional parent execution id.
            tool_invocation_id: Optional related tool invocation id.
            correlation_id: Optional correlation id for tracing.
            trace_id: Optional distributed trace id.
            event_id: Optional caller-supplied idempotency key; when the append
                fails, an existing event with this id is returned instead.
            max_retries: Attempts allowed for write-conflict retries.

        Returns:
            The committed event (existing one when a duplicate id is detected).

        Raises:
            ValueError: If ``run_id`` is not a valid identifier.
            RuntimeError: If the append transaction commits without returning
                the event row.
        """
        evt, created = await self._append_event(
            run_id=run_id,
            event_type=event_type,
            payload=payload,
            task_id=task_id,
            execution_id=execution_id,
            parent_execution_id=parent_execution_id,
            tool_invocation_id=tool_invocation_id,
            correlation_id=correlation_id,
            trace_id=trace_id,
            event_id=event_id,
            max_retries=max_retries,
        )
        if not created:
            return evt
        await publish_committed_event(evt)
        if event_type.split(".")[0] in LOGGED_EVENT_DOMAINS:
            model_dump = getattr(payload, "model_dump", None)
            data = cast(dict[str, Any], model_dump()) if callable(model_dump) else dict(payload)
            try:
                await self.append_execution_log(
                    run_id=run_id,
                    message=_describe_event(event_type, data),
                    severity=_event_severity(event_type),
                    component=event_type.split(".")[0],
                    task_id=task_id,
                    execution_id=execution_id,
                    tool_invocation_id=tool_invocation_id,
                    duration_ms=data.get("duration_ms"),
                    attributes={"event_type": event_type, "seq": evt.seq},
                    seq=evt.seq,
                )
            except Exception as log_err:
                logger.warning(f"Failed to write execution log for {event_type}: {log_err}")
        return evt

    async def _append_event(
        self,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
        task_id: str | None = None,
        execution_id: str | None = None,
        parent_execution_id: str | None = None,
        tool_invocation_id: str | None = None,
        correlation_id: str | None = None,
        trace_id: str | None = None,
        event_id: str | None = None,
        max_retries: int = 30,
    ) -> tuple[ExecutionEvent, bool]:
        """Persist an event and allocate its sequence within the run.

        Retries on write conflicts; if the caller supplied an ``event_id`` and
        the append ultimately fails, an already-stored event with that id is
        returned to make the operation idempotent.

        Args:
            run_id: Id of the workflow run receiving the event.
            event_type: Dotted event type.
            payload: Event payload, sanitized before storage.
            task_id: Optional related task id.
            execution_id: Optional related agent execution id.
            parent_execution_id: Optional parent execution id.
            tool_invocation_id: Optional related tool invocation id.
            correlation_id: Optional correlation id for tracing.
            trace_id: Optional distributed trace id.
            event_id: Optional idempotency key; generated when omitted.
            max_retries: Attempts allowed for write-conflict retries.

        Returns:
            Tuple of the event and whether it was newly created; False means a
            pre-existing event with the same id was found.

        Raises:
            ValueError: If ``run_id`` is not a valid identifier.
            RuntimeError: If the append transaction commits without returning
                the event row.
        """
        clean_run_id = validate_id(run_id, "run_id")
        model_dump = getattr(payload, "model_dump", None)
        raw_payload = model_dump() if callable(model_dump) else dict(payload)
        sanitized_payload = sanitize_data(raw_payload)

        async def attempt_append() -> ExecutionEvent:
            """Run one append transaction attempt and validate its row.

            Returns:
                The newly committed event.

            Raises:
                RuntimeError: If the transaction result contains no event row.
            """
            event_content = {
                "schema_version": "1.0",
                "event_id": event_id or f"evt_{uuid.uuid4().hex}",
                "type": event_type,
                "payload": sanitized_payload,
            }
            if task_id is not None:
                event_content["task_id"] = task_id
            if execution_id is not None:
                event_content["execution_id"] = execution_id
            if parent_execution_id is not None:
                event_content["parent_execution_id"] = parent_execution_id
            if tool_invocation_id is not None:
                event_content["tool_invocation_id"] = tool_invocation_id
            if correlation_id is not None:
                event_content["correlation_id"] = correlation_id
            if trace_id is not None:
                event_content["trace_id"] = trace_id

            set_items = [f"{k} = ${k}" for k in event_content.keys()]
            set_items.append("run_id = type::record('workflow_run', $run_id)")
            set_items.append("seq = $seq")
            set_items.append("ts = time::now()")

            vars_payload = dict(event_content)
            vars_payload["run_id"] = clean_run_id

            set_items_str = ", ".join(set_items)
            txn_query = (
                "BEGIN TRANSACTION;\n"
                "LET $r = (UPDATE type::record('workflow_run', $run_id) SET last_seq += 1, updated_at = time::now() RETURN AFTER);\n"
                "LET $seq = (IF array::len($r) > 0 THEN $r[0].last_seq ELSE 1 END);\n"
                "LET $rec_id = string::concat($run_id, '_', type::string($seq));\n"
                "UPSERT type::record('execution_event', $rec_id) SET "
                + set_items_str
                + " RETURN AFTER;\n"
                "COMMIT TRANSACTION;\n"
            )
            res = await self.db.execute_query(txn_query, vars=vars_payload)
            for item in res:
                rows = item.get("result") if isinstance(item, dict) else None
                if (
                    isinstance(rows, list)
                    and rows
                    and isinstance(rows[0], dict)
                    and "seq" in rows[0]
                    and "type" in rows[0]
                ):
                    row = dict(rows[0])
                    row.pop("id", None)
                    if "run_id" in row and isinstance(row["run_id"], str):
                        row["run_id"] = row["run_id"].replace("workflow_run:", "")
                    return TypeAdapter(ExecutionEvent).validate_python(row)
            raise RuntimeError(
                f"Event append transaction for run {clean_run_id} committed without returning the event row"
            )

        async with event_append_lock(clean_run_id):
            try:
                event = await retry_on_write_conflict(
                    attempt_append,
                    f"event append for {clean_run_id}",
                    attempts=max_retries,
                )
                return event, True
            except Exception:
                if event_id is None:
                    raise
                results = await self.db.execute_query(
                    "SELECT * FROM execution_event WHERE event_id = $event_id LIMIT 1;",
                    vars={"event_id": event_id},
                )
                for item in results:
                    rows = item.get("result") if isinstance(item, dict) else None
                    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                        row = dict(rows[0])
                        row.pop("id", None)
                        if isinstance(row.get("run_id"), str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        return TypeAdapter(ExecutionEvent).validate_python(row), False
                raise

    async def append_execution_log(
        self,
        run_id: str,
        message: str,
        severity: str = "info",
        component: str = "orchestration",
        task_id: str | None = None,
        execution_id: str | None = None,
        tool_invocation_id: str | None = None,
        duration_ms: float | None = None,
        error_category: str | None = None,
        attributes: dict[str, Any] | None = None,
        seq: int | None = None,
    ) -> None:
        """Append a sanitized execution log entry for a run.

        Optional fields are only written when provided; invalid severities are
        coerced to ``info``.

        Args:
            run_id: Id of the workflow run receiving the log.
            message: Log message; sanitized before storage.
            severity: One of ``debug``, ``info``, ``warn``, or ``error``.
            component: Component that produced the entry.
            task_id: Optional related task id.
            execution_id: Optional related agent execution id.
            tool_invocation_id: Optional related tool invocation id.
            duration_ms: Optional operation duration in milliseconds.
            error_category: Optional error classification.
            attributes: Optional structured attributes; sanitized on write.
            seq: Optional event sequence to associate with the entry.
        """
        clean_run_id = validate_id(run_id, "run_id")
        clean_msg = sanitize_data(message)
        clean_attrs = sanitize_data(attributes or {})

        query = """
        CREATE type::record('execution_log', $log_id) SET
            run_id = type::record('workflow_run', $run_id),
            message = $message,
            severity = $severity,
            component = $component,
            attributes = $attributes,
            ts = time::now();
        """
        vars_payload = {
            "log_id": time.time_ns() // 1000 * 1000 + uuid.uuid4().int % 1000,
            "run_id": clean_run_id,
            "message": clean_msg,
            "severity": severity if severity in ("debug", "info", "warn", "error") else "info",
            "component": component,
            "attributes": clean_attrs,
        }
        if seq is not None:
            query = query.replace("ts = time::now();", "seq = $seq, ts = time::now();")
            vars_payload["seq"] = int(seq)
        if task_id:
            query = query.replace("ts = time::now();", "task_id = $task_id, ts = time::now();")
            vars_payload["task_id"] = task_id
        if execution_id:
            query = query.replace(
                "ts = time::now();", "execution_id = $execution_id, ts = time::now();"
            )
            vars_payload["execution_id"] = execution_id
        if tool_invocation_id:
            query = query.replace(
                "ts = time::now();", "tool_invocation_id = $tool_invocation_id, ts = time::now();"
            )
            vars_payload["tool_invocation_id"] = tool_invocation_id
        if duration_ms is not None:
            query = query.replace(
                "ts = time::now();", "duration_ms = $duration_ms, ts = time::now();"
            )
            vars_payload["duration_ms"] = float(duration_ms)
        if error_category:
            query = query.replace(
                "ts = time::now();", "error_category = $error_category, ts = time::now();"
            )
            vars_payload["error_category"] = error_category

        await self.db.execute_query(query, vars=vars_payload)

