import pytest

from src.contracts.v1 import (
    AgentExecution,
    Artifact,
    Delegation,
    ToolInvocation,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration.ledger import SurrealLedgerRepository


@pytest.mark.asyncio
async def test_schema_full_minimal_and_full_records():
    ledger = SurrealLedgerRepository()
    run_id = "test_run_schema_full_v1"

    min_run = WorkflowRun(
        id=run_id,
        workflow_id="interview-preparation-static",
        workflow_name="Static",
        workspace_id="ws_schema_test",
        user_id="usr_schema_test",
        type="static",
        status="running",
    )
    await ledger.create_workflow_run(min_run)
    fetched_min_run = await ledger.get_workflow_run(run_id)
    assert fetched_min_run is not None

    task = WorkflowTask(
        id=f"task_{run_id[:8]}",
        run_id=run_id,
        task_type="research",
        name="Test Task",
        assigned_agent="company-research",
        status="completed",
    )
    await ledger.save_task(task)
    fetched_task = await ledger.get_task(run_id, task.id)
    assert fetched_task is not None

    agent_exec = AgentExecution(
        id=f"exec_{run_id[:8]}",
        run_id=run_id,
        task_id=task.id,
        agent_id="company-research",
        objective="Analyze culture",
        status="completed",
    )
    await ledger.save_agent_execution(agent_exec)
    fetched_agent = await ledger.get_agent_execution(run_id, agent_exec.id)
    assert fetched_agent is not None

    second_agent = AgentExecution(
        id=f"exec_{run_id[:8]}_second",
        run_id=run_id,
        task_id=task.id,
        agent_id="technical-research",
        objective="Confirm implementation details",
        status="completed",
    )
    await ledger.save_agent_execution(second_agent)
    first_agent_page = await ledger.list_agent_executions_page(run_id, None, 1)
    assert len(first_agent_page.items) == 1
    assert first_agent_page.next_cursor is not None
    second_agent_page = await ledger.list_agent_executions_page(
        run_id, first_agent_page.next_cursor, 1
    )
    assert len(second_agent_page.items) == 1
    assert second_agent_page.next_cursor is None
    assert first_agent_page.items[0].id != second_agent_page.items[0].id


    tool_inv = ToolInvocation(
        id=f"tool_{run_id[:8]}",
        execution_id=agent_exec.id,
        tool_name="web_search",
        status="completed",
    )
    await ledger.save_tool_invocation(tool_inv, run_id=run_id)
    fetched_tool = await ledger.get_tool_invocation(run_id, tool_inv.id)

    second_tool = ToolInvocation(
        id=f"tool_{run_id[:8]}_second",
        execution_id=agent_exec.id,
        tool_name="read_source",
        status="completed",
    )
    await ledger.save_tool_invocation(second_tool, run_id=run_id)
    first_tool_page = await ledger.list_tools_for_execution(agent_exec.id, limit=1)
    assert len(first_tool_page.items) == 1
    assert first_tool_page.next_cursor is not None
    second_tool_page = await ledger.list_tools_for_execution(
        agent_exec.id, cursor=first_tool_page.next_cursor, limit=1
    )
    assert len(second_tool_page.items) == 1
    assert second_tool_page.next_cursor is None
    assert first_tool_page.items[0].id != second_tool_page.items[0].id

    assert fetched_tool is not None

    delegation = Delegation(
        id=f"del_{run_id[:8]}",
        run_id=run_id,
        parent_execution_id=agent_exec.id,
        child_execution_id=agent_exec.id,
        parent_agent_id="company-research",
        child_agent_id="technical-research",
        delegation_task_id=task.id,
        objective="Deep blog search",
        reason="Architecture expertise",
        status="completed",
    )
    await ledger.save_delegation(delegation)
    delegations = await ledger.list_delegations_for_run(run_id)
    assert len(delegations) >= 1

    second_delegation = Delegation(
        id=f"del_{run_id[:8]}_second",
        run_id=run_id,
        parent_execution_id=agent_exec.id,
        child_execution_id=second_agent.id,
        parent_agent_id="company-research",
        child_agent_id="technical-research",
        delegation_task_id=task.id,
        objective="Validate platform choices",
        reason="Cross-check architectural claims",
        status="completed",
    )
    await ledger.save_delegation(second_delegation)
    first_delegation_page = await ledger.list_delegations_page(run_id, None, 1)
    assert len(first_delegation_page.items) == 1
    assert first_delegation_page.next_cursor is not None
    second_delegation_page = await ledger.list_delegations_page(
        run_id, first_delegation_page.next_cursor, 1
    )
    assert len(second_delegation_page.items) == 1
    assert second_delegation_page.next_cursor is None
    assert first_delegation_page.items[0].id != second_delegation_page.items[0].id


    art = Artifact(
        id=f"art_{run_id[:8]}",
        run_id=run_id,
        task_id=task.id,
        type="finding",
        title="Test Finding",
    )
    await ledger.save_artifact(art)

    second_artifact = Artifact(
        id=f"art_{run_id[:8]}_second",
        run_id=run_id,
        task_id=task.id,
        type="finding",
        title="Second Test Finding",
    )
    await ledger.save_artifact(second_artifact)
    first_artifact_page = await ledger.list_artifacts_page(run_id, None, 1)
    assert len(first_artifact_page.items) == 1
    assert first_artifact_page.next_cursor is not None
    second_artifact_page = await ledger.list_artifacts_page(
        run_id, first_artifact_page.next_cursor, 1
    )
    assert len(second_artifact_page.items) == 1
    assert second_artifact_page.next_cursor is None
    assert first_artifact_page.items[0].id != second_artifact_page.items[0].id
    artifacts = await ledger.list_artifacts_for_run(run_id)
    assert len(artifacts) >= 1
