"""Agent execution writes and status transitions."""
from src.contracts.v1 import AgentExecution
from src.orchestration.id_validator import validate_id

from .base import LedgerHostStub


class ExecutionWriteMixin(LedgerHostStub):
    async def save_agent_execution(self, execution: AgentExecution) -> None:
        """Upsert an agent execution snapshot and its status transitions.

        Ids are validated before interpolation. ``started_at`` is preserved
        on update (set on insert), terminal statuses stamp ``completed_at``
        and optionally the error, all other timestamps are bound parameters.

        Args:
            execution: Full execution record to persist.

        Raises:
            ValueError: If the execution or run id contains unsafe characters.
            SurrealQueryError: If the database write fails.
        """
        clean_id = validate_id(execution.id, "execution_id")
        clean_run_id = validate_id(execution.run_id, "run_id")

        query = """
        UPSERT type::record('agent_execution', $exec_id) SET
            run_id = type::record('workflow_run', $run_id),
            task_id = $task_id,
            parent_execution_id = $parent_execution_id,
            agent_id = $agent_id,
            objective = $objective,
            status = $status,
            delegation_depth = $delegation_depth,
            retries = $retries,
            child_execution_ids = $child_execution_ids,
            model_provider = $model_provider,
            model_name = $model_name,
            budgets = $budgets,
            budgets_used = $budgets_used,
            tool_call_count = $tool_call_count,
            notes = $notes,
            artifact_ids = $artifact_ids,
            public_summary = $public_summary;
        """
        vars_payload = {
            "exec_id": clean_id,
            "run_id": clean_run_id,
            "task_id": execution.task_id,
            "parent_execution_id": execution.parent_execution_id,
            "agent_id": execution.agent_id,
            "objective": execution.objective,
            "status": execution.status,
            "delegation_depth": execution.delegation_depth,
            "retries": execution.retries,
            "child_execution_ids": execution.child_execution_ids,
            "model_provider": execution.model_provider,
            "model_name": execution.model_name,
            "budgets": execution.budgets.model_dump(),
            "budgets_used": execution.budgets_used.model_dump(),
            "tool_call_count": execution.tool_call_count,
            "notes": [n.model_dump() for n in execution.notes],
            "artifact_ids": execution.artifact_ids,
            "public_summary": execution.public_summary,
        }
        if execution.started_at:
            query = query.replace(
                "public_summary = $public_summary;",
                "public_summary = $public_summary, started_at = started_at ?? type::datetime($started_at);",
            )
            vars_payload["started_at"] = execution.started_at.isoformat()
        else:
            query = query.replace(
                "public_summary = $public_summary;",
                "public_summary = $public_summary, started_at = started_at ?? time::now();",
            )

        if execution.status in ("completed", "failed", "cancelled"):
            if execution.completed_at:
                query = query.replace(
                    "started_at = ",
                    "completed_at = type::datetime($completed_at), started_at = ",
                    1,
                )
                vars_payload["completed_at"] = execution.completed_at.isoformat()
            else:
                query = query.replace(
                    "started_at = ", "completed_at = time::now(), started_at = ", 1
                )
        if execution.error is not None:
            query = query.replace("started_at = ", "error = $error, started_at = ", 1)
            vars_payload["error"] = execution.error
        await self.db.execute_query(query, vars=vars_payload)
