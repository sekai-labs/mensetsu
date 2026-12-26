"""Match-analysis synthesis node for the static workflow."""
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


def build_synthesis_nodes(support: StaticNodeSupport):
    """Create the static workflow's match-analysis synthesis node.

    Args:
        support: Shared node support carrying the ledger, lease checker, and
            phase setter.

    Returns:
        The ``synthesize_node`` coroutine.
    """
    ledger = support.ledger
    check_lease = support.check_lease
    set_phase = support.set_phase

    async def synthesize_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Run evidence evaluation over the available research results.

        Returns a previously completed revision-scoped synthesis when its
        task is done (falling back to any stored validation artifact).
        Otherwise requires job analysis and at least one of company/technical
        research, assembles revision-aware input, executes the
        ``evidence-evaluator`` with bounded recovery, and persists the result.

        Args:
            state: Static workflow state with research results and resume.

        Returns:
            ``{"match_analysis": ...}`` on reuse or success.

        Raises:
            ValueError: If required upstream research is missing.
            Exception: The last execution error if all attempts fail.
        """

        check_lease()
        task_id = stage_task_id("task_synth", state.run_id, state)
        tasks = await ledger.list_tasks_for_run(state.run_id)
        matching_task = next((t for t in tasks if t.id == task_id), None)
        if matching_task and matching_task.status == "completed":
            match_existing = state.match_analysis
            if not match_existing:
                arts = await ledger.list_artifacts_for_run(state.run_id)
                task_art = next(
                    (a for a in arts if a.task_id == task_id or a.type == "validation_result"), None
                )
                if task_art:
                    match_existing = task_art.content
            return {"match_analysis": match_existing or {}}

        await set_phase(state, "mapping_resume_evidence", 45)
        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="synthesis",
            name="Synthesize Match Analysis & Evidence Evaluation",
            assigned_agent="evidence-evaluator",
            dependencies=list(state.upstream_task_ids)
            or [
                stage_task_id("task_company", state.run_id, state),
                stage_task_id("task_job", state.run_id, state),
                stage_task_id("task_tech", state.run_id, state),
            ],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        missing = [key for key in ("company", "job", "tech") if key not in state.research_results]
        if "job" in missing:
            raise ValueError("Synthesis cannot run: job analysis did not produce results.")
        if "company" in missing and "tech" in missing:
            raise ValueError(
                "Synthesis cannot run: neither company research nor technical research produced results."
            )
        synthesis_input = with_revision_guidance({
            "candidate_cv": state.parsed_resume,
            "job_requirements": state.research_results["job"],
            "company_intelligence": state.research_results.get("company"),
            "technical_stack": state.research_results.get("tech"),
            "missing_research": [
                {"area": key, "reason": state.missing_research.get(key, "not run")}
                for key in missing
            ],
        }, state)

        async def execute_synthesis(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Execute the evidence-evaluator agent loop for one attempt.

            Args:
                attempt: Zero-based attempt index.
                recovery_context: Recovery guidance for retries; ``None`` on
                    the first attempt.

            Returns:
                The execution record and structured evaluation output.
            """
            return await agent_runtime.execute_agent_loop(
                agent_id="evidence-evaluator",
                objective="Evaluate candidate CV and JD match, verify claims, and identify skill gaps",
                task_id=task.id,
                run_id=state.run_id,
                input_data=synthesis_input,
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="evidence-evaluator",
            execute=execute_synthesis,
            max_attempts=2,
            log_label=f"Synthesize match analysis task {task.id}",
        )
        if outcome.succeeded and outcome.execution is not None and outcome.output is not None:
            exec_rec, eval_data = outcome.execution, outcome.output
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, state.run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {
                "match_analysis": eval_data
                if isinstance(eval_data, dict)
                else (eval_data.model_dump() if hasattr(eval_data, "model_dump") else {})
            }
        assert outcome.error is not None
        raise outcome.error

    return synthesize_node
