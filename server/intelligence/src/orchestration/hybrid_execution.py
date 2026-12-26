"""Dynamic task execution and synthesis nodes for the hybrid workflow."""
import time
from typing import Any

from langgraph.types import Send

from src.agents.runtime import agent_runtime
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.dynamic_workflow import PLANNABLE_AGENTS
from src.orchestration.hybrid_support import (
    HybridWorkflowState,
    check_lease,
    hybrid_stage_task_id,
)


def build_hybrid_execution_nodes(ledger, set_run_phase):
    """Create the dynamic-task routing, execution, and synthesis nodes.

    Args:
        ledger: Persistence gateway used for tasks, events, and completion.
        set_run_phase: Callback receiving ``(run_id, phase, percent)``.

    Returns:
        Mapping of node names to callables for LangGraph assembly.
    """
    def dynamic_router(state: HybridWorkflowState):
        """Fan out all dependency-satisfied tasks, or synthesize when none remain.

        Args:
            state: Current hybrid workflow state.

        Returns:
            LangGraph ``Send`` instructions for ready tasks, or ``"synthesize"``.
        """
        ready = [
            t
            for t in state.tasks
            if t["id"] not in state.completed_task_ids
            and t["id"] not in state.failed_task_ids
            and all(dep in state.completed_task_ids for dep in t.get("dependencies", []))
        ]
        if ready:
            return [
                Send(
                    "execute_dynamic_task",
                    {
                        "task_info": t,
                        "run_id": state.run_id,
                        "workspace_id": state.workspace_id,
                        "company_name": state.company_name,
                        "role_title": state.role_title,
                        "company_urls": state.company_urls,
                        "parsed_resume": state.parsed_resume,
                        "job_description": state.job_description,
                        "user_prompt": state.user_prompt,
                        "revision_recovery_strategy": state.revision_recovery_strategy,
                        "added_in_revision": state.revision_plan_revision,
                    },
                )
                for t in ready
            ]
        return "synthesize"

    async def execute_dynamic_task_node(inputs: dict[str, Any]) -> dict[str, Any]:
        """Execute one planned dynamic research task and record its outcome.

        Args:
            inputs: Router payload with task info, run identity, research
                inputs, and any revision recovery strategy.

        Returns:
            Updates adding the completed task and its research result, or the
            failed task and a missing-research reason.
        """
        check_lease()
        t_info = inputs["task_info"]
        run_id = inputs["run_id"]
        task_id = t_info["id"]
        agent_id = t_info.get("assigned_agent") or t_info.get("agent")
        objective = t_info["objective"]

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=run_id,
            task_type="research",
            name=f"{agent_id}: {objective[:60]}",
            assigned_agent=agent_id,
            dependencies=t_info.get("dependencies", []),
            added_in_revision=int(inputs.get("added_in_revision", 1) or 1),
            status="running",
        )
        task_input = {
            "company_name": inputs["company_name"],
            "role_title": inputs["role_title"],
            "company_urls": inputs.get("company_urls", []),
            "candidate_cv": inputs["parsed_resume"],
            "job_description": inputs["job_description"],
            "user_prompt": inputs.get("user_prompt", ""),
            "objective": objective,
        }
        if inputs.get("revision_recovery_strategy"):
            task_input["review_recovery_strategy"] = inputs["revision_recovery_strategy"]

        async def execute_task(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Invoke the assigned agent for one task attempt.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The agent execution record and structured task output.
            """
            if agent_id in {"job-analysis", "company-research", "technical-research"}:
                from src.agents.research_pipeline import run_two_step_research_task

                return await run_two_step_research_task(
                    agent_runtime,
                    ledger,
                    agent_id=agent_id,
                    objective=objective,
                    task_id=task.id,
                    run_id=run_id,
                    task_input=task_input,
                    recovery_context=recovery_context,
                    workspace_id=inputs["workspace_id"],
                )
            return await agent_runtime.execute_agent_loop(
                agent_id=agent_id,
                objective=objective,
                task_id=task.id,
                run_id=run_id,
                input_data=task_input,
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=run_id,
            task=task,
            agent_id=agent_id,
            execute=execute_task,
            max_attempts=2,
            emit_retry_mode=True,
            log_label=f"Dynamic task {task.id} ({agent_id})",
        )
        cat = PLANNABLE_AGENTS.get(agent_id, agent_id)
        if outcome.succeeded and outcome.execution is not None and outcome.output is not None:
            exec_rec, res_data = outcome.execution, outcome.output
            res_dict = (
                res_data
                if isinstance(res_data, dict)
                else (res_data.model_dump() if hasattr(res_data, "model_dump") else {})
            )
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {
                "completed_task_ids": [task.id],
                "research_results": {cat: res_dict},
            }
        return {
            "failed_task_ids": [task.id],
            "missing_research": {cat: task.error},
        }

    async def synthesize_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Evaluate research plus CV to produce the match analysis and gaps.

        Args:
            state: Workflow state whose research results feed the evaluation.

        Returns:
            Updates with ``match_analysis`` and completion/failure metadata.
        """
        check_lease()
        await set_run_phase(state.run_id, "synthesizing_match", 60)

        task_id = hybrid_stage_task_id(
            f"task_synthesize_{state.run_id[:8]}", state.final_revision
        )
        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="synthesis",
            name="Synthesize Match Analysis & Evidence Evaluation",
            assigned_agent="evidence-evaluator",
            dependencies=[t["id"] for t in state.tasks],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        from src.agents.research_pipeline import ensure_cv_evidence_artifact

        cv_citation = await ensure_cv_evidence_artifact(
            ledger,
            run_id=state.run_id,
            task_id=task.id,
            parsed_resume=state.parsed_resume,
            workspace_id=state.workspace_id,
        )
        def _compact_section(data: Any) -> Any:
            if not isinstance(data, dict):
                return data
            trimmed = {k: v for k, v in data.items() if k != "chapters"}
            if isinstance(trimmed.get("overview"), str):
                trimmed["overview"] = trimmed["overview"][:1200]
            if isinstance(trimmed.get("summary"), str):
                trimmed["summary"] = trimmed["summary"][:900]
            return trimmed

        synthesis_input = {
            "candidate_cv": state.parsed_resume,
            "cv_evidence_citation": cv_citation,
            "job_requirements": _compact_section(
                state.research_results.get("job", {"requirements": []})
            ),
            "company_intelligence": _compact_section(
                state.research_results.get("company", {})
            ),
            "technical_stack": _compact_section(
                state.research_results.get("tech", {})
            ),
            "missing_research": [
                {"area": k, "reason": v} for k, v in state.missing_research.items()
            ],
            "user_prompt": state.user_prompt or "",
            "verification_note": (
                "All research and candidate CV evidence are pre-saved as art_... records; "
                "cite cv_evidence_citation.id for CV claims and research artifact IDs for JD/company/tech claims."
            ),
        }
        if state.final_revision > 0 and state.revision_recovery_strategy:
            synthesis_input["review_recovery_strategy"] = state.revision_recovery_strategy
        await ledger.append_event_transactional(
            run_id=state.run_id,
            event_type="agent.activity",
            task_id=task.id,
            execution_id=task.id,
            payload={
                "execution_id": task.id,
                "activity_type": "evaluator_synthesizing",
                "description": f"Auditing {len(state.research_results)} research sources and candidate CV against {state.role_title} requirements...",
            },
        )

        async def execute_synthesis(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Run one evidence-evaluator synthesis attempt.

            Args:
                attempt: One-based attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution record and structured match analysis.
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
            emit_retry_mode=True,
            log_label=f"Synthesis task {task.id}",
        )
        if outcome.succeeded and outcome.execution is not None and outcome.output is not None:
            exec_rec, eval_data = outcome.execution, outcome.output
            dict_eval = (
                eval_data
                if isinstance(eval_data, dict)
                else (eval_data.model_dump() if hasattr(eval_data, "model_dump") else {})
            )
            dur = (time.perf_counter() - start_t) * 1000
            await complete_task(
                ledger, state.run_id, task, exec_rec, dur, exec_rec.public_summary
            )
            return {"match_analysis": dict_eval, "completed_task_ids": [task.id]}
        return {
            "match_analysis": {},
            "failed_task_ids": [task.id],
            "missing_outputs": {"match analysis": task.error},
        }

    return {
        "dynamic_router": dynamic_router,
        "execute_dynamic_task_node": execute_dynamic_task_node,
        "synthesize_node": synthesize_node,
    }
