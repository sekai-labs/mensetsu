import contextvars
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class SystemsDeepDiveOutput(BaseModel):
    summary: str = Field(
        description="Exhaustive architectural breakdown of the delegated subsystem."
    )
    subsystem: str = Field(
        description="The specific subsystem investigated, e.g. networking or storage."
    )
    evidence_ids: list[str] = Field(
        min_length=2,
        description="At least 2 distinct evidence IDs saved BY THIS EXECUTION demonstrating concrete implementation details.",
    )
    findings: list[str] = Field(
        min_length=2,
        description="Core operational findings, tradeoffs, and failure modes.",
    )

    @model_validator(mode="after")
    def validate_child_provenance(self) -> "SystemsDeepDiveOutput":
        """Require at least two distinct evidence items saved by this child.

        Helpers may not cite the parent's evidence, so only IDs registered in
        the current execution's context are accepted.

        Returns:
            The validated model instance.

        Raises:
            ValueError: When an ID belongs to another execution or fewer than
                two distinct IDs are supplied.
        """
        execution_saved = current_execution_saved_evidence_ids_var.get()
        if execution_saved is not None:
            invalid = [eid for eid in self.evidence_ids if eid not in execution_saved]
            if invalid:
                saved_list = sorted(list(execution_saved))
                raise ValueError(
                    f"Validation failed: systems-deep-dive MUST cite at least 2 distinct evidence items saved BY THIS EXECUTION. "
                    f"Evidence IDs {invalid} were not saved in this execution (cannot cite parent evidence). "
                    f"Evidence saved by this execution: {saved_list}. "
                    f"You MUST call 'read_source' on real sources and 'save_evidence' before emitting this output."
                )
        distinct = set(self.evidence_ids)
        if len(distinct) < 2:
            raise ValueError(
                f"Requires at least 2 distinct evidence_ids saved by this execution, got {len(distinct)} ({distinct})."
            )
        return self


class CompanyTechStackItem(BaseModel):
    name: str = Field(
        description="Technology or framework name (e.g. Tokio, PostgreSQL, Kubernetes)."
    )
    category: str = Field(
        description="Category (e.g. Language, Database, Infrastructure, Observability)."
    )
    evidence_ids: list[str] = Field(
        default_factory=list, description="IDs of saved evidence supporting this stack item."
    )
    verified: bool = Field(
        default=True, description="Whether this stack item is verified by primary evidence."
    )
    notes: str = Field(default="", description="Operational observations or production notes.")


