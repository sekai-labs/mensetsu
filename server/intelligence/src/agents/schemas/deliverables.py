from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .common import (
    _validate_evidence_id_list,
    _validate_question_skill_names,
    _validate_skill_relation_names,
)
from .research import (
    CompanyResearchOutput,
    JobAnalysisOutput,
    SystemsDeepDiveOutput,
    TechnicalResearchOutput,
)


class InterviewQuestionItem(BaseModel):
    question: str = Field(description="Clear, realistic interview question prompt.")
    category: Literal[
        "resume_deep_dive",
        "project_deep_dive",
        "technical_fundamentals",
        "target_stack",
        "system_design",
        "debugging",
        "behavioral",
    ]
    difficulty: Literal["easy", "medium", "hard"]
    rationale: str = Field(
        description="Why this question is targeted for the company's stack and candidate level."
    )
    skills_tested: list[str] = Field(
        min_length=1,
        description="Exact skill names copied from the provided knowledge_graph_skills list.",
    )
    interviewer_intent: str = Field(
        description="What the interviewer intends to evaluate with this question."
    )
    expected_signals: list[str] = Field(
        min_length=2,
        description="At least 2 positive and negative candidate evaluation criteria.",
    )
    answer_outline: list[str] = Field(
        min_length=3,
        description="Pragmatic structured blueprint for a distinguished answer (at least 3 bullets).",
    )
    pitfalls: list[str] = Field(
        min_length=2,
        description="At least 2 red flags and superficial answer traps to avoid.",
    )
    follow_ups: list[str] = Field(
        min_length=2,
        description="At least 2 probing follow-up questions an interviewer may ask.",
    )
    evidence_ids: list[str] = Field(
        min_length=1,
        description="At least 1 evidence ID from input cited as provenance for this question.",
    )

    @model_validator(mode="after")
    def validate_skill_references(self) -> "InterviewQuestionItem":
        """Ensure tested skills exist in the current knowledge graph.

        Returns:
            The validated model instance.

        Raises:
            ValueError: If a tested skill name is not in the known graph or
                question skill set.
        """
        _validate_question_skill_names(self.skills_tested)
        return self


class CategoryQuestionBatchOutput(BaseModel):
    questions: list[InterviewQuestionItem] = Field(
        min_length=2,
        description="Targeted interview questions for this category with rubrics; exactly the requested count.",
    )
    summary: str = Field(
        description="Summary of generated question portfolio and evaluation rubrics."
    )


class InterviewGenerationOutput(BaseModel):
    questions: list[InterviewQuestionItem] = Field(
        min_length=15,
        description="Comprehensive question book containing at least 100 targeted, evidence-grounded interview questions spanning at least 4 categories.",
    )
    summary: str = Field(
        description="Summary of generated question portfolio and evaluation rubrics."
    )


class ClaimVerdict(BaseModel):
    claim_statement: str = Field(description="The claim evaluated.")
    verified: bool = Field(description="True if proven by authoritative evidence sources.")
    verdict_explanation: str = Field(description="Analysis of claim validity against citations.")
    evidence_ids: list[str] = Field(
        default_factory=list, description="Associated evidence citation record IDs."
    )
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class CandidateStrengthItem(BaseModel):
    skill: str
    evidence_quote: str
    relevance: Literal["high", "medium", "low"] = "high"


class CandidateGapItem(BaseModel):
    skill: str
    requirement_quote: str
    importance: Literal["required", "preferred", "optional"] = "required"
    recommended_focus: str


class WordingImprovementItem(BaseModel):
    """Single actionable resume wording improvement."""

    original_text: str = Field(
        description="Original resume bullet or phrase that should be strengthened."
    )
    suggested_revision: str = Field(
        description="Concrete rewritten resume bullet grounded in candidate experience."
    )
    rationale: str = Field(
        description="Why this revision improves alignment with the target role."
    )


class EvidenceEvaluatorOutput(BaseModel):
    overall_match_ratio: float = Field(
        ge=0.0, le=1.0, description="Quantified candidate readiness ratio."
    )
    strengths: list[CandidateStrengthItem] = Field(
        min_length=3,
        description="At least 3 verified candidate competencies matching requirements with quotes.",
    )
    gaps: list[CandidateGapItem] = Field(
        min_length=3,
        description="At least 3 identified competencies where candidate evidence is lacking with quotes.",
    )
    risks: list[str] = Field(
        default_factory=list, description="Potential interview risks or areas of vulnerability."
    )
    wording_improvements: list[WordingImprovementItem] = Field(
        default_factory=list,
        description="Actionable resume wording improvements.",
    )
    claim_verdicts: list[ClaimVerdict] = Field(
        default_factory=list,
        description="Formal verification verdicts on extracted claims.",
    )
    summary: str = Field(description="Synthesis of candidate match analysis and readiness.")

    @model_validator(mode="after")
    def validate_provenance(self) -> "EvidenceEvaluatorOutput":
        """Validate that claim verdicts cite only saved evidence.

        Returns:
            The validated model instance.

        Raises:
            ValueError: If any verdict references unknown or unsaved evidence.
        """
        for verdict in self.claim_verdicts:
            if verdict.evidence_ids:
                _validate_evidence_id_list(
                    verdict.evidence_ids, f"verdict: {verdict.claim_statement[:30]}"
                )
        return self


