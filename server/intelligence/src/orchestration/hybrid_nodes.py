"""Routing, planning, and per-agent execution nodes for the hybrid workflow."""
import logging
from typing import Any

from src.contracts.v1 import WorkflowProgress
from src.orchestration.hybrid_execution import build_hybrid_execution_nodes
from src.orchestration.hybrid_planning import build_hybrid_planning_nodes
from src.orchestration.hybrid_revision import build_hybrid_revision_nodes
from src.orchestration.ledger import SurrealLedgerRepository

logger = logging.getLogger("mensetsu.orchestration.hybrid_workflow")


def build_hybrid_nodes(checkpointer, ledger: SurrealLedgerRepository):
    """Assemble every hybrid-workflow node plus the shared phase updater.

    Planning, execution, and revision node builders each receive the same
    ``set_run_phase`` callback so progress is recorded consistently, and the
    returned mapping is merged into the workflow's node registry.

    Args:
        checkpointer: LangGraph checkpointer used to persist node state.
        ledger: Durable ledger for run, task, and progress records.

    Returns:
        Mapping of node name to callable, including ``set_run_phase``.
    """

    async def set_run_phase(
        run_id: str, phase: str, progress: int | None = None, completed: int = 0, total: int = 6
    ) -> None:
        """Record workflow phase/progress and mirror it to the workspace.

        Recounts completed tasks from the ledger, derives a percentage when
        one is not supplied, and marks the run as having one running task
        unless at 100%. Workspace-progress mirroring is best effort: failures
        are logged and never fail the workflow.

        Args:
            run_id: Workflow run being advanced.
            phase: Human-readable phase label.
            progress: Explicit percentage 0-100; computed when falsy.
            completed: Unused fallback; completion is counted from tasks.
            total: Minimum expected task count; the ledger count wins if higher.
        """
        all_tasks = await ledger.list_tasks_for_run(run_id)
        completed_count = len([t for t in all_tasks if t.status == "completed"])
        total_count = max(total, len(all_tasks))
        updates: dict[str, Any] = {
            "current_phase": phase,
            "progress": WorkflowProgress(
                total_tasks=total_count,
                completed=completed_count,
                running=1 if progress and progress < 100 else 0,
                percentage=progress
                or (int((completed_count / total_count) * 100) if total_count else 0),
            ),
        }
        await ledger.update_workflow_run(run_id, updates)

        from src.generation.progress import update_workspace_progress

        ws_rec = await ledger.get_workflow_run(run_id)
        if ws_rec and ws_rec.workspace_id:
            try:
                await update_workspace_progress(
                    workspace_id=ws_rec.workspace_id,
                    phase=phase,
                    percent=updates["progress"].percentage or 0,
                    db=ledger.db,
                )
            except Exception as pe:
                logger.warning(
                    f"Could not update workspace progress for {ws_rec.workspace_id}: {pe}"
                )

    nodes = build_hybrid_planning_nodes(checkpointer, ledger, set_run_phase)
    nodes.update(build_hybrid_execution_nodes(ledger, set_run_phase))
    nodes.update(build_hybrid_revision_nodes(ledger))
    return {"set_run_phase": set_run_phase, **nodes}
