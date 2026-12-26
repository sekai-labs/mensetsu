"""LangGraph assembly and public surface for the dynamic workflow."""
import logging
from typing import Any, cast

from langgraph.graph import END, START, StateGraph

from src.orchestration.common.lease import check_lease as _check_lease
from src.orchestration.common.merges import merge_completed, merge_results
from src.orchestration.dynamic_execution import build_execution_nodes
from src.orchestration.dynamic_outputs import build_output_nodes as build_dynamic_output_nodes
from src.orchestration.dynamic_planning import build_planning_nodes
from src.orchestration.dynamic_state import (
    MAX_PLAN_DEPTH,
    MAX_PLAN_TASKS,
    MAX_PLAN_TOOL_CALLS,
    MAX_RESEARCH_TASKS_PER_REVISION,
    PLANNABLE_AGENTS,
    TASK_ATTEMPTS,
    DynamicWorkflowState,
    validate_plan_dag,
)
from src.orchestration.ledger import SurrealLedgerRepository

logger = logging.getLogger("mensetsu.orchestration.dynamic_workflow")

__all__ = [
    "DynamicWorkflowState",
    "MAX_PLAN_DEPTH",
    "MAX_PLAN_TASKS",
    "MAX_PLAN_TOOL_CALLS",
    "MAX_RESEARCH_TASKS_PER_REVISION",
    "PLANNABLE_AGENTS",
    "TASK_ATTEMPTS",
    "build_dynamic_workflow",
    "merge_completed",
    "merge_results",
    "validate_plan_dag",
]


def build_dynamic_workflow(checkpointer: Any, ledger: SurrealLedgerRepository | None = None):
    """Assemble and compile the dynamic research-planning workflow graph.

    Args:
        checkpointer: Required LangGraph checkpointer for durable execution.
        ledger: Optional ledger repository; a default one is constructed.

    Returns:
        The compiled LangGraph application.

    Raises:
        ValueError: When ``checkpointer`` is ``None``.
    """
    if checkpointer is None:
        raise ValueError("Checkpointer is required to compile dynamic workflow.")

    ledger = ledger or SurrealLedgerRepository()

    def check_lease() -> None:
        """Raise when the worker's execution lease has been lost."""
        _check_lease()

    async def set_run_phase(run_id: str, phase: str, extra: dict[str, Any] | None = None) -> None:
        """Update a run's phase and extra fields, then refresh progress.

        Args:
            run_id: Workflow run to update.
            phase: Phase name to persist.
            extra: Optional additional run fields merged into the update.
        """
        await ledger.update_workflow_run(run_id, {"current_phase": phase, **(extra or {})})
        await ledger.refresh_run_progress(run_id)

    def agent_input(state: dict[str, Any], task_info: dict[str, Any]) -> dict[str, Any]:
        """Build the agent input payload for a planned dynamic task.

        Args:
            state: Dynamic workflow state as a mapping.
            task_info: Planned task with agent, name, and dependencies.

        Returns:
            Agent-specific input payload, including any revision recovery
            strategy when present.
        """
        agent_id = task_info["assigned_agent"]
        base = {"task_name": task_info["name"]}
        if agent_id == "company-research":
            input_payload = {**base, "company": state["company_name"], "urls": state["company_urls"]}
        elif agent_id == "job-analysis":
            input_payload = {
                **base,
                "role": state["role_title"],
                "job_description": state["job_description"],
            }
            if state.get("jd_evidence_id"):
                input_payload["job_description_source"] = {
                    "url": state["jd_url"],
                    "evidence_id": state["jd_evidence_id"],
                }
        else:
            input_payload = {
                **base,
                "company": state["company_name"],
                "role": state["role_title"],
            }
        if state.get("revision_recovery_strategy"):
            input_payload["review_recovery_strategy"] = state["revision_recovery_strategy"]
        return input_payload


    planner_node, revise_node = build_planning_nodes(
        ledger=ledger, check_lease=check_lease, set_run_phase=set_run_phase
    )
    join_node, route_from_join, execute_task_node = build_execution_nodes(
        ledger=ledger, check_lease=check_lease, agent_input=agent_input
    )
    (
        outputs_node,
        prepare_final_revision_node,
        route_from_outputs,
        normalize_node,
    ) = build_dynamic_output_nodes(
        checkpointer=checkpointer,
        ledger=ledger,
        check_lease=check_lease,
        set_run_phase=set_run_phase,
    )

    builder = StateGraph(DynamicWorkflowState)
    builder.add_node("normalize", cast(Any, normalize_node))
    builder.add_node("plan", planner_node)
    builder.add_node("join", cast(Any, join_node))
    builder.add_node("execute_dynamic_task", cast(Any, execute_task_node))
    builder.add_node("revise", revise_node)
    builder.add_node("prepare_final_revision", prepare_final_revision_node)
    builder.add_node("outputs", outputs_node)

    builder.add_edge(START, "normalize")
    builder.add_edge("normalize", "plan")
    builder.add_edge("plan", "join")
    builder.add_edge("execute_dynamic_task", "join")
    builder.add_edge("revise", "join")
    builder.add_edge("prepare_final_revision", "join")
    builder.add_conditional_edges(
        "join", route_from_join, ["execute_dynamic_task", "revise", "outputs"]
    )
    builder.add_conditional_edges(
        "outputs", route_from_outputs, ["plan", "prepare_final_revision", END]
    )

    return builder.compile(checkpointer=checkpointer)
