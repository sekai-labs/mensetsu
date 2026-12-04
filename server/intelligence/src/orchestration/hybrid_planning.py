"""Routing, normalization, and planning nodes for the hybrid workflow."""
import time
from typing import Any

from src.agents.workflow_router import route_workflow_request
from src.contracts.v1 import Artifact, PlanTaskItem, WorkflowTask
from src.orchestration.common.task_events import emit_task_completed, emit_task_started
from src.orchestration.dynamic_workflow import validate_plan_dag
from src.orchestration.hybrid_support import HybridWorkflowState, check_lease


def build_hybrid_planning_nodes(checkpointer, ledger, set_run_phase):
    """Create input-routing/normalization and task-planning nodes.

    Args:
        checkpointer: LangGraph checkpointer used by the embedded static graph.
        ledger: Persistence gateway for artifacts, tasks, and events.
        set_run_phase: Callback receiving ``(run_id, phase, percent)``.

    Returns:
        Mapping with ``route_and_normalize_node`` and ``planner_node``.
    """
    async def route_and_normalize_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Route the request and normalize resume and job-description inputs.

        Runs the static workflow in ``normalize_only`` mode and records the
        routing decision as an artifact.

        Args:
            state: Initial hybrid state with the raw user prompt and inputs.

        Returns:
            Updates with resolved company/role, normalized text, parsed resume,
            and an optional JD evidence identifier.
        """
        check_lease()
        await set_run_phase(state.run_id, "analyzing_input", 5)

        prompt = state.user_prompt or ""
        routing = await route_workflow_request(
            user_prompt=prompt,
            company_name=state.company_name,
            role_title=state.role_title,
            resume_text=state.resume_text,
            job_description=state.job_description,
            seniority=state.seniority,
            llm_config=state.llm_config,
        )

        resolved_company = routing.extracted_company or state.company_name
        resolved_role = routing.extracted_role or state.role_title

        routing_art = Artifact(
            id=f"art_routing_{state.run_id[:8]}",
            run_id=state.run_id,
            task_id="task_route",
            agent_execution_id="workflow_router",
            type="routing_decision",
            title="Workflow Routing Decision",
            content=routing.model_dump(),
        )
        await ledger.save_artifact(routing_art)
        initial_plan_items = [
            PlanTaskItem(
                id=f"task_company_{state.run_id[:8]}",
                name="Company Research",
                assigned_agent="company-research",
                dependencies=[],
                required=True,
            ),
            PlanTaskItem(
                id=f"task_tech_{state.run_id[:8]}",
                name="Technical Research",
                assigned_agent="technical-research",
                dependencies=[],
                required=True,
            ),
            PlanTaskItem(
                id=f"task_job_{state.run_id[:8]}",
                name="Job Analysis",
                assigned_agent="job-analysis",
                dependencies=[],
                required=True,
            ),
        ]
        await ledger.append_event_transactional(
            run_id=state.run_id,
            event_type="plan.created",
            payload={
                "revision": 1,
                "tasks": [t.model_dump() for t in initial_plan_items],
            },
        )

        from src.orchestration.static_workflow import StaticWorkflowState, build_static_workflow

        normalize_graph = build_static_workflow(
            checkpointer=checkpointer, ledger=ledger, db_client=ledger.db, mode="normalize_only"
        )
        normalized = await normalize_graph.ainvoke(
            StaticWorkflowState(
                run_id=state.run_id,
                workspace_id=state.workspace_id,
                user_id=state.user_id,
                company_name=resolved_company,
                role_title=resolved_role,
                company_urls=state.company_urls,
                resume_text=state.resume_text,
                resume_upload_id=state.resume_upload_id,
                resume_filename=state.resume_filename,
                job_description=state.job_description,
                jd_url=state.jd_url,
                seniority=state.seniority,
            ),
            config={"configurable": {"thread_id": f"{state.run_id}__normalize"}},
        )

        return {
            "company_name": resolved_company,
            "role_title": resolved_role,
            "resume_text": normalized.get("resume_text", state.resume_text),
            "job_description": normalized.get("job_description", state.job_description),
            "parsed_resume": normalized.get("parsed_resume", {}),
            "jd_evidence_id": f"art_jd_{state.run_id[:8]}"
            if state.jd_url and not state.job_description.strip()
            else None,
            "resume_upload_id": None,
        }

    async def planner_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Create the fixed company, technical, and job research plan tasks.

        Args:
            state: State providing company, role, and user prompt context.

        Returns:
            ``{"tasks": ...}`` containing only newly planned task dictionaries.
        """
        check_lease()
        await set_run_phase(state.run_id, "planning", 15)

        task_id = f"task_plan_{state.run_id[:8]}_v{state.plan_revision}"
        start_t = time.perf_counter()

        plan_task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="planning",
            name=f"Synthesize Dynamic Research Plan (Revision {state.plan_revision})",
            assigned_agent="planner",
            status="running",
        )
        await ledger.save_task(plan_task)
        await emit_task_started(ledger, state.run_id, plan_task.id, 1, "planner")

        _plan_task_id = f"task_plan_{state.run_id[:8]}_v{state.plan_revision}"
        planned_tasks = [
            {
                "id": f"task_company_{state.run_id[:8]}",
                "agent": "company-research",
                "assigned_agent": "company-research",
                "name": "Company Research",
                "objective": f"Investigate {state.company_name} engineering culture and stack, focusing on: {state.user_prompt or 'general architecture'}",
                "dependencies": [],
                "required": True,
            },
            {
                "id": f"task_tech_{state.run_id[:8]}",
                "agent": "technical-research",
                "assigned_agent": "technical-research",
                "name": "Technical Research",
                "objective": f"Deep dive into {state.company_name}'s production architecture, technologies, and concerns relevant to {state.role_title}",
                "dependencies": [],
                "required": True,
            },
            {
                "id": f"task_job_{state.run_id[:8]}",
                "agent": "job-analysis",
                "assigned_agent": "job-analysis",
                "name": "Job Analysis",
                "objective": f"Extract role requirements, constraints, and seniority expectations for {state.role_title}",
                "dependencies": [],
                "required": True,
            },
        ]

        new_tasks = [t for t in planned_tasks if t["id"] not in state.completed_task_ids]

        validate_plan_dag(new_tasks)

        dur = (time.perf_counter() - start_t) * 1000
        plan_task.status = "completed"
        await ledger.save_task(plan_task)
        await emit_task_completed(
            ledger,
            state.run_id,
            plan_task.id,
            dur,
            f"Planned {len(new_tasks)} research tasks",
        )

        return {"tasks": new_tasks}

    return {
        "route_and_normalize_node": route_and_normalize_node,
        "planner_node": planner_node,
    }
