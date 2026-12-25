"""Company, job, and technical research nodes for the static workflow."""
import logging
import time
from typing import Any

from src.agents.runtime import agent_runtime
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.static_support import (
    StaticNodeSupport,
    StaticWorkflowState,
    stage_task_id,
    with_revision_guidance,
)

logger = logging.getLogger("mensetsu.orchestration.static_workflow")


def build_research_nodes(support: StaticNodeSupport):
    """Create company, job, and technical research nodes.

    Args:
        support: Shared ledger, lease, and deliverable collaborators.

    Returns:
        A tuple of ``(company_research_node, job_analysis_node,
        technical_research_node)``.
    """
    ledger = support.ledger
    check_lease = support.check_lease
    completed_task_deliverable = support.completed_task_deliverable

    async def company_research_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Research the target company, reusing a completed task when possible.

        Failure is non-blocking: the company is recorded in ``missing_research``
        and the task is marked optional.

        Args:
            state: Static workflow state with company name and URLs.

        Returns:
            ``research_results["company"]`` or ``missing_research["company"]``.
        """
        check_lease()
        task_id = stage_task_id("task_company", state.run_id, state)
        tasks = await ledger.list_tasks_for_run(state.run_id)
        matching_task = next((t for t in tasks if t.id == task_id), None)
        if matching_task and matching_task.status == "completed":
            comp_existing = state.research_results.get("company")
            if not comp_existing:
                comp_existing = await completed_task_deliverable(
                    state.run_id, task_id, "research_report"
                )
            return {"research_results": {"company": comp_existing or {}}}

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="research",
            name="Research Target Company",
            assigned_agent="company-research",
            dependencies=[f"task_normalize_{state.run_id[:8]}"],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )

        async def execute_company(attempt: int, recovery_context: AgentRecoveryContext | None):
            """Run one company-research agent attempt with evidence context.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution record and structured company dossier.
            """
            prior_artifacts = await ledger.list_artifacts_for_run(state.run_id)
            prior_ev_ids = [a.id for a in prior_artifacts if a.type == "evidence"]
            input_payload = with_revision_guidance(
                {"company": state.company_name, "urls": state.company_urls}, state
            )
            if recovery_context is not None:
                input_payload["prior_evidence_ids"] = prior_ev_ids
                input_payload["retry_attempt"] = attempt
            return await agent_runtime.execute_agent_loop(
                agent_id="company-research",
                objective=f"Analyze company {state.company_name} culture and tech stack",
                task_id=task.id,
                run_id=state.run_id,
                input_data=input_payload,
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="company-research",
            execute=execute_company,
            max_attempts=2,
            log_label=f"Company research task {task.id}",
        )
        if outcome.succeeded and outcome.execution is not None:
            exec_rec, struct_data = outcome.execution, outcome.output
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, state.run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {
                "research_results": {
                    "company": struct_data
                    if isinstance(struct_data, dict)
                    else (
                        struct_data.model_dump()  # type: ignore[union-attr]
                        if hasattr(struct_data, "model_dump")
                        else exec_rec.public_summary
                    )
                }
            }
        task.required = False
        await ledger.save_task(task)
        return {"missing_research": {"company": task.error}}

    async def job_analysis_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Analyze the job description, reusing a completed task when possible.

        Args:
            state: Static workflow state with role and JD content.

        Returns:
            ``research_results["job"]`` on success.

        Raises:
            BaseException: The task error when all attempts fail; job analysis
                is required for the workflow.
        """
        check_lease()
        task_id = stage_task_id("task_job", state.run_id, state)
        tasks = await ledger.list_tasks_for_run(state.run_id)
        matching_task = next((t for t in tasks if t.id == task_id), None)
        if matching_task and matching_task.status == "completed":
            job_existing = state.research_results.get("job")
            if not job_existing:
                job_existing = await completed_task_deliverable(state.run_id, task_id, "finding")
            return {"research_results": {"job": job_existing or {}}}

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="research",
            name="Analyze Job Description & Skills",
            assigned_agent="job-analysis",
            dependencies=[f"task_normalize_{state.run_id[:8]}"],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        async def execute_job(attempt: int, recovery_context: AgentRecoveryContext | None):
            """Run one job-analysis agent attempt with evidence context.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution record and structured job findings.
            """
            prior_artifacts = await ledger.list_artifacts_for_run(state.run_id)
            prior_ev_ids = [a.id for a in prior_artifacts if a.type == "evidence"]
            input_payload = with_revision_guidance(
                {"role": state.role_title, "job_description": state.job_description}, state
            )
            jd_evidence_id = f"art_jd_{state.run_id[:8]}"
            if any(a.id == jd_evidence_id for a in prior_artifacts):
                input_payload["job_description_source"] = {
                    "url": state.jd_url,
                    "evidence_id": jd_evidence_id,
                }
            if recovery_context is not None:
                input_payload["prior_evidence_ids"] = prior_ev_ids
                input_payload["retry_attempt"] = attempt
            return await agent_runtime.execute_agent_loop(
                agent_id="job-analysis",
                objective=f"Extract key requirements for role {state.role_title}",
                task_id=task.id,
                run_id=state.run_id,
                input_data=input_payload,
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="job-analysis",
            execute=execute_job,
            max_attempts=2,
            log_label=f"Job analysis task {task.id}",
        )
        if outcome.succeeded and outcome.execution is not None:
            exec_rec, struct_job = outcome.execution, outcome.output
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, state.run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {
                "research_results": {
                    "job": struct_job
                    if isinstance(struct_job, dict)
                    else (
                        struct_job.model_dump()  # type: ignore[union-attr]
                        if hasattr(struct_job, "model_dump")
                        else exec_rec.public_summary
                    )
                }
            }
        assert outcome.error is not None
        raise outcome.error

    async def technical_research_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Research the company's technical stack, reusing a completed task.

        Failure is non-blocking: the area is recorded in ``missing_research``
        and the task is marked optional.

        Args:
            state: Static workflow state with the company name.

        Returns:
            ``research_results["tech"]`` or ``missing_research["tech"]``.
        """
        check_lease()
        task_id = stage_task_id("task_tech", state.run_id, state)
        tasks = await ledger.list_tasks_for_run(state.run_id)
        matching_task = next((t for t in tasks if t.id == task_id), None)
        if matching_task and matching_task.status == "completed":
            tech_existing = state.research_results.get("tech")
            if not tech_existing:
                tech_existing = await completed_task_deliverable(
                    state.run_id, task_id, "research_report"
                )
            return {"research_results": {"tech": tech_existing or {}}}

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="research",
            name="Research Technical Stack & Architecture",
            assigned_agent="technical-research",
            dependencies=[f"task_normalize_{state.run_id[:8]}"],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        async def execute_tech(attempt: int, recovery_context: AgentRecoveryContext | None):
            """Run one technical-research agent attempt with evidence context.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution record and structured technical findings.
            """
            prior_artifacts = await ledger.list_artifacts_for_run(state.run_id)
            prior_ev_ids = [a.id for a in prior_artifacts if a.type == "evidence"]
            input_payload = with_revision_guidance({"company": state.company_name}, state)
            if recovery_context is not None:
                input_payload["prior_evidence_ids"] = prior_ev_ids
                input_payload["retry_attempt"] = attempt
            return await agent_runtime.execute_agent_loop(
                agent_id="technical-research",
                objective="Extract architectural patterns and distributed systems signals",
                task_id=task.id,
                run_id=state.run_id,
                input_data=input_payload,
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="technical-research",
            execute=execute_tech,
            max_attempts=2,
            log_label=f"Technical research task {task.id}",
        )
        if outcome.succeeded and outcome.execution is not None:
            exec_rec, struct_tech = outcome.execution, outcome.output
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, state.run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {
                "research_results": {
                    "tech": struct_tech
                    if isinstance(struct_tech, dict)
                    else (
                        struct_tech.model_dump()  # type: ignore[union-attr]
                        if hasattr(struct_tech, "model_dump")
                        else exec_rec.public_summary
                    )
                }
            }
        task.required = False
        await ledger.save_task(task)
        return {"missing_research": {"tech": task.error}}

    return company_research_node, job_analysis_node, technical_research_node
