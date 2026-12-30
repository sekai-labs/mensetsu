"""Workflow run persistence and progress tracking."""
from typing import Any

from src.contracts.v1 import (
    RunsPageResponse,
    WorkflowRun,
)
from src.orchestration.id_validator import validate_id

from .base import LedgerHostStub


class RunQueriesMixin(LedgerHostStub):
    async def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        """Fetch a workflow run by id.

        Args:
            run_id: Id of the run, optionally prefixed with ``workflow_run:``.

        Returns:
            The run with record prefixes stripped, or None when absent.
        """
        clean_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM type::record('workflow_run', $run_id);"
        res = await self.db.execute_query(query, vars={"run_id": clean_id})
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    rows = item["result"]
                    if rows and isinstance(rows, list):
                        row = dict(rows[0])
                        if "workspace_id" in row and isinstance(row["workspace_id"], str):
                            row["workspace_id"] = row["workspace_id"].replace("workspace:", "")
                        if "id" in row and isinstance(row["id"], str):
                            row["id"] = row["id"].replace("workflow_run:", "")
                        return WorkflowRun.model_validate(row)
        return None

    async def list_workflow_runs(
        self,
        workspace_id: str | None = None,
        status: str | None = None,
        run_type: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> RunsPageResponse:
        """List workflow runs with optional filters, newest first.

        Args:
            workspace_id: Optional workspace id filter.
            status: Optional exact status filter.
            run_type: Optional run type filter.
            limit: Maximum number of runs to return.
            cursor: Id of the last run of the previous page, or None for the
                first page.

        Returns:
            A page whose ``next_cursor`` is set only when more items exist.

        Raises:
            ValueError: If ``cursor`` does not identify an existing run.
        """
        conditions = []
        clean_cursor = validate_id(cursor, "cursor") if cursor else None
        fetch_limit = limit + 1
        vars_payload: dict[str, Any] = {
            "limit": fetch_limit,
            "cursor": clean_cursor,
        }

        if workspace_id:
            clean_ws = validate_id(workspace_id, "workspace_id")
            conditions.append("workspace_id = type::record('workspace', $workspace_id)")
            vars_payload["workspace_id"] = clean_ws
        if status:
            conditions.append("status = $status")
            vars_payload["status"] = status
        if run_type:
            conditions.append("type = $run_type")
            vars_payload["run_type"] = run_type
        if clean_cursor:
            cursor_result = await self.db.execute_query(
                "SELECT id, created_at FROM ONLY type::record('workflow_run', $cursor);",
                vars={"cursor": clean_cursor},
            )
            cursor_rows = cursor_result[-1].get("result") if cursor_result else None
            if not cursor_rows:
                raise ValueError("Invalid run cursor.")

        conditions.append(
            "($cur = NONE OR created_at < $cur.created_at OR "
            "(created_at = $cur.created_at AND id < $cur.id))"
        )
        query = (
            "LET $cur = IF !$cursor { NONE } ELSE {\n"
            "    (SELECT id, created_at FROM ONLY type::record('workflow_run', $cursor))\n"
            "};\n"
            "SELECT * FROM workflow_run WHERE "
            + " AND ".join(conditions)
            + " ORDER BY created_at DESC, id DESC LIMIT $limit;"
        )
        res = await self.db.execute_query(query, vars=vars_payload)
        rows = (res[-1].get("result") or []) if isinstance(res, list) and res else []
        has_more = len(rows) > limit
        items: list[WorkflowRun] = []
        for raw in rows[:limit]:
            row = dict(raw)
            if "workspace_id" in row and isinstance(row["workspace_id"], str):
                row["workspace_id"] = row["workspace_id"].replace("workspace:", "")
            if "id" in row and isinstance(row["id"], str):
                row["id"] = row["id"].replace("workflow_run:", "")
            items.append(WorkflowRun.model_validate(row))
        return RunsPageResponse(
            items=items,
            next_cursor=items[-1].id if has_more and items else None,
        )


    async def delete_workflow_run(self, run_id: str) -> bool:
        """Delete a workflow run and all of its associated ledger records.

        Args:
            run_id: Run identifier (with or without ``workflow_run:`` prefix).

        Returns:
            ``True`` when the deletion query executes.
        """
        clean_run = validate_id(run_id, "run_id")
        vars_payload = {"run_id": clean_run}
        for table in (
            "tool_invocation",
            "delegated_to",
            "artifact",
            "execution_event",
            "execution_log",
            "evidence_chunk",
            "agent_execution",
            "workflow_task",
        ):
            await self.db.execute_query(
                f"DELETE {table} WHERE run_id = type::record('workflow_run', $run_id) OR run_id = $run_id;",
                vars=vars_payload,
            )
        await self.db.execute_query(
            "DELETE type::record('workflow_run', $run_id);",
            vars=vars_payload,
        )
        return True
