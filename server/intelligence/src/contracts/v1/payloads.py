from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from .core import ArtifactType, WorkflowType


class WorkflowCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: str
    workspace_id: str
    user_id: str
    type: WorkflowType


class WorkflowStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_revision: int
    initial_tasks_count: int


class WorkflowCompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    duration_ms: float
    total_tasks: int
    artifacts_count: int
    degraded: bool = False
    degraded_reasons: list[str] = Field(default_factory=list)


class WorkflowFailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: str
    failed_task_id: str | None = None


class WorkflowRetryingPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt: int
    next_attempt: int
    delay_ms: int
    error_category: str


class WorkflowCancelledPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str
    cancelled_by: str


class PlanTaskItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    assigned_agent: str
    dependencies: list[str] = Field(default_factory=list)
    required: bool


class PlanCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int
    tasks: list[PlanTaskItem]


class PlanRevisedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int
    added_tasks: list[str] = Field(default_factory=list)
    removed_tasks: list[str] = Field(default_factory=list)
    reason: str


class TaskAddedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    name: str
    assigned_agent: str
    dependencies: list[str] = Field(default_factory=list)
    added_in_revision: int


class TaskRemovedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    reason: str


class TaskQueuedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    priority: int = 0


class TaskStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    attempt: int
    assigned_agent: str


class TaskCompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    duration_ms: float
    output_summary: str = ""


class TaskFailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    attempt: int
    error: str
    can_retry: bool = False


class TaskRetryingPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    next_attempt: int
    delay_ms: int
    mode: str | None = None


class TaskBlockedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    blocked_by_task_id: str | None = None
    agent_id: str | None = None
    attempt: int | None = None
    attempts: int | None = None
    can_retry: bool | None = None
    reason: str | None = None
    category: str | None = None
    allowed_tools: list[str] | None = None
    delegation_permissions: list[str] | None = None
    last_strategy: str | None = None
    partial_output_available: bool | None = None
    needs: str | None = None
    unit_failures: list[dict[str, Any]] | None = None


class AgentStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    agent_id: str
    objective: str
    model: str
    stage: str | None = None
    context_measurement: dict[str, Any] | None = None
    wall_time_budget_ms: float | None = None
    model_calls_budget: int | None = None
    tool_calls_budget: int | None = None


class AgentActivityPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    activity_type: str
    description: str


class AgentModelUsagePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str
    model_provider: str
    model_name: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cached_tokens: int = 0

class AgentCompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    summary: str
    tool_calls: int
    tokens_used: int


class AgentFailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    error: str


class DelegationRequestedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parent_execution_id: str
    target_agent: str
    reason: str


class DelegationAcceptedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delegation_id: str
    child_execution_id: str


class DelegationStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delegation_id: str
    child_execution_id: str


class DelegationCompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delegation_id: str
    child_execution_id: str
    summary: str


class DelegationFailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delegation_id: str
    error: str


class ToolStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_invocation_id: str
    tool_name: str
    sanitized_input: dict[str, Any] = Field(default_factory=dict)


class ToolCompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_invocation_id: str
    tool_name: str
    duration_ms: float
    summary: str


class ToolFailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_invocation_id: str
    tool_name: str
    error: str


class ArtifactCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    artifact_id: str
    type: ArtifactType
    title: str
    surreal_record_id: str | None = None


class FindingSavedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding_id: str
    category: str
    claim: str
    confidence: float
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceSavedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    url: str
    title: str
    chunk_count: int


class CheckpointCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thread_id: str
    checkpoint_id: str
    step: int


class ExecutionResumedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thread_id: str
    from_step: int


class WorkerRecoveredPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worker_id: str
    run_id: str
    resumed_tasks_count: int


class AdvisorReviewedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    agent_id: str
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
    reason: str


class AdvisorReplanRequestedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_id: str
    agent_id: str
    target_stage: Literal[
        "research", "job", "synthesis", "curriculum", "questions", "plan"
    ]
    attempt: int
    reason: str


EventPayload = Union[
    WorkflowCreatedPayload,
    WorkflowStartedPayload,
    WorkflowCompletedPayload,
    WorkflowFailedPayload,
    WorkflowCancelledPayload,
    WorkflowRetryingPayload,
    PlanCreatedPayload,
    PlanRevisedPayload,
    TaskAddedPayload,
    TaskRemovedPayload,
    TaskQueuedPayload,
    TaskStartedPayload,
    TaskCompletedPayload,
    TaskFailedPayload,
    TaskRetryingPayload,
    TaskBlockedPayload,
    AgentStartedPayload,
    AgentActivityPayload,
    AgentModelUsagePayload,
    AgentCompletedPayload,
    AgentFailedPayload,
    DelegationRequestedPayload,
    DelegationAcceptedPayload,
    DelegationStartedPayload,
    DelegationCompletedPayload,
    DelegationFailedPayload,
    ToolStartedPayload,
    ToolCompletedPayload,
    ToolFailedPayload,
    ArtifactCreatedPayload,
    FindingSavedPayload,
    EvidenceSavedPayload,
    CheckpointCreatedPayload,
    ExecutionResumedPayload,
    WorkerRecoveredPayload,
    AdvisorReviewedPayload,
    AdvisorReplanRequestedPayload,


]

