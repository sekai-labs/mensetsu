from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .common import (
    _required_distinct_evidence_count,
    _validate_evidence_id_list,
    current_execution_saved_evidence_ids_var,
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


