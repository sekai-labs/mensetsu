"""Task dispatch, execution, and routing nodes for the dynamic workflow."""
import logging
import time
from typing import Any

from langgraph.types import Send

from src.agents.runtime import agent_runtime
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.dynamic_state import PLANNABLE_AGENTS, TASK_ATTEMPTS, DynamicWorkflowState

logger = logging.getLogger("mensetsu.orchestration.dynamic_workflow")


def build_execution_nodes(*, ledger, check_lease, agent_input):
    """Create the dynamic workflow's join, routing, and task-execution nodes.

    Args:
        ledger: Durable ledger for task/execution records.
        check_lease: Callable that raises if the worker lease was lost.
        agent_input: Builder that assembles the agent input for a task.

    Returns:
        ``(join_node, route_from_join, execute_task_node)``.
    """

    async def join_node(state: DynamicWorkflowState) -> dict[str, Any]:
        """No-op synchronization point before routing the next wave.

        Returns:
            An empty state update.
        """
        return {}

    def route_from_join(state: DynamicWorkflowState):
        """Dispatch ready tasks, or advance to revision/outputs when done.

        Revises once the root tasks finish; otherwise fans out one ``Send``
        per task whose dependencies are all complete. When nothing is ready
        but tasks remain, the plan is stalled and cannot progress.

        Args:
            state: Current dynamic workflow state.

        Returns:
            ``"revise"``, ``"outputs"``, or a list of ``Send`` invocations.

        Raises:
            RuntimeError: If remaining tasks have unmet dependencies that no
                runnable task can satisfy.
        """
        completed = set(state.completed_task_ids)
        failed = set(state.failed_task_ids)
        finished = completed | failed
        blocked = [
            t
            for t in state.tasks
            if t["id"] not in finished and any(d in failed for d in t.get("dependencies", []))
        ]
        finished |= {t["id"] for t in blocked}
        remaining = [t for t in state.tasks if t["id"] not in finished]
        roots_done = all(t["id"] in finished for t in state.tasks if not t.get("dependencies"))
        if not state.revision_evaluated and roots_done:
            return "revise"
        if not remaining:
            return "outputs"
        ready = [t for t in remaining if all(d in completed for d in t.get("dependencies", []))]
        if not ready:
            raise RuntimeError(
                f"Dynamic plan for {state.run_id} stalled: {[t['id'] for t in remaining]} have unmet dependencies."
            )
        payload = state.model_dump(
            include={
                "run_id",
                "company_name",
                "role_title",
                "company_urls",
                "job_description",
                "jd_url",
                "jd_evidence_id",
                "revision_recovery_strategy",
                "revision_plan_revision",
            }
        )
        return [Send("execute_dynamic_task", {**payload, "task": t}) for t in ready]

    async def execute_task_node(arg: dict[str, Any]) -> dict[str, Any]:
        """Execute one dispatched task with bounded recovery attempts.

        Reuses a prior completed result when present. Otherwise runs the
        agent loop through :func:`run_task_attempts`, records a completed task
        with its execution id and structured result on success, and for a
        required task raises the underlying failure; optional tasks surface a
        blocked entry instead.

        Args:
            arg: Dispatched payload containing ``run_id`` and the ``task``.

        Returns:
            State updates with the completed task id/result or a blocked
            research entry.

        Raises:
            RuntimeError: If the task record is missing, or if a required task
                fails after its attempts.
        """
        check_lease()
        task_info = arg["task"]
        run_id = arg["run_id"]
        result_key = PLANNABLE_AGENTS[task_info["assigned_agent"]]
        existing = await ledger.get_task(run_id, task_info["id"])
        if existing is None:
            raise RuntimeError(
                f"Dynamic task {task_info['id']} was dispatched for {run_id} without a registered task record."
            )
        if existing and existing.status == "completed" and existing.output_data.get("result"):
            return {
                "completed_task_ids": [task_info["id"]],
                "research_results": {result_key: existing.output_data["result"]},
            }

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_info["id"],
            run_id=run_id,
            task_type="dynamic",
            name=task_info["name"],
            assigned_agent=task_info["assigned_agent"],
            dependencies=task_info.get("dependencies", []),
            required=task_info["required"],
            added_in_revision=existing.added_in_revision,
            status="running",
        )
        async def execute_dynamic(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Execute this dynamic task's agent loop for one attempt.

            Args:
                attempt: Zero-based attempt index.
                recovery_context: Recovery guidance for retries; ``None`` on
                    the first attempt.

            Returns:
                The execution record and structured output from the agent
                runtime.
            """
            return await agent_runtime.execute_agent_loop(
                agent_id=task.assigned_agent,
                objective=f"{task.name} ({arg['role_title']} at {arg['company_name']})",
                task_id=task.id,
                run_id=run_id,
                input_data=agent_input(arg, task_info),
                recovery_context=recovery_context,
            )

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=run_id,
            task=task,
            agent_id=task.assigned_agent,
            execute=execute_dynamic,
            max_attempts=TASK_ATTEMPTS,
            log_label=f"Dynamic task {task.id} ({task.assigned_agent})",
        )
        if outcome.succeeded:
            assert outcome.execution is not None
            exec_rec, structured = outcome.execution, outcome.output
            result = (
                structured
                if isinstance(structured, dict)
                else (structured.model_dump() if structured is not None else {})
            )
            await complete_task(
                ledger,
                run_id,
                task,
                exec_rec,
                (time.perf_counter() - start_t) * 1000,
                exec_rec.public_summary,
                output_data={"result": result},
            )
            return {
                "completed_task_ids": [task.id],
                "research_results": {result_key: result},
            }

        blocked = outcome.failure or {}
        if task_info["required"]:
            raise RuntimeError(
                f"Task {task.id} {blocked.get('category', 'failed')} after "
                f"permission-bounded reflection: {blocked.get('reason', outcome.error)}"
            ) from outcome.error
        return {
            "failed_task_ids": [task.id],
            "missing_research": {result_key: f"{task.id}: {task.error}"},
        }


    return join_node, route_from_join, execute_task_node