class SkillNodeItem(BaseModel):
    name: str = Field(description="Name of the skill or technical concept.")
    slug: str = Field(description="Unique slug for the skill.")
    category: str = Field(description="e.g. Systems, Backend, Architecture, DevOps, Database.")
    candidate_status: Literal["verified", "in_progress", "gap"] = "in_progress"
    importance: Literal["mandatory", "preferred", "optional"] = "mandatory"
    description: str = Field(
        default="",
        description="Detailed explanation of what this skill covers for the target role.",
    )


class SkillEdgeItem(BaseModel):
    source: str = Field(description="Exact skill name from the skills list.")
    target: str = Field(description="Exact skill name from the skills list.")
    relation: str = Field(
        default="prerequisite", description="prerequisite | builds_on | complements"
    )


class SessionOutlineItem(BaseModel):
    session_id: str = Field(description="Unique session identifier, e.g. ses_1_internals.")
    title: str = Field(description="Session title.")
    estimated_minutes: int = Field(default=20, ge=5)
    focus_area: str = Field(description="Key engineering focus of this session.")


class SessionContentOutput(BaseModel):
    """Structured output for a single authored Guided Session."""

    session_id: str = Field(description="Matching session_id from outline.")
    title: str = Field(description="Session title.")
    estimated_minutes: int = Field(default=20, ge=5)
    focus_area: str = Field(description="Focus area.")
    content_markdown: str = Field(
        min_length=300,
        description="Concrete engineering walkthrough, CLI/code traces, and failure modes.",
    )
    summary: str = Field(description="1-sentence summary of this session.")


class LessonSessionItem(BaseModel):
    session_id: str = Field(description="Unique session identifier, e.g. ses_1_internals.")
    title: str = Field(description="Session title detailing low-level under-the-hood mechanism.")
    estimated_minutes: int = Field(default=20, ge=5)
    focus_area: str = Field(
        description="Architecture mechanics, kernel internals, concurrency invariants, or failure triage."
    )
    content_markdown: str = Field(
        description="Exhaustive under-the-hood technical session with concrete code patterns, failure modes, and execution traces."
    )


class LearningUnitItem(BaseModel):
    skill: str = Field(description="Skill name.")
    title: str = Field(description="Unit module title.")
    prerequisites: list[str] = Field(default_factory=list, description="Prerequisite skills.")
    estimated_minutes: int = Field(default=60, ge=10)
    summary: str = Field(description="Executive summary of this deep-dive module.")
    lesson_notes: str = Field(
        default="",
        description="Structured pre-session Lesson Notes: key takeaways, mental model, invariants, and checklist.",
    )
    depth_tier: str = Field(
        default="standard",
        description="CV-calibrated depth tier: refresher | standard | deep_dive.",
    )
    deep_dive_markdown: str = Field(
        min_length=400,
        description="Comprehensive in-depth technical explanation (at least 400 characters) covering architecture mechanics, code patterns, trade-offs, and failure modes.",
    )
    sessions: list[LessonSessionItem] = Field(
        default_factory=list,
        description="Granular deep-dive sessions teaching low-level under-the-hood systems, algorithms, invariants, and operational battle scars.",
    )
    session_outlines: list[SessionOutlineItem] = Field(
        default_factory=list,
        description="Lightweight outlines for parallel session-writer fan-out.",
    )
    evidence_ids: list[str] = Field(
        min_length=1,
        description="At least 1 evidence ID from input cited as provenance for this learning unit.",
    )


class CurriculumOutput(BaseModel):
    skills: list[SkillNodeItem] = Field(
        min_length=12,
        description="At least 12 interconnected skill nodes for the knowledge graph.",
    )
    relations: list[SkillEdgeItem] = Field(
        min_length=10,
        description="At least 10 relationships whose endpoints exactly match skills[].name.",
    )
    learning_units: list[LearningUnitItem] = Field(
        min_length=6,
        description="At least 6 prerequisite-ordered learning units with deep dive content.",
    )
    summary: str = Field(description="Summary of knowledge graph and curriculum path.")

    @model_validator(mode="after")
    def validate_skill_relations(self) -> "CurriculumOutput":
        """Ensure curriculum edges connect only declared skills.

        Returns:
            The validated model instance.

        Raises:
            ValueError: If a relation endpoint does not match a skill name.
        """
        _validate_skill_relation_names(self.skills, self.relations)
        return self