class CompanyClaim(BaseModel):
    statement: str = Field(
        description="Verifiable factual statement about the company, architecture, or team."
    )
    category: Literal["architecture", "engineering_culture", "business", "operations"] = Field(
        description="architecture | engineering_culture | business | operations",
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score.")
    evidence_ids: list[str] = Field(description="IDs of saved evidence citations.")


class DossierChapterItem(BaseModel):
    id: str = Field(
        description="Unique slug or chapter identifier, e.g. executive-summary, edge-topology, regulatory-compliance."
    )
    title: str = Field(
        description="Descriptive chapter title decided dynamically based on the company's domain and architecture."
    )
    summary: str = Field(description="Summary of findings in this chapter.")
    content_markdown: str = Field(
        description="In-depth, evidence-backed narrative and analysis of this architectural or organizational facet."
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="Evidence citation IDs grounding this chapter's claims.",
    )


class CompanyResearchOutput(BaseModel):
    overview: str = Field(
        description="Comprehensive technical executive overview of company and mission."
    )
    business_model: str = Field(
        description="How the company operates, monetization, and target market."
    )
    engineering_culture: list[str] = Field(
        description="Observable traits of the engineering organization and practices."
    )
    operational_realities: list[str] = Field(
        default_factory=list,
        description="Concrete operational constraints (e.g., air-gapped on-premise networks, regulatory data residency, GPU edge appliances).",
    )
    tech_stack: list[CompanyTechStackItem] = Field(
        description="Verified technologies in production."
    )
    architecture_notes: list[str] = Field(
        description="System design patterns, consensus mechanisms, and data topologies."
    )
    interview_process_notes: list[str] = Field(
        description="Documented stages, rounds, and candidate evaluation criteria."
    )
    chapters: list[DossierChapterItem] = Field(
        default_factory=list,
        description="Agent-decided custom document outline and in-depth chapters investigating the company's real operational and engineering landscape.",
    )
    claims: list[CompanyClaim] = Field(
        min_length=8,
        description="At least 8 evidence-backed claims extracted from authoritative sources.",
    )
    summary: str = Field(
        description="Concise synthesis for workflow ledger and execution overview."
    )

    @model_validator(mode="after")
    def validate_provenance(self) -> "CompanyResearchOutput":
        """Validate claim and tech-stack citations against saved evidence.

        Requires at least four distinct evidence IDs across claims and stack
        entries, ensuring the dossier is grounded in fetched sources.

        Returns:
            The validated model instance.

        Raises:
            ValueError: On unsaved evidence IDs or fewer than four distinct IDs.
        """
        all_ev_ids = []
        for claim in self.claims:
            _validate_evidence_id_list(claim.evidence_ids, f"claim: {claim.statement[:30]}")
            all_ev_ids.extend(claim.evidence_ids)
        for item in self.tech_stack:
            if item.evidence_ids:
                _validate_evidence_id_list(item.evidence_ids, f"tech_stack: {item.name}")
                all_ev_ids.extend(item.evidence_ids)
        distinct_ev = set(all_ev_ids)
        required_min = _required_distinct_evidence_count(4)
        if len(distinct_ev) < required_min:
            raise ValueError(
                f"CompanyResearchOutput requires at least {required_min} distinct saved evidence IDs, but only {len(distinct_ev)} provided ({distinct_ev}). "
                f"You MUST use 'read_source' and 'save_evidence' to collect at least {required_min} authoritative citations."
            )
        return self


class JobRequirementItem(BaseModel):
    skill: str = Field(description="Skill, technology, or architectural competency.")
    level: str = Field(
        default="proficient", description="foundational | proficient | expert | master"
    )
    required: Literal["required", "preferred"] = Field(
        description="Whether explicitly required or preferred."
    )
    quote: str = Field(description="Verbatim snippet from the job description.")


class JobAnalysisOutput(BaseModel):
    role_summary: str = Field(description="Structured summary of the role, seniority, and mandate.")
    requirements: list[JobRequirementItem] = Field(
        description="Exhaustive structured list of technical competencies."
    )
    responsibilities: list[str] = Field(
        description="Core operational and architectural duties expected."
    )
    seniority_signals: list[str] = Field(
        description="Indicators of seniority scope, ownership, and leadership expectations."
    )
    evidence_ids: list[str] = Field(
        min_length=1,
        description="At least 1 saved evidence citation from the job description or primary role documentation.",
    )
    summary: str = Field(description="Executive summary of candidate expectations.")

    @model_validator(mode="after")
    def validate_provenance(self) -> "JobAnalysisOutput":
        """Validate that job-analysis evidence IDs were actually saved.

        Returns:
            The validated model instance.

        Raises:
            ValueError: If any evidence ID is unknown or unsaved.
        """
        _validate_evidence_id_list(self.evidence_ids, "job_analysis: evidence_ids")
        return self


class TechnicalTopicItem(BaseModel):
    name: str = Field(
        description="Core technical or architectural topic (e.g. Distributed Consensus, LSM-Trees)."
    )
    why_it_matters: str = Field(
        description="Why this topic is crucial for the company's systems or target role."
    )
    key_concepts: list[str] = Field(
        description="Underlying mechanisms, tradeoffs, and theoretical foundations."
    )
    pitfalls: list[str] = Field(
        description="Common architectural failure modes, anti-patterns, or scaling bottlenecks."
    )
    evidence_ids: list[str] = Field(
        default_factory=list, description="IDs of saved evidence supporting this topic."
    )


class TechnicalResearchOutput(BaseModel):
    topics: list[TechnicalTopicItem] = Field(
        description="Deep dive technical topics relevant to the engineering stack."
    )
    architecture_topology: dict[str, str] = Field(
        default_factory=dict,
        description="Topology key-values: system_type, sync_mechanism, data_stores, components.",
    )
    summary: str = Field(description="Summary of technical stack research findings.")

    @model_validator(mode="after")
    def validate_provenance(self) -> "TechnicalResearchOutput":
        """Validate topic citations and enforce four distinct evidence IDs.

        Returns:
            The validated model instance.

        Raises:
            ValueError: On unsaved evidence IDs or fewer than four distinct IDs
                across all topics.
        """
        all_ev_ids = []
        for topic in self.topics:
            if topic.evidence_ids:
                _validate_evidence_id_list(topic.evidence_ids, f"topic: {topic.name}")
                all_ev_ids.extend(topic.evidence_ids)
        distinct_ev = set(all_ev_ids)
        required_min = _required_distinct_evidence_count(4)
        if len(distinct_ev) < required_min:
            raise ValueError(
                f"TechnicalResearchOutput requires at least {required_min} distinct saved evidence IDs across topics, but only {len(distinct_ev)} provided ({distinct_ev}). "
                f"You MUST use 'read_source' and 'save_evidence' to collect at least {required_min} technical citations."
            )
        return self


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
    wording_improvements: list[dict[str, str]] = Field(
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


class SkillEdgeItem(BaseModel):
    source: str = Field(description="Exact skill name from the skills list.")
    target: str = Field(description="Exact skill name from the skills list.")
    relation: str = Field(
        default="prerequisite", description="prerequisite | builds_on | complements"
    )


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
    deep_dive_markdown: str = Field(
        min_length=400,
        description="Comprehensive in-depth technical explanation (at least 400 characters) covering architecture mechanics, code patterns, trade-offs, and failure modes.",
    )
    sessions: list[LessonSessionItem] = Field(
        default_factory=list,
        description="Granular deep-dive sessions teaching low-level under-the-hood systems, algorithms, invariants, and operational battle scars.",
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
    "systems-deep-dive": SystemsDeepDiveOutput,
    "advisor": AdvisorReview,
}
