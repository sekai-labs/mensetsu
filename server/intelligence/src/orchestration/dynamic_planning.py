"""Planner and plan-revision nodes for the dynamic workflow."""
import logging
import time
from typing import Any

from src.agents.registry import registry
from src.agents.runtime import agent_runtime
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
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
from src.orchestration.final_revision import revision_suffix, revision_task_id

logger = logging.getLogger("mensetsu.orchestration.dynamic_workflow")


def build_planning_nodes(*, ledger, check_lease, set_run_phase):
    """Create the dynamic planner and incremental plan-revision nodes.

    Args:
        ledger: Persistence gateway for tasks, events, and run updates.
        check_lease: Callable that raises when the worker lease is lost.
        set_run_phase: Callback receiving ``(run_id, phase)``.

    Returns:
        A tuple ``(planner_node, revise_node)``.
    """
    async def planner_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """Plan the research DAG with the planner agent or restore a prior plan.

        Args:
            state: Dynamic workflow state with goal and revision context.

        Returns:
            ``{"tasks": ...}`` for the validated plan.

        Raises:
            RuntimeError: When the planner exhausts bounded attempts.
        """
        check_lease()
        revision = state.final_revision
        plan_task_id = f"task_plan_{state.run_id[:8]}{revision_suffix(revision)}"
        existing_plan = await ledger.get_task(state.run_id, plan_task_id)
        if existing_plan is not None and existing_plan.status == "completed":
            restored = existing_plan.output_data.get("planned_tasks")
            if isinstance(restored, list) and restored:
                return {"tasks": restored}
        await set_run_phase(state.run_id, "planning")
        start_t = time.perf_counter()
        plan_task = WorkflowTask(
            id=plan_task_id,
            run_id=state.run_id,
            task_type="planning",
            name="Plan research DAG",
            assigned_agent="planner",
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        planner_input = {
            "company_name": state.company_name,
            "role_title": state.role_title,
            "company_urls": state.company_urls,
            "job_description": state.job_description[:4000],
            "seniority": state.seniority,
            "plannable_agents": {
                agent_id: registry.get(agent_id).description for agent_id in PLANNABLE_AGENTS
            },
            "limits": {
                "max_tasks": MAX_PLAN_TASKS,
                "max_research_tasks": MAX_RESEARCH_TASKS_PER_REVISION,
                "max_depth": MAX_PLAN_DEPTH,
                "max_total_tool_calls": MAX_PLAN_TOOL_CALLS,
                "tool_calls_per_agent": {
                    agent_id: registry.get(agent_id).tool_calls_budget
                    for agent_id in PLANNABLE_AGENTS
                },
            },
            "plan_revision": (
                state.revision_plan_revision if revision > 0 else state.plan_revision
            ),
        }
        if revision > 0 and state.revision_recovery_strategy:
            planner_input["final_revision_recovery_strategy"] = (
                state.revision_recovery_strategy
            )

        async def execute_plan(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Run one planner attempt and validate the resulting DAG.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution record and validated planned task dictionaries.

            Raises:
                ValueError: When the plan fails DAG validation.
            """
            if recovery_context is not None:
                planner_input["previous_plan_rejected"] = recovery_context.previous_error
            exec_rec, plan_data = await agent_runtime.execute_agent_loop(
                agent_id="planner",
                objective=f"Plan the research DAG for {state.role_title} at {state.company_name}",
                task_id=plan_task.id,
                run_id=state.run_id,
                input_data=planner_input,
                recovery_context=recovery_context,
                skip_advisor=True,
            )
            raw_tasks = plan_data["tasks"] if isinstance(plan_data, dict) else plan_data.tasks
            planned = [t if isinstance(t, dict) else t.model_dump() for t in raw_tasks]
            validate_plan_dag(planned)
            if revision > 0:
                planned = [
                    {
                        **task,
                        "id": revision_task_id(task["id"], revision),
                        "dependencies": [
                            revision_task_id(dependency, revision)
                            for dependency in task.get("dependencies", [])
                        ],
                    }
                    for task in planned
                ]
                validate_plan_dag(planned)
            return exec_rec, planned

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=plan_task,
            agent_id="planner",
            execute=execute_plan,
            max_attempts=TASK_ATTEMPTS,
            log_label=f"Plan task {plan_task.id}",
        )
        if not outcome.succeeded:
            assert outcome.error is not None
            blocked = outcome.failure or {}
            raise RuntimeError(
                f"Planner {blocked.get('category', 'failed')} after permission-bounded "
                f"reflection: {blocked.get('reason', outcome.error)}"
            ) from outcome.error
        exec_rec, planned = outcome.execution, outcome.output
        assert exec_rec is not None
        assert planned is not None
        await complete_task(
            ledger,
            state.run_id,
            plan_task,
            exec_rec,
            (time.perf_counter() - start_t) * 1000,
            exec_rec.public_summary,
            output_data={"task_ids": [t["id"] for t in planned], "planned_tasks": planned},
        )
        for t in planned:
            await ledger.save_task(
                WorkflowTask(
                    id=t["id"],
                    run_id=state.run_id,
                    task_type="dynamic",
                    name=t["name"],
                    assigned_agent=t["assigned_agent"],
                    dependencies=t.get("dependencies", []),
                    required=t["required"],
                    added_in_revision=(
                        state.revision_plan_revision if revision > 0 else state.plan_revision
                    ),
                    attempt=0,
                    status="pending",
                )
            )
        await ledger.refresh_run_progress(state.run_id)
        await ledger.append_event_transactional(
            run_id=state.run_id,
            event_type="plan.created",
            payload={
                "revision": (
                    state.revision_plan_revision if revision > 0 else state.plan_revision
                ),
                "tasks": planned,
            },
        )
        await set_run_phase(state.run_id, "executing_plan")
        return {"tasks": planned}

    async def revise_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """Drop redundant pending tasks and add missing agent coverage.

        Args:
            state: Dynamic workflow state with completed, failed, and pending tasks.

        Returns:
            Revised tasks with the new plan revision, or just
            ``revision_evaluated`` when the candidate plan is invalid.
        """
        check_lease()
        completed = set(state.completed_task_ids)
        failed = set(state.failed_task_ids)
        completed_agents = {t["assigned_agent"] for t in state.tasks if t["id"] in completed}
        pending = [t for t in state.tasks if t["id"] not in completed and t["id"] not in failed]
        depended_on = {d for t in pending for d in t.get("dependencies", [])}
        removed = [
            t
            for t in pending
            if t["assigned_agent"] in completed_agents
            and t["id"] not in depended_on
            and not t["required"]
        ]
        removed_ids = {t["id"] for t in removed}
        kept = [t for t in state.tasks if t["id"] not in removed_ids]
        covered = {t["assigned_agent"] for t in kept}
        next_revision = state.plan_revision + 1
        added = [
            {
                "id": f"rev{next_revision}_{agent_id.replace('-', '_')}_{state.run_id[:8]}",
                "name": f"{registry.get(agent_id).name}: {state.company_name}",
                "assigned_agent": agent_id,
                "dependencies": [],
                "required": agent_id == "job-analysis",
            }
            for agent_id in PLANNABLE_AGENTS
            if agent_id not in covered
        ]
        revised = kept + added
        try:
            validate_plan_dag(revised)
        except ValueError as ve:
            logger.warning(
                f"Plan revision for {state.run_id} rejected; keeping revision {state.plan_revision} unchanged: {ve}"
            )
            await ledger.append_execution_log(
                run_id=state.run_id,
                message=f"Plan revision skipped: candidate plan invalid ({ve}); original plan kept.",
                severity="warn",
                component="plan",
            )
            await set_run_phase(state.run_id, "plan_final")
            return {"revision_evaluated": True}

        if added or removed:
            reasons = []
            if added:
                reasons.append(f"added missing coverage for {[t['assigned_agent'] for t in added]}")
            if removed:
                reasons.append(
                    f"dropped duplicate tasks for agents already completed {sorted(removed_ids)}"
                )
            for t in removed:
                task = await ledger.get_task(state.run_id, t["id"])
                if task:
                    task.status = "skipped"
                    await ledger.save_task(task)
            for t in added:
                await ledger.save_task(
                    WorkflowTask(
                        id=t["id"],
                        run_id=state.run_id,
                        task_type="dynamic",
                        name=t["name"],
                        assigned_agent=t["assigned_agent"],
                        dependencies=t["dependencies"],
                        required=t["required"],
                        added_in_revision=next_revision,
                        attempt=0,
                        status="pending",
                    )
                )
            await ledger.update_workflow_run(state.run_id, {"plan_revision": next_revision})
            await ledger.append_event_transactional(
                run_id=state.run_id,
                event_type="plan.revised",
                payload={
                    "revision": next_revision,
                    "added_tasks": [t["id"] for t in added],
                    "removed_tasks": sorted(removed_ids),
                    "reason": "; ".join(reasons),
                },
            )
            for t in removed:
                await ledger.append_event_transactional(
                    run_id=state.run_id,
                    event_type="task.removed",
                    task_id=t["id"],
                    payload={
                        "task_id": t["id"],
                        "reason": f"{t['assigned_agent']} already completed in this run",
                    },
                )
            for t in added:
                await ledger.append_event_transactional(
                    run_id=state.run_id,
                    event_type="task.added",
                    task_id=t["id"],
                    payload={
                        "task_id": t["id"],
                        "name": t["name"],
                        "assigned_agent": t["assigned_agent"],
                        "dependencies": t["dependencies"],
                        "added_in_revision": next_revision,
                    },
                )
            await set_run_phase(state.run_id, "plan_final", {"plan_revision": next_revision})
            return {"tasks": revised, "plan_revision": next_revision, "revision_evaluated": True}
        await set_run_phase(state.run_id, "plan_final")
        return {"revision_evaluated": True}


    return planner_node, revise_node
