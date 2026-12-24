from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from .core import (
    AgentExecution,
    Artifact,
    Delegation,
    DelegationStatus,
    ExecutionStatus,
    LogEntry,
    TaskStatus,
    ToolInvocation,
    WorkflowRun,
)

if TYPE_CHECKING:
    from .events import ExecutionEvent

class TaskGraphNodeData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus
    assigned_agent: str
    attempt: int
    task_type: str
    required: bool
    added_in_revision: int
    superseded_in_revision: int | None = None
    execution_ids: list[str] = Field(default_factory=list)
    group: str = "default"


class TaskGraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    type: str = "task"
    data: TaskGraphNodeData


class TaskGraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    kind: Literal["dependency"] = "dependency"


class TaskGraphResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[TaskGraphNode]
    edges: list[TaskGraphEdge]


class DelegationGraphNodeData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ExecutionStatus
    task_id: str
    agent_id: str


class DelegationGraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    type: str = "agent"
    data: DelegationGraphNodeData


class DelegationGraphEdgeData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delegation_id: str
    objective: str
    status: DelegationStatus
    created_at: datetime
    parent_agent_id: str
    child_agent_id: str


class DelegationGraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    kind: Literal["delegation"] = "delegation"
    data: DelegationGraphEdgeData


class DelegationGraphResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[DelegationGraphNode]
    edges: list[DelegationGraphEdge]


class RunsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[WorkflowRun]
    next_cursor: str | None = None


class LogsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[LogEntry]
    next_cursor: str | None = None


class EventsHistoryPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list["ExecutionEvent"]
    next_after_seq: int | None = None
    last_seq: int = 0


class ToolInvocationsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ToolInvocation]
    next_cursor: str | None = None

class AgentExecutionsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[AgentExecution]
    next_cursor: str | None = None


class DelegationsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Delegation]
    next_cursor: str | None = None


class ArtifactsPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Artifact]
    next_cursor: str | None = None


class ToolOutputResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_invocation_id: str
    offset: int
    limit: int
    total_bytes: int
    has_more: bool
    content: str


