"""Agent execution reads and cursor pagination."""
from src.contracts.v1 import AgentExecution, AgentExecutionsPageResponse
from src.orchestration.id_validator import validate_id

from .base import LedgerHostStub


class ExecutionReadMixin(LedgerHostStub):
    async def get_agent_execution(self, run_id: str, execution_id: str) -> AgentExecution | None:
        """Fetch a single agent execution scoped to its run.

        Args:
            run_id: Id of the workflow run the execution belongs to.
            execution_id: Id of the agent execution to fetch.

        Returns:
            The execution, or None when it does not exist in that run.
        """
        clean_id = validate_id(execution_id, "execution_id")
        clean_run_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM type::record('agent_execution', $exec_id) WHERE run_id = type::record('workflow_run', $run_id);"
        res = await self.db.execute_query(query, vars={"exec_id": clean_id, "run_id": clean_run_id})
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    rows = item["result"]
                    if rows and isinstance(rows, list):
                        row = dict(rows[0])
                        row["id"] = row.get("id", "").replace("agent_execution:", "")
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        return AgentExecution.model_validate(row)
        return None

    async def list_agent_executions_for_run(self, run_id: str) -> list[AgentExecution]:
        """Return every agent execution recorded for a run.

        Args:
            run_id: Id of the workflow run to query.

        Returns:
            Validated executions; an empty list when none exist.
        """
        clean_run_id = validate_id(run_id, "run_id")
        query = (
            "SELECT * FROM agent_execution WHERE run_id = type::record('workflow_run', $run_id);"
        )
        res = await self.db.execute_query(query, vars={"run_id": clean_run_id})
        if isinstance(res, list) and res:
            items = []
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        row = dict(r)
                        row["id"] = row.get("id", "").replace("agent_execution:", "")
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        items.append(AgentExecution.model_validate(row))
            return items
        return []

    async def list_agent_executions_page(
        self, run_id: str, cursor: str | None, limit: int
    ) -> AgentExecutionsPageResponse:
        """Return one cursor-paginated page of agent executions for a run.

        Pages are ordered by ``started_at`` and id descending. The cursor is the
        id of the last item from the previous page.

        Args:
            run_id: Id of the workflow run to query.
            cursor: Execution id to continue after, or None for the first page.
            limit: Maximum number of items; must be between 1 and 100.

        Returns:
            A page whose ``next_cursor`` is set only when more items exist.

        Raises:
            ValueError: If ``limit`` is out of range or ``cursor`` does not
                identify an execution in the run.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Agent page limit must be between 1 and 100.")
        clean_run_id = validate_id(run_id, "run_id")
        clean_cursor = validate_id(cursor, "execution cursor") if cursor else None
        if clean_cursor:
            cursor_result = await self.db.execute_query(
                """
                SELECT id FROM ONLY type::record('agent_execution', $cursor)
                WHERE run_id = type::record('workflow_run', $run_id);
                """,
                vars={"cursor": clean_cursor, "run_id": clean_run_id},
            )
            cursor_rows = cursor_result[-1].get("result") if cursor_result else None
            if not cursor_rows:
                raise ValueError("Invalid execution cursor.")
        res = await self.db.execute_query(
            """
                LET $cur = IF !$cursor { NONE } ELSE {
                    (SELECT id, started_at FROM ONLY type::record('agent_execution', $cursor)
                     WHERE run_id = type::record('workflow_run', $run_id))
                };
                SELECT * FROM agent_execution
                WHERE run_id = type::record('workflow_run', $run_id)
                  AND ($cur = NONE OR started_at < $cur.started_at OR
                       (started_at = $cur.started_at AND id < $cur.id))
                ORDER BY started_at DESC, id DESC
                LIMIT $limit;
            """,
            vars={
                "run_id": clean_run_id,
                "cursor": clean_cursor,
                "limit": limit + 1,
            },
        )
        rows = (res[-1].get("result") or []) if isinstance(res, list) and res else []
        has_more = len(rows) > limit
        items = []
        for raw in rows[:limit]:
            row = dict(raw)
            row["id"] = str(row.get("id", "")).replace("agent_execution:", "")
            if isinstance(row.get("run_id"), str):
                row["run_id"] = row["run_id"].replace("workflow_run:", "")
            items.append(AgentExecution.model_validate(row))
        return AgentExecutionsPageResponse(
            items=items,
            next_cursor=items[-1].id if has_more and items else None,
        )
