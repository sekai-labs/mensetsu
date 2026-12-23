"""Shared state, routing helpers, and persistence for the hybrid workflow."""
import logging
from typing import Annotated, Any

from pydantic import BaseModel, Field

from src.contracts.v1 import Artifact
from src.evals import validate_run_outputs
from src.orchestration.common.lease import check_lease as _check_lease
from src.orchestration.common.merges import merge_completed, merge_results
from src.orchestration.common.persistence import (
    claim_record,
    company_research_record,
    interview_question_record,
    job_description_record,
    learning_unit_record,
    match_analysis_record,
    resume_record,
    skill_record,
    skill_relation_record,
    source_record,
)
from src.orchestration.common.revisions import (
    hybrid_stage_task_id as hybrid_stage_task_id,
)
from src.orchestration.common.revisions import (
    revision_suffix,
)
from src.orchestration.common.task_events import _task_failed_payload as _task_failed_payload
from src.orchestration.ledger import SurrealLedgerRepository


def check_lease() -> None:
    """Abort the current node if the worker no longer owns its Redis lease.

    Raises:
        RuntimeError: When the lease is lost; callers must not continue work.
    """
    _check_lease("Worker lost redis lease during execution. Aborting.")


logger = logging.getLogger("mensetsu.orchestration.hybrid_workflow")

CURRICULUM_MIN_UNITS = 6
CURRICULUM_UNIT_CONCURRENCY = 3
QUESTION_CATEGORIES = (
    "system_design",
    "target_stack",
    "technical_fundamentals",
    "resume_deep_dive",
    "project_deep_dive",
    "debugging",
    "behavioral",
)
QUESTIONS_PER_BATCH = 3
QUESTION_BATCHES_PER_CATEGORY = 5
QUESTION_GENERATION_CONCURRENCY = 3
QUESTION_BATCH_MAX_ATTEMPTS = 3


def _question_batch_plan() -> list[tuple[str, int, int]]:
    """Enumerate every question batch as ``(category, part, count)``.

    Returns:
        One tuple per batch, covering all categories and batch indices.
    """
    return [
        (category, part, QUESTIONS_PER_BATCH)
        for category in QUESTION_CATEGORIES
        for part in range(1, QUESTION_BATCHES_PER_CATEGORY + 1)
    ]


class HybridWorkflowState(BaseModel):
    run_id: str
    workspace_id: str
    user_id: str = ""
    company_name: str
    role_title: str
    company_urls: list[str] = Field(default_factory=list)
    resume_text: str = ""
    resume_upload_id: str | None = None
    resume_filename: str | None = None
    job_description: str = ""
    jd_url: str | None = None
    seniority: str | None = None
    user_prompt: str | None = None
    workflow_mode: str = "hybrid"
    llm_config: dict[str, Any] | None = None

    parsed_resume: dict[str, Any] = Field(default_factory=dict)
    jd_evidence_id: str | None = None
    plan_revision: int = 1
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    completed_task_ids: Annotated[list[str], merge_completed] = Field(default_factory=list)
    research_results: Annotated[dict[str, Any], merge_results] = Field(default_factory=dict)
    failed_task_ids: Annotated[list[str], merge_completed] = Field(default_factory=list)
    missing_research: Annotated[dict[str, str], merge_results] = Field(default_factory=dict)

    match_analysis: dict[str, Any] = Field(default_factory=dict)
    curriculum: dict[str, Any] = Field(default_factory=dict)
    questions: list[dict[str, Any]] = Field(default_factory=list)
    missing_outputs: Annotated[dict[str, str], merge_results] = Field(default_factory=dict)
    final_revision: int = 0
    revision_target: str | None = None
    revision_recovery_strategy: str | None = None
    revision_plan_revision: int = 1


