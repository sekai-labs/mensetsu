"""Subagent delegation tool."""
import asyncio
import contextlib
import uuid
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import tool

from src.agents.recovery import (
    agent_has_unrecoverable_side_effects,
    build_parent_evidence_packet,
    find_conflicting_helper,
    find_conflicting_objective,
    objectives_overlap,
    validate_helper_result,
)
from src.agents.registry import registry
from src.agents.runtime_support import (
    DELEGATION_PARENT_RESERVE_S,
    MAX_DELEGATION_CHILDREN,
    MAX_DELEGATION_DEPTH,
    current_agent_id_var,
    current_budget_clock_var,
)
from src.contracts.v1 import (
    AgentExecution,
    Delegation,
)

from .helpers import logger


def build_delegation_tool(
    runtime_obj: Any,
    execution: AgentExecution,
    run_id: str,
    depth: int,
    ancestors: list[str],
    model_override: BaseChatModel | None,
    helper_units: list[str],
) -> list[Any]:
    @tool(description="Delegate a specialized subtask through the scheduler.")
    async def delegate_task(target_agent_id: str, objective: str, reason: str) -> str:
        """Delegate a narrower unit of work to a permitted helper agent.

        Enforces maximum depth and child counts, cycle prevention, delegation
        permissions, objective-overlap rejection and a ban on helpers that
        perform unrecoverable side effects.

        Args:
            target_agent_id: Registered agent to run as the helper.
            objective: Self-contained unit the helper must investigate.
            reason: Justification recorded with the delegation.

        Returns:
            The validated helper result as JSON, or a rejection/error string.
        """
        if depth >= MAX_DELEGATION_DEPTH:
            return f"Delegation rejected: maximum delegation depth ({MAX_DELEGATION_DEPTH}) exceeded."
        if target_agent_id in ancestors:
            return f"Delegation rejected: cycle detected. Agent {target_agent_id} is in caller ancestry."
        parent_defn = registry.get(execution.agent_id)
        if target_agent_id not in parent_defn.delegation_permissions:
            return f"Delegation rejected: Agent '{execution.agent_id}' does not have delegation permission for '{target_agent_id}'."
        if len(execution.child_execution_ids) >= MAX_DELEGATION_CHILDREN:
            return f"Delegation rejected: maximum children count ({MAX_DELEGATION_CHILDREN}) reached."
        try:
            child_defn = registry.get(target_agent_id)
        except KeyError:
            allowed_registered = sorted(list(registry._agents.keys()))
            return (
                f"Delegation rejected: Agent '{target_agent_id}' is not a registered agent. "
                f"Available agents for delegation: {allowed_registered}."
            )
        if agent_has_unrecoverable_side_effects(child_defn):
            return (
                f"Delegation rejected: Agent '{target_agent_id}' may perform unrecoverable "
                "side effects and cannot be used for recovery."
            )
        if objectives_overlap(objective, execution.objective):
            return (
                "Delegation rejected: the helper objective overlaps the parent's own unit. "
                "Choose a narrower unit that the parent is not covering."
            )
        existing_delegations = await runtime_obj.ledger.list_delegations_for_run(run_id)
        parent_delegations = [
            delegation
            for delegation in existing_delegations
            if delegation.delegation_task_id == execution.task_id
            and delegation.parent_agent_id == execution.agent_id
        ]
        conflicting_helper = find_conflicting_helper(objective, parent_delegations)
        if conflicting_helper is not None:
            return (
                "Delegation rejected: this unit already has its single helper "
                f"({conflicting_helper.child_agent_id} / {conflicting_helper.id}). "
                "One helper is allowed per failed unit; continue with the evidence you have."
            )
        budget_clock = current_budget_clock_var.get()
        if budget_clock is not None:
            needed_s = float(child_defn.wall_time_seconds) + DELEGATION_PARENT_RESERVE_S
            if budget_clock.remaining_s() < needed_s:
                return (
                    "Not enough budget left to delegate; finish your research. "
                    f"Remaining {budget_clock.remaining_s():.0f}s, a delegation needs {needed_s:.0f}s."
                )
        parent_artifacts = await runtime_obj.ledger.list_artifacts_for_run(run_id)
        parent_packet = build_parent_evidence_packet(parent_artifacts, execution.id)
        claimed_unit = find_conflicting_objective(objective, helper_units)
        if claimed_unit is not None:
            return (
                "Delegation rejected: this unit already has its single helper. "
                "One helper is allowed per failed unit; continue with the evidence you have."
            )
        helper_units.append(objective)
        child_exec = AgentExecution(
            id=f"exec_{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            task_id=execution.task_id,
            parent_execution_id=execution.id,
            agent_id=target_agent_id,
            objective=objective,
            status="running",
            delegation_depth=depth + 1,
        )
        execution.child_execution_ids.append(child_exec.id)

        delegation = Delegation(
            id=f"del_{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            parent_execution_id=execution.id,
            child_execution_id=child_exec.id,
            parent_agent_id=execution.agent_id,
            child_agent_id=target_agent_id,
            delegation_task_id=execution.task_id,
            objective=objective,
            reason=reason,
            depth=depth + 1,
            status="running",
        )
        parent_agent_token = current_agent_id_var.set(execution.agent_id)
        from src.agents.schemas import (
            current_execution_saved_evidence_ids_var,
            current_saved_evidence_ids_var,
        )

        parent_evidence_ids = current_saved_evidence_ids_var.get()
        parent_exec_saved = current_execution_saved_evidence_ids_var.get()
        child_task: asyncio.Task | None = None
        clock = current_budget_clock_var.get()
        pause = clock.paused("delegated child wait") if clock is not None else contextlib.nullcontext()
        try:
            await runtime_obj.ledger.save_agent_execution(child_exec)
            await runtime_obj.ledger.save_delegation(delegation)
            await runtime_obj.ledger.append_event_transactional(
                run_id=run_id,
                event_type="delegation.started",
                task_id=execution.task_id,
                execution_id=execution.id,
                payload={"delegation_id": delegation.id, "child_execution_id": child_exec.id},
            )
            child_task = asyncio.create_task(
                runtime_obj.execute_agent_loop(
                    agent_id=target_agent_id,
                    objective=objective,
                    task_id=execution.task_id,
                    run_id=run_id,
                    input_data={
                        "delegated_reason": reason,
                        "parent_agent_id": execution.agent_id,
                        "parent_evidence_packet": parent_packet,
                    },
                    depth=depth + 1,
                    ancestors=ancestors + [execution.agent_id],
                    model_override=model_override,
                    execution_id=child_exec.id,
                    parent_execution_id=execution.id,
                )
            )
            with pause:
                child_exec, child_output = await child_task
            child_artifacts = await runtime_obj.ledger.list_artifacts_for_run(run_id)
            helper_result = validate_helper_result(child_exec, child_output, child_artifacts)
            child_summary = helper_result.summary
            delegation.status = "completed"
            delegation.output_artifact_ids = list(child_exec.artifact_ids)
            await runtime_obj.ledger.save_delegation(delegation)
        except asyncio.CancelledError:
            closer = asyncio.create_task(
                runtime_obj._close_orphaned_child(
                    child_task,
                    child_exec,
                    delegation,
                    execution,
                    run_id,
                    f"parent execution {execution.id} ended before delegated child finished",
                )
            )
            while not closer.done():
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.shield(closer)
            raise
        except Exception as de:
            logger.error(f"Delegation execution error: {de}", exc_info=True)
            persisted_child = await runtime_obj.ledger.get_agent_execution(run_id, child_exec.id)
            if persisted_child is None or persisted_child.status == "running":
                child_exec.status = "failed"
                child_exec.error = str(de) or de.__class__.__name__
                await runtime_obj.ledger.save_agent_execution(child_exec)
            delegation.status = "failed"
            delegation.error = str(de) or de.__class__.__name__
            delegation.output_artifact_ids = [
                a.id
                for a in await runtime_obj.ledger.list_artifacts_for_run(run_id)
                if a.agent_execution_id == child_exec.id
            ]
            await runtime_obj.ledger.save_delegation(delegation)
            await runtime_obj.ledger.append_event_transactional(
                run_id=run_id,
                event_type="delegation.failed",
                task_id=execution.task_id,
                execution_id=execution.id,
                payload={"delegation_id": delegation.id, "error": str(de)[:500]},
            )
            return (
                f"Delegation failed: {de}. Continue your own research without this deep dive; "
                "do not cite evidence from it."
            )
        finally:
            current_agent_id_var.reset(parent_agent_token)
            current_saved_evidence_ids_var.set(parent_evidence_ids)
            current_execution_saved_evidence_ids_var.set(parent_exec_saved)
        if parent_evidence_ids is not None:
            parent_evidence_ids.update(
                a.id for a in await runtime_obj.ledger.list_artifacts_for_run(run_id) if a.type == "evidence"
            )

        await runtime_obj.ledger.append_event_transactional(
            run_id=run_id,
            event_type="delegation.completed",
            task_id=execution.task_id,
            execution_id=execution.id,
            payload={
                "delegation_id": delegation.id,
                "child_execution_id": child_exec.id,
                "summary": child_summary[:500],
            },
        )

        return helper_result.to_json()

    return [delegate_task]
