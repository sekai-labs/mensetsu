"""Workflow task persistence."""
import logging

from src.contracts.v1 import WorkflowTask
from src.orchestration.id_validator import validate_id
from src.orchestration.ledger.base import (
    TERMINAL_TASK_STATUSES,
    LedgerHostStub,
    extract_rows,
)
from src.orchestration.sanitizer import sanitize_data

logger = logging.getLogger("mensetsu.orchestration.ledger")


class TaskMixin(LedgerHostStub):
    async def save_task(self, task: WorkflowTask) -> None:
        """Create or update a workflow task, respecting terminal states.

        The stored record id is scoped to the run. Updates are refused once a
        task is terminal, so a late write cannot regress a finished task; a
        create is attempted when no row exists, with a conflict retry.

        Args:
            task: Task to persist; its run_id must be a valid identifier.

        Raises:
            ValueError: If ``task.run_id`` is not a valid identifier.
            Exception: Re-raised from the create query when the retried update
                still matches no row.
        """
        clean_id = task.id.replace("workflow_task:", "")
        clean_run_id = validate_id(task.run_id, "run_id")
        scoped_id = f"{clean_run_id}__{clean_id}"

        assignments = [
            "run_id = type::record('workflow_run', $run_id)",
            "task_type = $task_type",
            "name = $name",
            "assigned_agent = $assigned_agent",
            "dependencies = $dependencies",
            "status = $status",
            "attempt = $attempt",
            "required = $required",
            "added_in_revision = $added_in_revision",
            "superseded_in_revision = $superseded_in_revision",
            "execution_ids = $execution_ids",
            "input_data = $input_data",
            "output_data = $output_data",
            "created_at = created_at ?? time::now()",
            "updated_at = time::now()",
        ]
        vars_payload = {
            "scoped_id": scoped_id,
            "run_id": clean_run_id,
            "task_type": task.task_type,
            "name": task.name,
            "assigned_agent": task.assigned_agent,
            "dependencies": task.dependencies,
            "status": task.status,
            "attempt": task.attempt,
            "required": task.required,
            "added_in_revision": task.added_in_revision,
            "superseded_in_revision": task.superseded_in_revision,
            "execution_ids": task.execution_ids,
            "input_data": task.input_data,
            "output_data": task.output_data,
        }
        if task.error is not None:
            assignments.insert(-2, "error = $error")
            vars_payload["error"] = sanitize_data(task.error)
        set_str = ", ".join(assignments)

        vars_payload["terminal_statuses"] = sorted(TERMINAL_TASK_STATUSES)
        update_query = (
            "UPDATE type::record('workflow_task', $scoped_id) SET "
            + set_str
            + " WHERE status NOT IN $terminal_statuses OR status = $status;"
        )
        updated = extract_rows(await self.db.execute_query(update_query, vars=vars_payload))
        if not updated:
            existing = await self.get_task(clean_run_id, clean_id)
            if existing is not None:
                logger.info(
                    f"Skipping task update for {clean_run_id}/{clean_id}: "
                    f"task is already terminal ({existing.status})."
                )
                return
            create_query = (
                "CREATE type::record('workflow_task', $scoped_id) SET " + set_str + ";"
            )
            try:
                await self.db.execute_query(create_query, vars=vars_payload)
            except Exception:
                retried = extract_rows(await self.db.execute_query(update_query, vars=vars_payload))
                if not retried:
                    raise
        try:
            await self.refresh_run_progress(clean_run_id)
        except Exception as pe:
            logger.warning(f"Failed to refresh run progress for {clean_run_id}: {pe}")

    async def next_task_attempt(self, run_id: str, task_id: str) -> int:
        """Return the attempt number a retried task should use.

        Args:
            run_id: Id of the workflow run owning the task.
            task_id: Id of the task to inspect.

        Returns:
            The existing attempt count plus one, or 1 for a new task.
        """
        existing = await self.get_task(run_id, task_id)
        return existing.attempt + 1 if existing is not None else 1

    async def get_task(self, run_id: str, task_id: str) -> WorkflowTask | None:
        """Fetch a single task scoped to its run.

        Args:
            run_id: Id of the workflow run owning the task.
            task_id: Task id, optionally prefixed with ``workflow_task:``.

        Returns:
            The task, or None when it does not exist in that run.
        """
        clean_run_id = validate_id(run_id, "run_id")
        clean_task_id = task_id.replace("workflow_task:", "")
        scoped_id = f"{clean_run_id}__{clean_task_id}"
        query = "SELECT * FROM type::record('workflow_task', $scoped_id);"
        res = await self.db.execute_query(query, vars={"scoped_id": scoped_id})
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    rows = item["result"]
                    if rows and isinstance(rows, list):
                        row = dict(rows[0])
                        row["id"] = clean_task_id
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        return WorkflowTask.model_validate(row)
        return None

    async def list_tasks_for_run(self, run_id: str) -> list[WorkflowTask]:
        """Return every task belonging to a run.

        Args:
            run_id: Id of the workflow run to query.

        Returns:
            Validated tasks with run-scoped id prefixes stripped; an empty list
            when none exist.
        """
        clean_run_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM workflow_task WHERE run_id = type::record('workflow_run', $run_id);"
        res = await self.db.execute_query(query, vars={"run_id": clean_run_id})
        tasks = []
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        row = dict(r)
                        raw_id = row.get("id", "").replace("workflow_task:", "")
                        row["id"] = raw_id.split("__")[-1] if "__" in raw_id else raw_id
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        tasks.append(WorkflowTask.model_validate(row))
        return tasks