def _stage_deliverable(
    artifacts: list[Artifact],
    base_task_id: str,
    artifact_type: str,
    revision: int,
) -> dict[str, Any]:
    """Return the newest approved deliverable for a stage and revision.

    Args:
        artifacts: Run artifacts to search.
        base_task_id: Revision-less task identifier for the stage.
        artifact_type: Required artifact type.
        revision: Active revision whose suffixed task IDs are accepted.

    Returns:
        The artifact content mapping, or an empty mapping when none qualifies.
    """
    suffix = revision_suffix(revision)
    candidates = [
        artifact
        for artifact in artifacts
        if artifact.review_status == "approved"
        and artifact.type == artifact_type
        and not (artifact.agent_execution_id or "").startswith("exec_review_")
        and (
            artifact.task_id == base_task_id
            or artifact.task_id == f"{base_task_id}{suffix}"
            or artifact.task_id.startswith(f"{base_task_id}_final_r")
        )
    ]
    if not candidates:
        return {}
    content = max(candidates, key=lambda artifact: (artifact.created_at, artifact.id)).content
    return content if isinstance(content, dict) else {}


def _resolve_hybrid_outputs(
    state: "HybridWorkflowState",
    artifacts: list[Artifact],
    *,
    revision: int | None = None,
) -> dict[str, Any]:
    """Resolve each final hybrid deliverable from state or approved artifacts.

    Args:
        state: Workflow state whose live results take precedence.
        artifacts: Run artifacts used as fallback deliverables.
        revision: Revision to resolve; defaults to ``state.final_revision``.

    Returns:
        Mapping of company, job, tech, match, curriculum, questions, and
        evidence artifacts.
    """
    prefix = state.run_id[:8]
    active_revision = state.final_revision if revision is None else revision
    approved_artifacts = [
        artifact for artifact in artifacts if artifact.review_status == "approved"
    ]

    def deliverable(task_id: str, artifact_type: str) -> dict[str, Any]:
        """Resolve one deliverable from the approved artifact subset.

        Args:
            task_id: Revision-less stage task identifier.
            artifact_type: Required artifact type.

        Returns:
            Artifact content mapping, or an empty mapping when absent.
        """
        return _stage_deliverable(approved_artifacts, task_id, artifact_type, active_revision)

    company = state.research_results.get("company") or deliverable(
        f"task_company_{prefix}", "research_report"
    )
    job = state.research_results.get("job") or deliverable(f"task_job_{prefix}", "finding")
    technical = state.research_results.get("tech") or deliverable(
        f"task_tech_{prefix}", "research_report"
    )
    match = state.match_analysis or deliverable(f"task_synthesize_{prefix}", "validation_result")
    curriculum_artifact = deliverable(f"task_curriculum_{prefix}", "research_report")
    curriculum = {**curriculum_artifact, **state.curriculum}
    questions = state.questions or deliverable(f"task_questions_{prefix}", "question_set").get(
        "questions", []
    )
    evidence_artifacts = [
        artifact
        for artifact in approved_artifacts
        if artifact.type == "evidence"
    ]
    return {
        "company": company,
        "job": job,
        "tech": technical,
        "match": match,
        "curriculum": curriculum,
        "questions": questions,
        "evidence_artifacts": evidence_artifacts,
    }


def _hybrid_output_validation(
    state: "HybridWorkflowState", outputs: dict[str, Any]
) -> Any:
    """Run deterministic output validation for resolved hybrid deliverables.

    Args:
        state: Workflow state supplying missing-research/output reasons.
        outputs: Resolved deliverables from ``_resolve_hybrid_outputs``.

    Returns:
        Validation result exposing metrics and ``raise_if_invalid``.
    """
    curriculum = outputs["curriculum"]
    return validate_run_outputs(
        company=outputs["company"],
        evidence_artifacts=outputs["evidence_artifacts"],
        questions=outputs["questions"],
        skills=curriculum.get("skills", []),
        relations=curriculum.get("relations", []),
        missing_research=state.missing_research,
        missing_outputs=state.missing_outputs,
    )


def _validate_hybrid_run_outputs(
    state: "HybridWorkflowState",
    artifacts: list[Artifact],
    outputs: dict[str, Any] | None = None,
    *,
    revision: int | None = None,
) -> dict[str, Any]:
    """Resolve (if needed) and validate final hybrid outputs before persistence.

    Args:
        state: Workflow state used for resolution and validation context.
        artifacts: Run artifacts used when ``outputs`` is omitted.
        outputs: Pre-resolved deliverables to validate instead of re-resolving.
        revision: Revision used when resolving from artifacts.

    Returns:
        The validated resolved-output mapping.

    Raises:
        RuntimeError: When validation reports blocking failures.
    """
    resolved = (
        outputs
        if outputs is not None
        else _resolve_hybrid_outputs(state, artifacts, revision=revision)
    )
    _hybrid_output_validation(state, resolved).raise_if_invalid(
        context=f"hybrid run {state.run_id}"
    )
    return resolved


