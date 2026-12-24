from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from .core import utc_now
from .graphs_and_pages import EventsHistoryPageResponse
from .payloads import (
    AdvisorReplanRequestedPayload,
    AdvisorReviewedPayload,
    AgentActivityPayload,
    AgentCompletedPayload,
    AgentFailedPayload,
    AgentModelUsagePayload,
    AgentStartedPayload,
    ArtifactCreatedPayload,
    CheckpointCreatedPayload,
    DelegationAcceptedPayload,
    DelegationCompletedPayload,
    DelegationFailedPayload,
    DelegationRequestedPayload,
    DelegationStartedPayload,
    EvidenceSavedPayload,
    ExecutionResumedPayload,
    FindingSavedPayload,
    PlanCreatedPayload,
    PlanRevisedPayload,
    TaskAddedPayload,
    TaskBlockedPayload,
    TaskCompletedPayload,
    TaskFailedPayload,
    TaskQueuedPayload,
    TaskRemovedPayload,
    TaskRetryingPayload,
    TaskStartedPayload,
    ToolCompletedPayload,
    ToolFailedPayload,
    ToolStartedPayload,
    WorkerRecoveredPayload,
    WorkflowCancelledPayload,
    WorkflowCompletedPayload,
    WorkflowCreatedPayload,
    WorkflowFailedPayload,
    WorkflowRetryingPayload,
    WorkflowStartedPayload,
)


class BaseExecutionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    event_id: str
    run_id: str
    seq: int
    ts: datetime = Field(default_factory=utc_now)
    task_id: str | None = None
    execution_id: str | None = None
    parent_execution_id: str | None = None
    tool_invocation_id: str | None = None
    correlation_id: str | None = None
    trace_id: str | None = None


class WorkflowCreatedEvent(BaseExecutionEvent):
    type: Literal["workflow.created"] = "workflow.created"
    payload: WorkflowCreatedPayload


class WorkflowStartedEvent(BaseExecutionEvent):
    type: Literal["workflow.started"] = "workflow.started"
    payload: WorkflowStartedPayload


class WorkflowCompletedEvent(BaseExecutionEvent):
    type: Literal["workflow.completed"] = "workflow.completed"
    payload: WorkflowCompletedPayload


class WorkflowFailedEvent(BaseExecutionEvent):
    type: Literal["workflow.failed"] = "workflow.failed"
    payload: WorkflowFailedPayload


class WorkflowRetryingEvent(BaseExecutionEvent):
    type: Literal["workflow.retrying"] = "workflow.retrying"
    payload: WorkflowRetryingPayload


class WorkflowCancelledEvent(BaseExecutionEvent):
    type: Literal["workflow.cancelled"] = "workflow.cancelled"
    payload: WorkflowCancelledPayload


class PlanCreatedEvent(BaseExecutionEvent):
    type: Literal["plan.created"] = "plan.created"
    payload: PlanCreatedPayload


class PlanRevisedEvent(BaseExecutionEvent):
    type: Literal["plan.revised"] = "plan.revised"
    payload: PlanRevisedPayload


class TaskAddedEvent(BaseExecutionEvent):
    type: Literal["task.added"] = "task.added"
    payload: TaskAddedPayload


class TaskRemovedEvent(BaseExecutionEvent):
    type: Literal["task.removed"] = "task.removed"
    payload: TaskRemovedPayload


class TaskQueuedEvent(BaseExecutionEvent):
    type: Literal["task.queued"] = "task.queued"
    payload: TaskQueuedPayload


class TaskStartedEvent(BaseExecutionEvent):
    type: Literal["task.started"] = "task.started"
    payload: TaskStartedPayload


class TaskCompletedEvent(BaseExecutionEvent):
    type: Literal["task.completed"] = "task.completed"
    payload: TaskCompletedPayload


class TaskFailedEvent(BaseExecutionEvent):
    type: Literal["task.failed"] = "task.failed"
    payload: TaskFailedPayload


class TaskRetryingEvent(BaseExecutionEvent):
    type: Literal["task.retrying"] = "task.retrying"
    payload: TaskRetryingPayload


class TaskBlockedEvent(BaseExecutionEvent):
    type: Literal["task.blocked"] = "task.blocked"
    payload: TaskBlockedPayload


class AgentStartedEvent(BaseExecutionEvent):
    type: Literal["agent.started"] = "agent.started"
    payload: AgentStartedPayload


class AgentActivityEvent(BaseExecutionEvent):
    type: Literal["agent.activity"] = "agent.activity"
    payload: AgentActivityPayload


