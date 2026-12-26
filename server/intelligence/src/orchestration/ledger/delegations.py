"""Delegation edge persistence and pagination."""
from src.contracts.v1 import Delegation, DelegationsPageResponse
from src.orchestration.id_validator import validate_id
from src.orchestration.sanitizer import sanitize_data

from .base import LedgerHostStub


class DelegationMixin(LedgerHostStub):
    async def save_delegation(self, delegation: Delegation) -> None:
        """Persist a delegation as a graph edge, creating or updating it.

        If an edge for the delegation id and run already exists, only mutable
        lifecycle fields (status, output artifacts, error, completion time) are
        updated; otherwise a new ``delegated_to`` edge is related between the
        parent and child executions.

        Args:
            delegation: Delegation payload; all referenced ids must be valid
                identifiers.

        Raises:
            ValueError: If any execution, run, or delegation id is invalid.
        """
        parent = validate_id(delegation.parent_execution_id, "parent_execution_id")
        child = validate_id(delegation.child_execution_id, "child_execution_id")
        clean_run_id = validate_id(delegation.run_id, "run_id")
        clean_del_id = validate_id(delegation.id, "delegation_id")

        check_q = "SELECT * FROM delegated_to WHERE delegation_id = $del_id AND run_id = type::record('workflow_run', $run_id);"
        existing = await self.db.execute_query(
            check_q, vars={"del_id": clean_del_id, "run_id": clean_run_id}
        )
        has_edge = bool(isinstance(existing, list) and existing and existing[-1].get("result"))

        if not has_edge:
            create_q = """
            LET $parent_rec = type::record('agent_execution', $parent_id);
            LET $child_rec = type::record('agent_execution', $child_id);
            LET $run_rec = type::record('workflow_run', $run_id);
            LET $edge_data = {
                delegation_id: $delegation_id,
                run_id: $run_rec,
                parent_execution_id: $parent_id,
                child_execution_id: $child_id,
                parent_agent_id: $parent_agent_id,
                child_agent_id: $child_agent_id,
                delegation_task_id: $delegation_task_id,
                objective: $objective,
                reason: $reason,
                depth: $depth,
                status: $status,
                input_artifact_ids: $input_artifact_ids,
                output_artifact_ids: $output_artifact_ids,
                created_at: time::now()
            };
            RELATE $parent_rec -> delegated_to -> $child_rec CONTENT $edge_data;
            """
            create_vars = {
                "parent_id": parent,
                "child_id": child,
                "run_id": clean_run_id,
                "delegation_id": clean_del_id,
                "parent_agent_id": delegation.parent_agent_id,
                "child_agent_id": delegation.child_agent_id,
                "delegation_task_id": delegation.delegation_task_id,
                "objective": delegation.objective,
                "reason": delegation.reason,
                "depth": delegation.depth,
                "status": delegation.status,
                "input_artifact_ids": delegation.input_artifact_ids,
                "output_artifact_ids": delegation.output_artifact_ids,
            }
            await self.db.execute_query(create_q, vars=create_vars)
        else:
            update_q = """
            UPDATE delegated_to SET
                status = $status,
                output_artifact_ids = $output_artifact_ids,
                error = $error,
                completed_at = (IF $status IN ['completed', 'failed', 'rejected'] THEN time::now() ELSE completed_at END)
            WHERE delegation_id = $delegation_id AND run_id = type::record('workflow_run', $run_id);
            """
            update_vars = {
                "status": delegation.status,
                "output_artifact_ids": delegation.output_artifact_ids,
                "error": sanitize_data(delegation.error) if delegation.error else None,
                "delegation_id": clean_del_id,
                "run_id": clean_run_id,
            }
            await self.db.execute_query(update_q, vars=update_vars)

    async def list_delegations_for_run(self, run_id: str) -> list[Delegation]:
        """Return every delegation edge recorded for a run.

        Args:
            run_id: Id of the workflow run to query.

        Returns:
            Validated delegations; an empty list when none exist.
        """
        clean_run_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM delegated_to WHERE run_id = type::record('workflow_run', $run_id);"
        res = await self.db.execute_query(query, vars={"run_id": clean_run_id})
        delegations = []
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        if isinstance(r, dict):
                            row = dict(r)
                            row["id"] = row.get("delegation_id") or row.get("id", "").replace(
                                "delegated_to:", "del_"
                            )
                            if "run_id" in row and isinstance(row["run_id"], str):
                                row["run_id"] = row["run_id"].replace("workflow_run:", "")
                            row.pop("in", None)
                            row.pop("out", None)
                            row.pop("delegation_id", None)
                            delegations.append(Delegation.model_validate(row))
        return delegations

    async def list_delegations_page(
        self, run_id: str, cursor: str | None, limit: int
    ) -> DelegationsPageResponse:
        """Return one cursor-paginated page of delegations for a run.

        Pages are ordered by ``created_at`` and delegation id descending. The
        cursor is the id of the last item from the previous page.

        Args:
            run_id: Id of the workflow run to query.
            cursor: Delegation id to continue after, or None for the first
                page.
            limit: Maximum number of items; must be between 1 and 100.

        Returns:
            A page whose ``next_cursor`` is set only when more items exist.

        Raises:
            ValueError: If ``limit`` is out of range or ``cursor`` does not
                identify a delegation in the run.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Delegation page limit must be between 1 and 100.")
        clean_run_id = validate_id(run_id, "run_id")
        clean_cursor = validate_id(cursor, "delegation cursor") if cursor else None
        if clean_cursor:
            cursor_result = await self.db.execute_query(
                """
                SELECT delegation_id FROM delegated_to
                WHERE run_id = type::record('workflow_run', $run_id)
                  AND delegation_id = $cursor;
                """,
                vars={"cursor": clean_cursor, "run_id": clean_run_id},
            )
            cursor_rows = cursor_result[-1].get("result") if cursor_result else None
            if not cursor_rows:
                raise ValueError("Invalid delegation cursor.")
        res = await self.db.execute_query(
            """
                LET $cur = IF !$cursor { NONE } ELSE {
                    (SELECT delegation_id, created_at FROM delegated_to
                     WHERE run_id = type::record('workflow_run', $run_id)
                       AND delegation_id = $cursor)
                };
                SELECT * FROM delegated_to
                WHERE run_id = type::record('workflow_run', $run_id)
                  AND ($cur = NONE OR created_at < $cur.created_at OR
                       (created_at = $cur.created_at AND delegation_id < $cur.delegation_id))
                ORDER BY created_at DESC, delegation_id DESC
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
            row["id"] = row.get("delegation_id") or str(row.get("id", "")).replace(
                "delegated_to:", "del_"
            )
            if isinstance(row.get("run_id"), str):
                row["run_id"] = row["run_id"].replace("workflow_run:", "")
            row.pop("in", None)
            row.pop("out", None)
            row.pop("delegation_id", None)
            items.append(Delegation.model_validate(row))
        return DelegationsPageResponse(
            items=items,
            next_cursor=items[-1].id if has_more and items else None,
        )
