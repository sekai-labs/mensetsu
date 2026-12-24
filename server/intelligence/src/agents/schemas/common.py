import contextvars
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .deliverables import SkillEdgeItem, SkillNodeItem



current_saved_evidence_ids_var: contextvars.ContextVar[set[str] | None] = contextvars.ContextVar(
    "current_saved_evidence_ids", default=None
)
current_execution_saved_evidence_ids_var: contextvars.ContextVar[set[str] | None] = (
    contextvars.ContextVar("current_execution_saved_evidence_ids", default=None)
)

current_knowledge_graph_skill_names_var: contextvars.ContextVar[frozenset[str] | None] = (
    contextvars.ContextVar("current_knowledge_graph_skill_names", default=None)
)
budget_finalizing_var: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "budget_finalizing", default=False
)


def _required_distinct_evidence_count(default_min: int) -> int:
    """Return minimum distinct evidence IDs, capped to saved count during finalize."""
    if not budget_finalizing_var.get():
        return default_min
    saved = current_execution_saved_evidence_ids_var.get()
    if saved is None:
        saved = current_saved_evidence_ids_var.get()
    if saved is None:
        return default_min
    return min(default_min, len(saved))


def _validate_skill_relation_names(
    skills: list["SkillNodeItem"], relations: list["SkillEdgeItem"]
) -> None:
    """Ensure every skill relation endpoint names an existing skill.

    Args:
        skills: Skill nodes whose ``name`` values form the allowed set.
        relations: Edges whose ``source`` and ``target`` must be known names.

    Raises:
        ValueError: Listing every unknown endpoint reference.
    """
    known_names = {skill.name for skill in skills}
    invalid = sorted(
        {
            reference
            for relation in relations
            for reference in (relation.source, relation.target)
            if reference not in known_names
        }
    )
    if invalid:
        raise ValueError(
            "Skill relation endpoints must exactly match a name in skills; "
            f"unknown references: {invalid}"
        )


def _validate_question_skill_names(
    skills_tested: list[str], known_names: frozenset[str] | None = None
) -> None:
    """Validate tested skill names against a known-name set when available.

    When no explicit set is given, the context variable for the current
    knowledge graph is consulted; if neither is present validation is skipped.

    Args:
        skills_tested: Skill names referenced by generated questions.
        known_names: Canonical skill names, or ``None`` to read the context.

    Raises:
        ValueError: Listing tested names absent from the known set.
    """
    if known_names is None:
        known_names = current_knowledge_graph_skill_names_var.get()
    if not known_names:
        return
    invalid = sorted({reference for reference in skills_tested if reference not in known_names})
    if invalid:
        raise ValueError(
            "skills_tested must exactly match names in knowledge_graph_skills; "
            f"unknown references: {invalid}"
        )


def validate_question_skill_names(
    skills_tested: list[str], known_names: frozenset[str]
) -> None:
    """Public wrapper validating tested skill names against explicit names.

    Args:
        skills_tested: Skill names referenced by generated questions.
        known_names: Canonical skill names that may be cited.

    Raises:
        ValueError: If any tested name is not in ``known_names``.
    """
    _validate_question_skill_names(skills_tested, known_names)


def _validate_evidence_id_list(evidence_ids: list[str], field_name: str) -> None:
    """Reject evidence IDs that were not saved in the current execution.

    Validation is a no-op when the saved-ID context variable is unset, which
    happens outside an active agent execution.

    Args:
        evidence_ids: IDs the model cited in a structured output field.
        field_name: Field label used in the error message.

    Raises:
        ValueError: Listing unsaved IDs and the currently valid ones.
    """
    valid_ids = current_saved_evidence_ids_var.get()
    if valid_ids is None:
        return
    unknown = [eid for eid in evidence_ids if eid not in valid_ids]
    if unknown:
        raise ValueError(
            f"Field '{field_name}' references unknown or unsaved evidence IDs: {unknown}. "
            f"You must only reference evidence IDs returned by 'save_evidence'. "
            f"Currently saved evidence IDs for this execution: {sorted(list(valid_ids))}."
        )


class AgentTaskOutput(BaseModel):
    summary: str = Field(description="Concise, factual summary of findings and research deduction.")
    claims: list[str] = Field(default_factory=list, description="Verified claims extracted.")
    tools_used: list[str] = Field(default_factory=list, description="Tools used during execution.")
    status: Literal["completed", "failed", "blocked"] = "completed"
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class WorkflowRoutingDecision(BaseModel):
    selected_workflow: Literal["hybrid", "static", "dynamic"] = Field(
        default="hybrid",
        description="Selected workflow type based on prompt and candidate complexity.",
    )
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    reasoning: str = Field(description="Brief explanation of why this workflow was selected.")
    extracted_company: str | None = Field(
        default=None, description="Company extracted from prompt if missing."
    )
    extracted_role: str | None = Field(
        default=None, description="Role extracted from prompt if missing."
    )


