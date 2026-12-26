"""Tool invocation persistence and pagination."""
from src.contracts.v1 import ToolInvocation, ToolInvocationsPageResponse
from src.orchestration.id_validator import validate_id
from src.orchestration.sanitizer import sanitize_data

from .base import LedgerHostStub


class ToolInvocationMixin(LedgerHostStub):
    async def save_tool_invocation(
        self, invocation: ToolInvocation, run_id: str | None = None
    ) -> None:
        """Upsert a tool invocation snapshot with sanitized error text.

        Ids are validated before interpolation. Terminal statuses stamp
        ``completed_at`` and any error is sanitized before binding. When a
        run id is supplied the record is linked to that workflow run.

        Args:
            invocation: Invocation record to persist.
            run_id: Optional run link to set on the record.

        Raises:
            ValueError: If any supplied id contains unsafe characters.
            SurrealQueryError: If the write fails.
        """
        clean_id = validate_id(invocation.id, "tool_id")
        clean_exec_id = validate_id(invocation.execution_id, "execution_id")

        query = """
        UPSERT type::record('tool_invocation', $tool_id) SET
            execution_id = $execution_id,
            tool_name = $tool_name,
            status = $status,
            duration_ms = $duration_ms,
            sanitized_input = $sanitized_input,
            output_summary = $output_summary,
            started_at = started_at ?? time::now();
        """
        vars_payload = {
            "tool_id": clean_id,
            "execution_id": clean_exec_id,
            "tool_name": invocation.tool_name,
            "status": invocation.status,
            "duration_ms": invocation.duration_ms,
            "sanitized_input": invocation.sanitized_input,
            "output_summary": invocation.output_summary,
        }
        if invocation.status in ("completed", "failed"):
            query = query.replace("started_at = ", "completed_at = time::now(), started_at = ")
        if invocation.error is not None:
            query = query.replace("started_at = ", "error = $error, started_at = ")
            vars_payload["error"] = sanitize_data(invocation.error)
        if run_id:
            clean_run_id = validate_id(run_id, "run_id")
            query = query.replace(
                "execution_id = $execution_id,",
                "run_id = type::record('workflow_run', $run_id), execution_id = $execution_id,",
            )
            vars_payload["run_id"] = clean_run_id
        await self.db.execute_query(query, vars=vars_payload)

    async def get_tool_invocation(self, run_id: str, tool_id: str) -> ToolInvocation | None:
        """Fetch a tool invocation by id, scoped to a run or unowned records.

        Args:
            run_id: Workflow run the invocation should belong to.
            tool_id: Tool invocation id.

        Returns:
            The matching validated invocation, or ``None`` if not found.

        Raises:
            ValueError: If either id contains unsafe characters.
        """
        clean_id = validate_id(tool_id, "tool_id")
        clean_run_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM type::record('tool_invocation', $tool_id) WHERE run_id = type::record('workflow_run', $run_id) OR run_id IS NONE;"
        res = await self.db.execute_query(query, vars={"tool_id": clean_id, "run_id": clean_run_id})
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    rows = item["result"]
                    if rows and isinstance(rows, list):
                        row = dict(rows[0])
                        row["id"] = row.get("id", "").replace("tool_invocation:", "")
                        row.pop("run_id", None)
                        return ToolInvocation.model_validate(row)
        return None

    async def list_tools_for_execution(
        self, execution_id: str, cursor: str | None = None, limit: int = 50
    ) -> ToolInvocationsPageResponse:
        """List tool invocations for an execution using cursor pagination.

        Fetches ``limit + 1`` rows to detect another page; the cursor is the
        id of the last returned item and must reference an existing record in
        the same execution.

        Args:
            execution_id: Agent execution whose invocations are listed.
            cursor: Optional id of the last item already seen.
            limit: Page size, 1-100.

        Returns:
            A page containing up to ``limit`` invocations and the next cursor
            (``None`` when no more rows exist).

        Raises:
            ValueError: If ``limit`` is out of range, the cursor is invalid or
                does not belong to the execution, or ids are unsafe.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Tool invocation page limit must be between 1 and 100.")
        clean_id = validate_id(execution_id, "execution_id")
        clean_cursor = validate_id(cursor, "tool cursor") if cursor else None
        if clean_cursor:
            cursor_result = await self.db.execute_query(
                """
                SELECT id FROM ONLY type::record('tool_invocation', $cursor)
                WHERE execution_id = $execution_id OR
                      execution_id = string::concat('agent_execution:', $execution_id);
                """,
                vars={"cursor": clean_cursor, "execution_id": clean_id},
            )
            cursor_rows = cursor_result[-1].get("result") if cursor_result else None
            if not cursor_rows:
                raise ValueError("Invalid tool invocation cursor.")
        res = await self.db.execute_query(
            """
                LET $cur = IF !$cursor { NONE } ELSE {
                    (SELECT id, started_at FROM ONLY type::record('tool_invocation', $cursor)
                     WHERE execution_id = $execution_id OR
                           execution_id = string::concat('agent_execution:', $execution_id))
                };
                SELECT * FROM tool_invocation
                WHERE (execution_id = $execution_id OR
                       execution_id = string::concat('agent_execution:', $execution_id))
                  AND ($cur = NONE OR started_at < $cur.started_at OR
                       (started_at = $cur.started_at AND id < $cur.id))
                ORDER BY started_at DESC, id DESC
                LIMIT $limit;
            """,
            vars={
                "execution_id": clean_id,
                "cursor": clean_cursor,
                "limit": limit + 1,
            },
        )
        rows = (res[-1].get("result") or []) if isinstance(res, list) and res else []
        has_more = len(rows) > limit
        items = []
        for raw in rows[:limit]:
            row = dict(raw)
            row["id"] = str(row.get("id", "")).replace("tool_invocation:", "")
            row.pop("run_id", None)
            items.append(ToolInvocation.model_validate(row))
        return ToolInvocationsPageResponse(
            items=items,
            next_cursor=items[-1].id if has_more and items else None,
        )