class CurriculumGraphOutput(BaseModel):
    skills: list[SkillNodeItem] = Field(
        min_length=12,
        description="At least 12 interconnected skill nodes for the knowledge graph.",
    )
    relations: list[SkillEdgeItem] = Field(
        min_length=10,
        description="At least 10 relationships whose endpoints exactly match skills[].name.",
    )
    summary: str = Field(description="Summary of the knowledge graph.")

    @model_validator(mode="after")
    def validate_skill_relations(self) -> "CurriculumGraphOutput":
        """Ensure graph edges connect only declared skill nodes.

        Returns:
            The validated model instance.

        Raises:
            ValueError: If a relation endpoint does not match a skill name.
        """
        _validate_skill_relation_names(self.skills, self.relations)
        return self


class LearningUnitBatchOutput(BaseModel):
    learning_units: list[LearningUnitItem] = Field(
        min_length=1,
        description="One prerequisite-aware learning unit per requested target skill.",
    )
    summary: str = Field(description="Summary of this batch of learning units.")


CURRICULUM_STAGE_SCHEMAS: dict[str, type[BaseModel]] = {
    "graph": CurriculumGraphOutput,
    "units": LearningUnitBatchOutput,
}


class PlanTaskItem(BaseModel):
    id: str = Field(description="Unique task identifier, e.g. task_research_1.")
    name: str = Field(description="Action-oriented task title.")
    assigned_agent: str = Field(
        description="Registered agent id responsible for this task: company-research | job-analysis | technical-research."
    )
    dependencies: list[str] = Field(
        default_factory=list,
        description="IDs of prerequisite tasks that must complete before this task executes.",
    )
    required: bool = Field(
        description="True if the run must fail when this task fails after retries; False if the run may continue with partial research. job-analysis must be required.",
    )


class PlanOutput(BaseModel):
    tasks: list[PlanTaskItem] = Field(
        min_length=1,
        max_length=15,
        description="Executable DAG tasks with strict dependencies and bounded depth.",
    )
    summary: str = Field(description="Strategic summary of the orchestration plan.")


class AdvisorReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Literal["approve", "revise", "block"]
    issue: Literal[
        "none",
        "off_objective",
        "unsupported_claim",
        "incomplete",
        "unsafe_method",
        "output_mismatch",
    ]
    target_stage: Literal[
        "research", "job", "synthesis", "curriculum", "questions", "plan"
    ] | None = None
    reason: str = Field(min_length=1, max_length=2000)
    recovery_strategy: str | None = Field(default=None, max_length=2000)

    @field_validator("reason", "recovery_strategy", mode="before")
    @classmethod
    def _cap_advisor_text(cls, value: Any) -> Any:
        """Trim overly verbose advisor text instead of failing structured output."""
        if isinstance(value, str) and len(value) > 2000:
            return value[:1997] + "..."
        return value

    @model_validator(mode="after")
    def validate_verdict_contract(self):
        """Enforce the cross-field rules between verdict, issue and recovery.

        ``approve`` must carry no issue or recovery data; ``revise`` requires a
        target stage and strategy; ``block`` must not include either. Reasons
        and strategies must not be whitespace-only.

        Returns:
            The validated model instance.

        Raises:
            ValueError: When any verdict/issue/recovery combination is invalid.
        """
        if not self.reason.strip():
            raise ValueError("reason must not be blank")
        if self.recovery_strategy is not None and len(self.recovery_strategy.strip()) == 0:
            raise ValueError("recovery_strategy must not be blank")
        if self.verdict == "approve":
            if self.issue != "none" or self.target_stage is not None or self.recovery_strategy is not None:
                raise ValueError("approve requires issue=none and no target or recovery strategy")
        elif self.issue == "none":
            raise ValueError("revise and block require a non-none issue")
        elif self.verdict == "revise":
            if self.target_stage is None or self.recovery_strategy is None:
                raise ValueError("revise requires a target stage and recovery strategy")
        elif self.target_stage is not None or self.recovery_strategy is not None:
            raise ValueError("block must not include a target stage or recovery strategy")
        return self


AGENT_OUTPUT_SCHEMAS: dict[str, type[BaseModel]] = {
    "planner": PlanOutput,
    "company-research": CompanyResearchOutput,
    "job-analysis": JobAnalysisOutput,
    "technical-research": TechnicalResearchOutput,
    "interview-generation": InterviewGenerationOutput,
    "evidence-evaluator": EvidenceEvaluatorOutput,
    "curriculum": CurriculumOutput,
    "lesson-writer": CurriculumOutput,
    "session-writer": SessionContentOutput,
    "systems-deep-dive": SystemsDeepDiveOutput,
    "advisor": AdvisorReview,
}
