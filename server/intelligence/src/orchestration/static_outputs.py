"""Final review and output aggregation nodes for the static workflow."""
import logging
from dataclasses import dataclass
from typing import Any

from src.agents.runtime import agent_runtime
from src.evals import validate_run_outputs
from src.orchestration.final_revision import (
    LOCAL_OUTPUT_STAGES,
    assert_revision_tasks_completed,
)
from src.orchestration.static_persistence import build_persistence_nodes
from src.orchestration.static_support import StaticNodeSupport, StaticWorkflowState

logger = logging.getLogger("mensetsu.orchestration.static_workflow")


@dataclass(slots=True)
class FinalAggregate:
    company: dict[str, Any] | None
    evidence_artifacts: list[Any]
    curriculum: dict[str, Any]
    skills: list[Any]
    relations: list[Any]
    validation: Any
    failures: list[dict[str, str]]
    candidate: dict[str, Any]


async def resolve_final_aggregate(
    support: StaticNodeSupport, state: StaticWorkflowState
) -> FinalAggregate:
    """Build the exact aggregate a final review or persistence step must evaluate."""
    ledger = support.ledger
    comp_data = state.research_results.get("company")
    if comp_data is not None and not isinstance(comp_data, dict):
        raise ValueError(
            f"Company research output for run {state.run_id} is not a structured dossier: "
            f"{type(comp_data).__name__}"
        )
    all_run_artifacts = await ledger.list_artifacts_for_run(state.run_id)
    all_evidence_artifacts = [a for a in all_run_artifacts if a.type == "evidence"]
    curriculum_prefix = f"task_curriculum_{state.run_id[:8]}"
    curr_obj = state.curriculum or {}
    if not curr_obj.get("skills"):
        curriculum_artifact = next(
            (
                artifact
                for artifact in all_run_artifacts
                if artifact.type == "research_report"
                and (artifact.task_id or "").startswith(curriculum_prefix)
                and isinstance(artifact.content, dict)
            ),
            None,
        )
        if curriculum_artifact is not None and isinstance(curriculum_artifact.content, dict):
            curr_obj = curriculum_artifact.content
    skill_nodes = curr_obj.get("skills", [])
    skill_edges = curr_obj.get("relations", [])
    output_validation = validate_run_outputs(
        company=comp_data,
        evidence_artifacts=all_evidence_artifacts,
        questions=state.questions,
        skills=skill_nodes,
        relations=skill_edges,
        missing_research=state.missing_research,
    )
    failures = [
        {"metric": metric.metric_name, "reason": metric.reason[:500]}
        for metric in output_validation.failures
    ]
    candidate = {
        "company": comp_data,
        "match_analysis": state.match_analysis,
        "evidence_ids": sorted(artifact.id for artifact in all_evidence_artifacts),
        "question_count": len(state.questions),
        "questions": [
            {"category": question.get("category"), "difficulty": question.get("difficulty")}
            for question in state.questions
        ],
        "skills": skill_nodes,
        "relations": skill_edges,
        "missing_research": state.missing_research,
        "validation_metrics": [
            {
                "metric": metric.metric_name,
                "passed": metric.passed,
                "score": metric.score,
                "reason": metric.reason,
            }
            for metric in output_validation.metrics
        ],
    }
    return FinalAggregate(
        company=comp_data,
        evidence_artifacts=all_evidence_artifacts,
        curriculum=curr_obj,
        skills=skill_nodes,
        relations=skill_edges,
        validation=output_validation,
        failures=failures,
        candidate=candidate,
    )


def build_final_review_node(support: StaticNodeSupport, *, mode: str = "full"):
    """Create the final review node and its revision routing behavior.

    Args:
        support: Shared ledger and lease collaborators.
        mode: Workflow mode; non-``"full"`` modes may return revisions to the
            outer graph instead of handling them locally.

    Returns:
        The ``final_review_node`` callable.
    """
    ledger = support.ledger

    async def final_review_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Review the aggregate output and prepare revision state when rejected.

        Args:
            state: Static workflow state with questions and curriculum.

        Returns:
            Cleared revision fields on approval, or revision target and
            recovery state; may mark the revision as returned to the outer graph.

        Raises:
            RuntimeError: When a planner revision is requested without a planner.
        """
        support.check_lease()
        if state.final_revision > 0:
            await assert_revision_tasks_completed(
                ledger, state.run_id, state.revision_plan_revision
            )
        aggregate = await resolve_final_aggregate(support, state)
        review = await agent_runtime.review_final_output(
            run_id=state.run_id,
            mode=state.workflow_mode,
            objective=(
                f"Prepare {state.company_name} interview preparation for {state.role_title}"
            ),
            candidate=aggregate.candidate,
            deterministic_validation_failures=aggregate.failures,
            final_revision=state.final_revision,
        )
        if review.verdict == "approve":
            return {
                "revision_target": None,
                "revision_recovery_strategy": None,
                "revision_returned_to_outer": False,
            }
        target = review.target_stage
        if mode != "full" and target not in LOCAL_OUTPUT_STAGES:
            return {
                "revision_target": target,
                "revision_recovery_strategy": review.recovery_strategy,
                "revision_returned_to_outer": True,
            }
        run = await ledger.get_workflow_run(state.run_id)
        updates: dict[str, Any] = {
            "final_revision": state.final_revision + 1,
            "revision_target": target,
            "revision_recovery_strategy": review.recovery_strategy,
            "revision_plan_revision": (
                run.plan_revision if run is not None else state.revision_plan_revision
            ),
            "revision_returned_to_outer": False,
            "validation_loop_count": 0,
        }
        if target == "plan":
            raise RuntimeError(
                f"Run {state.run_id} requested a planner revision without a runnable planner."
            )
        if target == "research":
            updates["missing_research"] = {"company": None, "tech": None}
            updates["research_results"] = {"company": None, "tech": None}
        elif target == "job":
            updates["missing_research"] = {"job": None}
            updates["research_results"] = {"job": None}
        if target in ("research", "job"):
            updates["match_analysis"] = {}
        if target in ("research", "job", "synthesis"):
            updates["curriculum"] = {}
            updates["questions"] = []
        else:
            updates["questions"] = []
        return updates

    return final_review_node


def build_output_nodes(support: StaticNodeSupport, generate_questions_node):
    """Create persistence/output nodes wired to question generation.

    Args:
        support: Shared ledger, database, and lease collaborators.
        generate_questions_node: Callable used to top up short question books.

    Returns:
        The ``persist_outputs_node`` callable from the persistence builder.
    """
    return build_persistence_nodes(support, generate_questions_node, resolve_final_aggregate)
