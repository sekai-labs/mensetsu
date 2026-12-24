from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime.

    Used as the default timestamp factory for contract models so all emitted
    timestamps are UTC regardless of host timezone.

    Returns:
        A ``datetime`` with ``timezone.utc`` set.
    """
    return datetime.now(timezone.utc)


WorkflowType = Literal["static", "dynamic", "hybrid"]
RunStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
TaskStatus = Literal[
    "pending",
    "queued",
    "running",
    "completed",
    "failed",
    "timeout",
    "retrying",
    "blocked",
    "cancelled",
    "skipped",
]
ExecutionStatus = Literal["pending", "running", "completed", "failed", "cancelled"]
ToolStatus = Literal["pending", "running", "completed", "failed"]
DelegationStatus = Literal["requested", "accepted", "running", "completed", "failed", "rejected"]
LogSeverity = Literal["debug", "info", "warn", "error"]
ErrorCategory = Literal[
    "network", "rate_limit", "budget_exceeded", "llm_error", "validation_error", "internal_error"
]
ArtifactType = Literal[
    "research_report",
    "finding",
    "evidence",
    "question_set",
    "recommendation",
    "validation_result",
    "routing_decision",
]
ArtifactReviewStatus = Literal["pending", "approved", "rejected", "superseded"]


class WorkflowProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_tasks: int = 0
    pending: int = 0
    queued: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0
    retrying: int = 0
    blocked: int = 0
    cancelled: int = 0
    skipped: int = 0
    percentage: int | None = None
    estimate: bool = False
    phase_index: int | None = None
    phase_count: int | None = None


class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    type: WorkflowType
    version: str = "1.0.0"
    description: str
    default_max_retries: int = 3
    supported_agents: list[str] = Field(default_factory=list)


class WorkflowRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    workflow_id: str
    workflow_name: str
    workspace_id: str
    user_id: str
    type: WorkflowType
    status: RunStatus
    current_phase: str = "initialization"
    plan_revision: int = 1
    final_revision_target: str | None = None
    final_revisions_used: int = 0
    progress: WorkflowProgress = Field(default_factory=WorkflowProgress)
    last_seq: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_ms: float | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    error_message: str | None = None
    degraded: bool = False
    degraded_reasons: list[str] = Field(default_factory=list)


class WorkflowTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    task_type: str
    name: str
    assigned_agent: str
    dependencies: list[str] = Field(default_factory=list)
    status: TaskStatus = "pending"
    attempt: int = 1
    required: bool = True
    added_in_revision: int = 1
    superseded_in_revision: int | None = None
    execution_ids: list[str] = Field(default_factory=list)
    input_data: dict[str, Any] = Field(default_factory=dict)
    output_data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ExecutionNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: datetime = Field(default_factory=utc_now)
    text: str


class ExecutionBudgets(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_calls: int = 10
    tool_calls: int = 20
    tokens_in: int = 120000
    tokens_out: int = 24000
    wall_time_ms: float = 120000.0
    external_requests: int = 25


class ExecutionBudgetsUsed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_calls: int = 0
    tool_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    wall_time_ms: float = 0.0
    external_requests: int = 0


class ToolInvocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    execution_id: str
    tool_name: str
    status: ToolStatus = "pending"
    duration_ms: float = 0.0
    sanitized_input: dict[str, Any] = Field(default_factory=dict)
    output_summary: str = ""
    output_ref: str | None = None
    error: str | None = None
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None


class Delegation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    parent_execution_id: str
    child_execution_id: str
    parent_agent_id: str
    child_agent_id: str
    delegation_task_id: str
    objective: str
    reason: str
    depth: int = 1
    status: DelegationStatus = "requested"
    input_artifact_ids: list[str] = Field(default_factory=list)
    output_artifact_ids: list[str] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None


class AgentExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    task_id: str
    parent_execution_id: str | None = None
    child_execution_ids: list[str] = Field(default_factory=list)
    agent_id: str
    objective: str = ""
    status: ExecutionStatus = "pending"
    delegation_depth: int = 0
    retries: int = 0
    current_activity: str | None = None
    model_provider: str = ""
    model_name: str = ""
    budgets: ExecutionBudgets = Field(default_factory=ExecutionBudgets)
    budgets_used: ExecutionBudgetsUsed = Field(default_factory=ExecutionBudgetsUsed)
    tool_call_count: int = 0
    notes: list[ExecutionNote] = Field(default_factory=list)
    artifact_ids: list[str] = Field(default_factory=list)
    public_summary: str = ""
    error: str | None = None
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None


class SourceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str


class EvidenceProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_url: str
    title: str
    retrieved_at: datetime = Field(default_factory=utc_now)
    snippet: str
    confidence: float = Field(ge=0.0, le=1.0)


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    task_id: str | None = None
    agent_execution_id: str | None = None
    type: ArtifactType
    title: str
    version: int = 1
    surreal_record_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    source_links: list[SourceLink] = Field(default_factory=list)
    evidence: EvidenceProvenance | None = None
    content: dict[str, Any] | str = Field(default_factory=dict)
    review_status: ArtifactReviewStatus = "approved"
    created_at: datetime = Field(default_factory=utc_now)


class LogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    seq: int | None = None
    task_id: str | None = None
    execution_id: str | None = None
    tool_invocation_id: str | None = None
    trace_id: str | None = None
    component: str = "orchestration"
    severity: LogSeverity = "info"
    message: str
    duration_ms: float | None = None
    error_category: ErrorCategory | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    ts: datetime = Field(default_factory=utc_now)


