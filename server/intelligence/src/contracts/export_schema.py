import json
from pathlib import Path

from pydantic.json_schema import models_json_schema

from src.contracts.v1 import (
    AdvisorReplanRequestedEvent,
    AdvisorReviewedEvent,
    AgentActivityEvent,
    AgentCompletedEvent,
    AgentExecution,
    AgentExecutionsPageResponse,
    AgentFailedEvent,
    AgentModelUsageEvent,
    AgentStartedEvent,
    Artifact,
    ArtifactCreatedEvent,
    ArtifactsPageResponse,
    CheckpointCreatedEvent,
    Delegation,
    DelegationAcceptedEvent,
    DelegationCompletedEvent,
    DelegationFailedEvent,
    DelegationGraphResponse,
    DelegationRequestedEvent,
    DelegationsPageResponse,
    DelegationStartedEvent,
    EventsHistoryPageResponse,
    EvidenceSavedEvent,
    ExecutionResumedEvent,
    FindingSavedEvent,
    LogEntry,
    LogsPageResponse,
    PlanCreatedEvent,
    PlanRevisedEvent,
    RunsPageResponse,
    TaskAddedEvent,
    TaskBlockedEvent,
    TaskCompletedEvent,
    TaskFailedEvent,
    TaskGraphResponse,
    TaskQueuedEvent,
    TaskRemovedEvent,
    TaskRetryingEvent,
    TaskStartedEvent,
    ToolCompletedEvent,
    ToolFailedEvent,
    ToolInvocation,
    ToolInvocationsPageResponse,
    ToolOutputResponse,
    ToolStartedEvent,
    WorkerRecoveredEvent,
    WorkflowCancelledEvent,
    WorkflowCompletedEvent,
    WorkflowCreatedEvent,
    WorkflowDefinition,
    WorkflowFailedEvent,
    WorkflowRetryingEvent,
    WorkflowRun,
    WorkflowStartedEvent,
    WorkflowTask,
)


def generate_workflows_v1_schema() -> dict:
    """Build the JSON schema for every public v1 workflow contract model.

    Returns:
        A top-level schema keyed by model name, generated with Pydantic's
        ``models_json_schema`` under the public contracts title.
    """
    models = [
        (WorkflowDefinition, "validation"),
        (WorkflowRun, "validation"),
        (WorkflowTask, "validation"),
        (AgentExecution, "validation"),
        (ToolInvocation, "validation"),
        (Delegation, "validation"),
        (Artifact, "validation"),
        (LogEntry, "validation"),
        (TaskGraphResponse, "validation"),
        (DelegationGraphResponse, "validation"),
        (RunsPageResponse, "validation"),
        (LogsPageResponse, "validation"),
        (EventsHistoryPageResponse, "validation"),
        (ToolInvocationsPageResponse, "validation"),
        (AgentExecutionsPageResponse, "validation"),
        (DelegationsPageResponse, "validation"),
        (ArtifactsPageResponse, "validation"),
        (ToolOutputResponse, "validation"),
        (WorkflowCreatedEvent, "validation"),
        (WorkflowStartedEvent, "validation"),
        (WorkflowCompletedEvent, "validation"),
        (WorkflowFailedEvent, "validation"),
        (WorkflowCancelledEvent, "validation"),
        (WorkflowRetryingEvent, "validation"),
        (PlanCreatedEvent, "validation"),
        (PlanRevisedEvent, "validation"),
        (TaskAddedEvent, "validation"),
        (TaskRemovedEvent, "validation"),
        (TaskQueuedEvent, "validation"),
        (TaskStartedEvent, "validation"),
        (TaskCompletedEvent, "validation"),
        (TaskFailedEvent, "validation"),
        (TaskRetryingEvent, "validation"),
        (TaskBlockedEvent, "validation"),
        (AgentStartedEvent, "validation"),
        (AgentActivityEvent, "validation"),
        (AgentModelUsageEvent, "validation"),
        (AgentCompletedEvent, "validation"),
        (AgentFailedEvent, "validation"),
        (DelegationRequestedEvent, "validation"),
        (DelegationAcceptedEvent, "validation"),
        (DelegationStartedEvent, "validation"),
        (DelegationCompletedEvent, "validation"),
        (DelegationFailedEvent, "validation"),
        (ToolStartedEvent, "validation"),
        (ToolCompletedEvent, "validation"),
        (ToolFailedEvent, "validation"),
        (ArtifactCreatedEvent, "validation"),
        (FindingSavedEvent, "validation"),
        (EvidenceSavedEvent, "validation"),
        (CheckpointCreatedEvent, "validation"),
        (ExecutionResumedEvent, "validation"),
        (WorkerRecoveredEvent, "validation"),
        (AdvisorReviewedEvent, "validation"),
        (AdvisorReplanRequestedEvent, "validation"),
    ]
    _, top_level_schema = models_json_schema(
        models,
        title="MensetsuWorkflowsV1Schemas",
        description="Public v1 Workflow and Multi-Agent Orchestration Contracts",
    )
    return top_level_schema


def main():
    """Regenerate and write the public workflow JSON schema artifact.

    Resolves the repository root, creates the schema directory if needed, and
    overwrites ``contracts/rest/schema/workflows.v1.json`` with two-space
    indented JSON plus a trailing newline.
    """

    repo_root = Path(__file__).resolve().parents[4]

    schema_path = repo_root / "contracts" / "rest" / "schema" / "workflows.v1.json"
    schema_path.parent.mkdir(parents=True, exist_ok=True)

    schema = generate_workflows_v1_schema()
    serialized = json.dumps(schema, indent=2) + "\n"

    schema_path.write_text(serialized)
    print(f"Exported schema to {schema_path}")


if __name__ == "__main__":
    main()
