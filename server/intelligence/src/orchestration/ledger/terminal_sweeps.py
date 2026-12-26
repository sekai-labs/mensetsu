"""Terminal run end-of-life sweeps for non-terminal child records."""
import logging
from datetime import datetime, timezone

from src.contracts.v1 import ToolInvocation
from src.orchestration.id_validator import validate_id
from src.orchestration.ledger.base import (
    TERMINAL_RUN_STATUSES,
    LedgerHostStub,
    extract_rows,
)

logger = logging.getLogger("mensetsu.orchestration.ledger")


class TerminalSweepMixin(LedgerHostStub):
    async def sweep_run_to_terminal(self, run_id: str, reason: str) -> dict[str, int]:
        """Close child records left non-terminal when a run reaches an end state.

        Pending/running tool invocations become failed, open delegations and
        agent executions become failed (or cancelled for a cancelled run), and
        open tasks are skipped/failed/cancelled to match the run. Each change
        emits a corresponding terminal event after the record is saved.

        Args:
            run_id: Run that already reached a terminal status.
            reason: Human-readable reason embedded in child error messages.

        Returns:
            Counts of swept records keyed by ``tools``, ``delegations``,
            ``executions``, and (only when non-zero) ``tasks``.

        Raises:
            ValueError: If the run does not exist or is not terminal.
        """
        clean_run_id = validate_id(run_id, "run_id")
        run = await self.get_workflow_run(clean_run_id)
        if run is None or run.status not in TERMINAL_RUN_STATUSES:
            raise ValueError(f"Run {clean_run_id} must be terminal before its records are swept.")
        task_status = {
            "completed": "skipped",
            "failed": "failed",
            "cancelled": "cancelled",
        }[run.status]
        error = f"Closed at run end: {reason}"
        now = datetime.now(timezone.utc)
        counts = {"executions": 0, "tools": 0, "delegations": 0}

        tool_res = await self.db.execute_query(
            "SELECT * FROM tool_invocation WHERE run_id = type::record('workflow_run', $run_id) "
            "AND status IN ['pending', 'running'];",
            vars={"run_id": clean_run_id},
        )
        for row in extract_rows(tool_res):
            r = dict(row)
            r["id"] = str(r.get("id", "")).replace("tool_invocation:", "")
            r.pop("run_id", None)
            inv = ToolInvocation.model_validate(r)
            inv.status = "failed"
            inv.error = error
            await self.save_tool_invocation(inv, run_id=clean_run_id)
            await self.append_event_transactional(
                run_id=clean_run_id,
                event_type="tool.failed",
                execution_id=inv.execution_id,
                tool_invocation_id=inv.id,
                payload={"tool_invocation_id": inv.id, "tool_name": inv.tool_name, "error": error},
            )
            counts["tools"] += 1

        for delegation in await self.list_delegations_for_run(clean_run_id):
            if delegation.status in ("completed", "failed", "rejected"):
                continue
            delegation.status = "failed"
            delegation.error = error
            await self.save_delegation(delegation)
            await self.append_event_transactional(
                run_id=clean_run_id,
                event_type="delegation.failed",
                execution_id=delegation.parent_execution_id,
                payload={"delegation_id": delegation.id, "error": error},
            )
            counts["delegations"] += 1

        for execution in await self.list_agent_executions_for_run(clean_run_id):
            if execution.status not in ("pending", "running"):
                continue
            execution.status = "cancelled" if run.status == "cancelled" else "failed"
            execution.error = error
            execution.completed_at = now
            await self.save_agent_execution(execution)
            await self.append_event_transactional(
                run_id=clean_run_id,
                event_type="agent.failed",
                task_id=execution.task_id,
                execution_id=execution.id,
                payload={"execution_id": execution.id, "error": error},
            )
            counts["executions"] += 1

        closed_tasks = 0
        for task in await self.list_tasks_for_run(clean_run_id):
            if task.status in ("pending", "queued", "running", "retrying"):
                task.status = task_status
                task.error = None if run.status == "completed" else error
                await self.save_task(task)
                closed_tasks += 1
        if closed_tasks:
            counts["tasks"] = closed_tasks
        if any(counts.values()):
            logger.warning(f"Run {clean_run_id} end sweep closed non-terminal records: {counts}")
        return counts
