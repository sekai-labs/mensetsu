"""Output, final-revision, and normalization nodes for the dynamic workflow."""
import logging
from typing import Any

from langgraph.graph import END

from src.contracts.v1 import WorkflowTask
from src.orchestration.dynamic_state import DynamicWorkflowState
from src.orchestration.final_revision import (
    STAGE_AGENTS,
    revision_suffix,
    revision_task_id,
)

logger = logging.getLogger("mensetsu.orchestration.dynamic_workflow")


def build_output_nodes(*, checkpointer, ledger, check_lease, set_run_phase):
    """Create output, final-revision, and normalization nodes for dynamic runs.

    Args:
        checkpointer: LangGraph checkpointer for embedded static graphs.
        ledger: Persistence gateway for runs and tasks.
        check_lease: Callable that raises when the worker lease is lost.
        set_run_phase: Callback receiving ``(run_id, phase)``.

    Returns:
        A tuple ``(outputs_node, prepare_final_revision_node,
        route_from_outputs, normalize_node)``.
    """
    async def outputs_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """Run the static output-only graph and capture any outer revision request.

        Args:
            state: Dynamic workflow state with completed research results.

        Returns:
            Revision routing fields and ``final_review_complete``.

        Raises:
            RuntimeError: When required job, company, or technical results
                are missing from the dynamic state.
        """
        check_lease()
        from src.orchestration.static_workflow import StaticWorkflowState, build_static_workflow

        if "job" not in state.research_results:
            raise RuntimeError(
                f"Dynamic run {state.run_id} reached outputs without job analysis results."
            )
        if "company" not in state.research_results and "tech" not in state.research_results:
            raise RuntimeError(
                f"Dynamic run {state.run_id} has neither company nor technical research results."
            )
        output_graph = build_static_workflow(
            checkpointer=checkpointer,
            ledger=ledger,
            db_client=ledger.db,
            mode="outputs_only",
        )
        output_thread_id = f"{state.run_id}__outputs{revision_suffix(state.final_revision)}"
        result = await output_graph.ainvoke(
            StaticWorkflowState(
                run_id=state.run_id,
                workspace_id=state.workspace_id,
                company_name=state.company_name,
                role_title=state.role_title,
                company_urls=state.company_urls,
                resume_text=state.resume_text,
                job_description=state.job_description,
                seniority=state.seniority,
                parsed_resume=state.parsed_resume,
                research_results=state.research_results,
                missing_research=state.missing_research,
                upstream_task_ids=list(state.completed_task_ids),
                workflow_mode="dynamic",
                final_revision=state.final_revision,
                revision_recovery_strategy=state.revision_recovery_strategy,
                revision_plan_revision=state.revision_plan_revision,
            ),
            config={"configurable": {"thread_id": output_thread_id}},
        )
        if isinstance(result, dict) and result.get("revision_returned_to_outer"):
            run = await ledger.get_workflow_run(state.run_id)
            return {
                "revision_target": result.get("revision_target"),
                "revision_recovery_strategy": result.get("revision_recovery_strategy"),
                "final_revision": 1,
                "revision_plan_revision": (
                    run.plan_revision if run is not None else state.revision_plan_revision
                ),
                "final_review_complete": False,
            }
        return {"revision_target": None, "final_review_complete": True}

    async def prepare_final_revision_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """Create revision-scoped tasks or clear results for a requested target.

        Args:
            state: Dynamic workflow state with ``revision_target``.

        Returns:
            Revised task list and cleared research slots for the target.

        Raises:
            RuntimeError: When the target has no rerunnable agents or no
                matching planned tasks.
        """
        check_lease()
        target = state.revision_target
        revision = state.final_revision
        if target == "plan":
            return {
                "revision_target": target,
                "research_results": {"company": None, "tech": None, "job": None},
                "missing_research": {"company": None, "tech": None, "job": None},
            }
        agents = STAGE_AGENTS.get(target or "")
        if not agents:
            raise RuntimeError(
                f"Dynamic run {state.run_id} cannot rerun final revision target '{target}'."
            )
        existing_ids = {task["id"] for task in state.tasks}
        target_ids = {
            task["id"]
            for task in state.tasks
            if (task.get("assigned_agent") or task.get("agent")) in agents
        }
        planned = [
            {
                **task,
                "id": revision_task_id(task["id"], revision),
                "dependencies": [
                    revision_task_id(dependency, revision)
                    for dependency in task.get("dependencies", [])
                    if dependency in target_ids
                ],
                "required": True,
            }
            for task in state.tasks
            if task["id"] in target_ids
            and revision_task_id(task["id"], revision) not in existing_ids
        ]
        if not planned:
            raise RuntimeError(
                f"Dynamic run {state.run_id} has no planned tasks for revision target '{target}'."
            )
        for item in planned:
            await ledger.save_task(
                WorkflowTask(
                    id=item["id"],
                    run_id=state.run_id,
                    task_type="dynamic",
                    name=item["name"],
                    assigned_agent=item.get("assigned_agent") or item["agent"],
                    dependencies=item["dependencies"],
                    required=True,
                    added_in_revision=state.revision_plan_revision,
                    attempt=0,
                    status="pending",
                )
            )
        cleared = (
            {"company": None, "tech": None}
            if target == "research"
            else {"job": None}
        )
        return {
            "revision_target": target,
            "tasks": [*state.tasks, *planned],
            "research_results": cleared,
            "missing_research": cleared,
        }

    def route_from_outputs(state: DynamicWorkflowState) -> str:
        """Route from outputs to planning, revision prep, or graph end.

        Args:
            state: Dynamic workflow state with revision target.

        Returns:
            ``"plan"``, ``"prepare_final_revision"``, or ``END``.

        Raises:
            RuntimeError: When the revision target cannot be routed.
        """
        target = state.revision_target
        if not target:
            return END
        if target == "plan":
            return "plan"
        if target in ("research", "job"):
            return "prepare_final_revision"
        raise RuntimeError(
            f"Dynamic run {state.run_id} cannot route final revision target '{target}'."
        )

    async def normalize_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """Normalize resume and JD inputs via the static normalize-only graph.

        Args:
            state: Dynamic workflow state with raw input fields.

        Returns:
            Normalized text, parsed resume, and optional JD evidence ID.
        """
        check_lease()
        from src.orchestration.static_workflow import StaticWorkflowState, build_static_workflow

        normalize_graph = build_static_workflow(
            checkpointer=checkpointer, ledger=ledger, db_client=ledger.db, mode="normalize_only"
        )
        normalized = await normalize_graph.ainvoke(
            StaticWorkflowState(
                run_id=state.run_id,
                workspace_id=state.workspace_id,
                user_id=state.user_id,
                company_name=state.company_name,
                role_title=state.role_title,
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
        jd_evidence_id = (
            f"art_jd_{state.run_id[:8]}"
            if state.jd_url and not state.job_description.strip()
            else None
        )
        return {
            "resume_text": normalized["resume_text"],
            "job_description": normalized["job_description"],
            "parsed_resume": normalized["parsed_resume"],
            "jd_evidence_id": jd_evidence_id,
            "resume_upload_id": None,
        }


    return outputs_node, prepare_final_revision_node, route_from_outputs, normalize_node
