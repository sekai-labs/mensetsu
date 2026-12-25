"""Final review and finalization nodes for the hybrid workflow."""
import logging
from datetime import datetime, timezone
from typing import Any, cast

from src.agents.runtime import agent_runtime
from src.contracts.v1 import WorkflowProgress
from src.orchestration.final_revision import assert_revision_tasks_completed
from src.orchestration.hybrid_questions import build_hybrid_question_nodes
from src.orchestration.hybrid_support import (
    HybridWorkflowState,
    _hybrid_output_validation,
    _persist_hybrid_outputs,
    _resolve_hybrid_outputs,
    _validate_hybrid_run_outputs,
    check_lease,
)
from src.orchestration.ledger import SurrealLedgerRepository

logger = logging.getLogger("mensetsu.orchestration.hybrid_workflow")


def build_hybrid_output_nodes(ledger: SurrealLedgerRepository, set_run_phase):
    """Create the review, routing, and finalization nodes for the hybrid graph.

    Args:
        ledger: Persistence gateway for runs, tasks, artifacts, and events.
        set_run_phase: Callback receiving ``(run_id, phase, percent)``.

    Returns:
        Mapping of node names to callables, including curriculum and interview
        nodes sourced from the hybrid question builder.
    """
    question_nodes = build_hybrid_question_nodes(ledger, set_run_phase)

    async def final_review_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Review assembled outputs and request a revision when quality fails.

        Args:
            state: Workflow state with curriculum and question outputs.

        Returns:
            Either cleared revision fields for approval, or the next revision
            number, target stage, and recovery strategy.
        """
        check_lease()
        if state.final_revision > 0:
            await assert_revision_tasks_completed(
                ledger, state.run_id, state.revision_plan_revision
            )
        all_artifacts = await ledger.list_artifacts_for_run(state.run_id)
        resolved_outputs = _resolve_hybrid_outputs(
            state, all_artifacts, revision=state.final_revision
        )
        validation = _hybrid_output_validation(state, resolved_outputs)
        curriculum = resolved_outputs["curriculum"]
        review = await agent_runtime.review_final_output(
            run_id=state.run_id,
            mode="hybrid",
            objective=(
                f"Prepare {state.company_name} interview preparation for {state.role_title}"
            ),
            candidate={
                "company": resolved_outputs["company"],
                "job": resolved_outputs["job"],
                "match": resolved_outputs["match"],
                "evidence_ids": sorted(
                    artifact.id for artifact in resolved_outputs["evidence_artifacts"]
                ),
                "question_count": len(resolved_outputs["questions"]),
                "questions": [
                    {
                        "category": question.get("category"),
                        "difficulty": question.get("difficulty"),
                    }
                    for question in resolved_outputs["questions"]
                ],
                "skill_names": [
                    skill.get("name") for skill in curriculum.get("skills", [])
                ],
                "relations": curriculum.get("relations", []),
                "learning_unit_count": len(curriculum.get("learning_units", [])),
                "missing_research": state.missing_research,
                "missing_outputs": state.missing_outputs,
            },
            deterministic_validation_failures=[
                {"metric": metric.metric_name, "reason": metric.reason[:500]}
                for metric in validation.failures
            ],
            final_revision=state.final_revision,
        )
        if review.verdict == "approve":
            return {"revision_target": None, "revision_recovery_strategy": None}
        run = await ledger.get_workflow_run(state.run_id)
        return {
            "final_revision": state.final_revision + 1,
            "revision_target": review.target_stage,
            "revision_recovery_strategy": review.recovery_strategy,
            "revision_plan_revision": (
                run.plan_revision if run is not None else state.revision_plan_revision
            ),
        }

    def route_from_final_review(state: HybridWorkflowState) -> str:
        """Select the revision-preparation or finalize node after review.

        Args:
            state: Workflow state carrying ``revision_target``.

        Returns:
            ``"prepare_final_revision"`` when a target is set, else ``"finalize"``.
        """
        return "prepare_final_revision" if state.revision_target else "finalize"

    async def finalize_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Persist outputs and atomically complete or fail the workflow run.

        Skips work when the run was cancelled or is no longer active. Marks the
        run degraded when research or generation failures were recorded.

        Args:
            state: Workflow state used to resolve and persist final outputs.

        Returns:
            An empty mapping; terminal state lives on the run record.

        Raises:
            RuntimeError: When output validation fails during persistence.
        """
        check_lease()
        now_completed = datetime.now(timezone.utc)
        all_tasks = await ledger.list_tasks_for_run(state.run_id)
        completed_tasks = [t for t in all_tasks if t.status == "completed"]
        total_tasks_count = max(len(all_tasks), len(completed_tasks), 6)

        run_rec = await ledger.get_workflow_run(state.run_id)
        if run_rec is not None and run_rec.status == "cancelled":
            logger.info(f"Run {state.run_id} was cancelled before finalization; skipping completion.")
            return {}
        incomplete_required_tasks = [
            task for task in all_tasks if task.required and task.status != "completed"
        ]
        if incomplete_required_tasks:
            started_at = run_rec.started_at if run_rec else None
            calc_duration_ms = (
                (now_completed - started_at).total_seconds() * 1000 if started_at else 0.0
            )
            error_message = "Required workflow tasks did not complete: " + "; ".join(
                f"{task.name} ({task.status})" for task in incomplete_required_tasks
            )
            task_statuses = (
                "pending",
                "queued",
                "running",
                "completed",
                "failed",
                "retrying",
                "blocked",
                "cancelled",
                "skipped",
            )
            task_counts = {
                status: sum(task.status == status for task in all_tasks)
                for status in task_statuses
            }
            failure_percentage = int(len(completed_tasks) * 100 / total_tasks_count)
            failed_progress = WorkflowProgress(
                total_tasks=total_tasks_count,
                percentage=failure_percentage,
                phase_index=len(completed_tasks),
                phase_count=total_tasks_count,
                **cast(dict[str, Any], task_counts),
            )
            transitioned = await ledger.transition_workflow_run_status(
                state.run_id,
                "failed",
                from_statuses=("pending", "running"),
                updates={
                    "current_phase": "failed",
                    "completed_at": now_completed,
                    "duration_ms": calc_duration_ms,
                    "error_message": error_message,
                    "progress": failed_progress,
                },
            )
            if not transitioned:
                logger.info(
                    f"Run {state.run_id} is no longer active; skipping failure finalization."
                )
                return {}
            await ledger.sweep_run_to_terminal(
                state.run_id, reason="required workflow task incomplete"
            )
            await ledger.append_event_transactional(
                run_id=state.run_id,
                event_type="workflow.failed",
                payload={
                    "error": error_message,
                    "failed_task_id": incomplete_required_tasks[0].id,
                },
            )
            from src.generation.progress import update_workspace_progress

            try:
                await update_workspace_progress(
                    workspace_id=state.workspace_id,
                    phase="failed",
                    percent=failure_percentage,
                    error_message=error_message,
                    db=ledger.db,
                )
            except Exception as pe:
                logger.warning(
                    f"Could not update workspace progress failed for {state.workspace_id}: {pe}"
                )
            return {}
        started_at = run_rec.started_at if run_rec else None
        calc_duration_ms = (
            (now_completed - started_at).total_seconds() * 1000 if started_at else 0.0
        )
        all_artifacts = await ledger.list_artifacts_for_run(state.run_id)
        resolved_outputs = _validate_hybrid_run_outputs(
            state, all_artifacts, revision=state.final_revision
        )
        await _persist_hybrid_outputs(
            state,
            ledger,
            all_artifacts,
            resolved_outputs,
            revision=state.final_revision,
        )
        degraded_reasons = [
            f"{area} research failed: {reason}"
            for area, reason in sorted(state.missing_research.items())
        ] + [
            f"{area} generation failed: {reason}"
            for area, reason in sorted(state.missing_outputs.items())
        ]
        completed = await ledger.transition_workflow_run_status(
            state.run_id,
            "completed",
            from_statuses=("pending", "running"),
            updates={
                "current_phase": "completed",
                "completed_at": now_completed,
                "duration_ms": calc_duration_ms,
                "degraded": bool(degraded_reasons),
                "degraded_reasons": degraded_reasons,
                "progress": WorkflowProgress(
                    total_tasks=total_tasks_count,
                    completed=len(completed_tasks),
                    running=0,
                    percentage=100,
                ),
            },
        )
        if not completed:
            logger.info(
                f"Run {state.run_id} is no longer active; skipping completion finalization."
            )
            return {}
        await ledger.sweep_run_to_terminal(state.run_id, reason="run completed")
        await ledger.append_event_transactional(
            run_id=state.run_id,
            event_type="workflow.completed",
            payload={
                "duration_ms": calc_duration_ms,
                "total_tasks": total_tasks_count,
                "artifacts_count": len(all_artifacts),
                "degraded": bool(degraded_reasons),
                "degraded_reasons": degraded_reasons,
            },
        )
        from src.generation.progress import update_workspace_progress

        try:
            await update_workspace_progress(
                workspace_id=state.workspace_id,
                phase="ready",
                percent=100,
                db=ledger.db,
            )
        except Exception as pe:
            logger.warning(
                f"Could not update workspace progress ready for {state.workspace_id}: {pe}"
            )
        return {}

    return {
        "curriculum_node": question_nodes["curriculum_node"],
        "interview_node": question_nodes["interview_node"],
        "final_review_node": final_review_node,
        "route_from_final_review": route_from_final_review,
        "finalize_node": finalize_node,
    }