class AgentModelUsageEvent(BaseExecutionEvent):
    type: Literal["agent.model_usage"] = "agent.model_usage"
    payload: AgentModelUsagePayload

class AgentCompletedEvent(BaseExecutionEvent):
    type: Literal["agent.completed"] = "agent.completed"
    payload: AgentCompletedPayload


class AgentFailedEvent(BaseExecutionEvent):
    type: Literal["agent.failed"] = "agent.failed"
    payload: AgentFailedPayload


class AdvisorReviewedEvent(BaseExecutionEvent):
    type: Literal["advisor.reviewed"] = "advisor.reviewed"
    payload: AdvisorReviewedPayload


class AdvisorReplanRequestedEvent(BaseExecutionEvent):
    type: Literal["advisor.replan_requested"] = "advisor.replan_requested"
    payload: AdvisorReplanRequestedPayload


class DelegationRequestedEvent(BaseExecutionEvent):
    type: Literal["delegation.requested"] = "delegation.requested"
    payload: DelegationRequestedPayload


class DelegationAcceptedEvent(BaseExecutionEvent):
    type: Literal["delegation.accepted"] = "delegation.accepted"
    payload: DelegationAcceptedPayload


class DelegationStartedEvent(BaseExecutionEvent):
    type: Literal["delegation.started"] = "delegation.started"
    payload: DelegationStartedPayload


class DelegationCompletedEvent(BaseExecutionEvent):
    type: Literal["delegation.completed"] = "delegation.completed"
    payload: DelegationCompletedPayload


class DelegationFailedEvent(BaseExecutionEvent):
    type: Literal["delegation.failed"] = "delegation.failed"
    payload: DelegationFailedPayload


class ToolStartedEvent(BaseExecutionEvent):
    type: Literal["tool.started"] = "tool.started"
    payload: ToolStartedPayload


class ToolCompletedEvent(BaseExecutionEvent):
    type: Literal["tool.completed"] = "tool.completed"
    payload: ToolCompletedPayload


class ToolFailedEvent(BaseExecutionEvent):
    type: Literal["tool.failed"] = "tool.failed"
    payload: ToolFailedPayload


class ArtifactCreatedEvent(BaseExecutionEvent):
    type: Literal["artifact.created"] = "artifact.created"
    payload: ArtifactCreatedPayload


class FindingSavedEvent(BaseExecutionEvent):
    type: Literal["finding.saved"] = "finding.saved"
    payload: FindingSavedPayload


class EvidenceSavedEvent(BaseExecutionEvent):
    type: Literal["evidence.saved"] = "evidence.saved"
    payload: EvidenceSavedPayload


class CheckpointCreatedEvent(BaseExecutionEvent):
    type: Literal["checkpoint.created"] = "checkpoint.created"
    payload: CheckpointCreatedPayload


class ExecutionResumedEvent(BaseExecutionEvent):
    type: Literal["execution.resumed"] = "execution.resumed"
    payload: ExecutionResumedPayload


class WorkerRecoveredEvent(BaseExecutionEvent):
    type: Literal["worker.recovered"] = "worker.recovered"
    payload: WorkerRecoveredPayload


ExecutionEvent = Annotated[
    Union[
        WorkflowCreatedEvent,
        WorkflowStartedEvent,
        WorkflowCompletedEvent,
        WorkflowFailedEvent,
        WorkflowCancelledEvent,
        WorkflowRetryingEvent,
        PlanCreatedEvent,
        PlanRevisedEvent,
        TaskAddedEvent,
        TaskRemovedEvent,
        TaskQueuedEvent,
        TaskStartedEvent,
        TaskCompletedEvent,
        TaskFailedEvent,
        TaskRetryingEvent,
        TaskBlockedEvent,
        AgentStartedEvent,
        AgentActivityEvent,
        AgentCompletedEvent,
        AgentModelUsageEvent,
        AgentFailedEvent,
        DelegationRequestedEvent,
        DelegationAcceptedEvent,
        DelegationStartedEvent,
        DelegationCompletedEvent,
        DelegationFailedEvent,
        ToolStartedEvent,
        ToolCompletedEvent,
        ToolFailedEvent,
        ArtifactCreatedEvent,
        FindingSavedEvent,
        EvidenceSavedEvent,
        CheckpointCreatedEvent,
        ExecutionResumedEvent,
        WorkerRecoveredEvent,
        AdvisorReviewedEvent,
        AdvisorReplanRequestedEvent,
    ],
    Field(discriminator="type"),
]


EventsHistoryPageResponse.model_rebuild()