async def _persist_hybrid_outputs(
    state: "HybridWorkflowState",
    ledger: SurrealLedgerRepository,
    artifacts: list[Artifact],
    outputs: dict[str, Any] | None = None,
    *,
    revision: int | None = None,
) -> None:
    """Persist validated hybrid deliverables as SurrealDB domain records.

    Writes resume, job description, sources, claims, match analysis, skills,
    relations, learning units, and interview questions for the workspace.

    Args:
        state: Workflow state supplying workspace identity and source text.
        ledger: Persistence gateway exposing the SurrealDB client.
        artifacts: Run artifacts, including evidence used for source records.
        outputs: Optional pre-resolved deliverables to persist.
        revision: Revision used when resolving outputs from artifacts.

    Raises:
        RuntimeError: When output validation fails before any writes.
    """
    from src.generation.persistence import persist_record

    ws_id = state.workspace_id
    resolved = _validate_hybrid_run_outputs(state, artifacts, outputs, revision=revision)
    company = resolved["company"]
    job = resolved["job"]
    match = resolved["match"]
    curriculum = resolved["curriculum"]
    questions = resolved["questions"]

    if state.parsed_resume:
        await persist_record(
            ledger.db,
            "resume",
            f"res_{ws_id}",
            resume_record(ws_id, state.resume_text, state.parsed_resume),
        )
    if job:
        await persist_record(
            ledger.db,
            "job_description",
            f"jd_{ws_id}",
            job_description_record(ws_id, state.role_title, state.job_description, job),
        )

    evidence_artifacts = [
        artifact for artifact in artifacts if artifact.type == "evidence" and artifact.evidence
    ]
    source_by_id: dict[str, tuple[str, str, str]] = {}
    company_evidence_ids = {
        evidence_id
        for claim in company.get("claims", [])
        for evidence_id in claim.get("evidence_ids", [])
    } | {
        evidence_id
        for item in company.get("tech_stack", [])
        for evidence_id in item.get("evidence_ids", [])
    }
    for evidence in evidence_artifacts:
        if evidence.id not in company_evidence_ids:
            continue
        source_id, source_fields = source_record(ws_id, evidence)
        await persist_record(ledger.db, "source", source_id, source_fields)
        source_by_id[evidence.id] = (
            source_id,
            evidence.evidence.source_url,
            evidence.evidence.snippet,
        )

    if company:
        await persist_record(
            ledger.db,
            "company_research",
            f"res_{ws_id}",
            company_research_record(ws_id, state.company_name, company),
        )
        for index, claim in enumerate(company.get("claims", [])):
            linked = [
                source_by_id[evidence_id]
                for evidence_id in claim.get("evidence_ids", [])
                if evidence_id in source_by_id
            ]
            if linked:
                claim_id, claim_fields = claim_record(
                    ws_id, state.run_id, index, claim, linked[0]
                )
                await persist_record(ledger.db, "claim", claim_id, claim_fields)

    if match:
        await persist_record(
            ledger.db,
            "match_analysis",
            f"match_{ws_id}",
            match_analysis_record(ws_id, match),
        )

    for skill in curriculum.get("skills", []):
        skill_id, skill_fields = skill_record(ws_id, skill)
        await persist_record(ledger.db, "skill", skill_id, skill_fields)
    for relation in curriculum.get("relations", []):
        relation_id, relation_fields = skill_relation_record(ws_id, relation)
        await persist_record(ledger.db, "skill_relation", relation_id, relation_fields)
    for index, unit in enumerate(curriculum.get("learning_units", [])):
        unit_id, unit_fields = learning_unit_record(ws_id, index, unit)
        await persist_record(ledger.db, "learning_unit", unit_id, unit_fields)

    for index, question in enumerate(questions):
        question_id, question_fields = interview_question_record(ws_id, index, question)
        await persist_record(ledger.db, "interview_question", question_id, question_fields)
