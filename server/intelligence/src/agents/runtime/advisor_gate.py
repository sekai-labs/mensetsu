"""Advisor gate and revision loop mixin."""
import hashlib
import json
import logging
import time
import uuid
from typing import TYPE_CHECKING, Any

from langchain_core.language_models.chat_models import BaseChatModel

from src.agents.agent_tools import (
    contain_untrusted_text,
)
from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,  # noqa: F401
    build_cache_friendly_revision_message,
    contain_untrusted_model_inputs,  # noqa: F401
)
from src.agents.runtime_support import (
    AdvisorReviewError,
    AgentRecoveryContext,
    current_lost_lease_var,
)
from src.agents.schemas import (
    AdvisorReview,
)
from src.contracts.v1 import (
    AgentExecution,
)
from src.orchestration.limits import agent_limits
from src.orchestration.sanitizer import sanitize_data

from .helpers import AGENT_REVIEW_STAGES, _resolve_output_schema

logger = logging.getLogger("mensetsu.agents.runtime")

class AdvisorGateMixin:
    if TYPE_CHECKING:
        ledger: Any

        async def _run_agent_loop(
            self,
            agent_id: str,
            objective: str,
            task_id: str,
            run_id: str,
            input_data: dict[str, Any],
            model_override: BaseChatModel | None,
            depth: int,
            ancestors: list[str] | None,
            execution_id: str,
            parent_execution_id: str | None,
            recovery_context: AgentRecoveryContext | None = None,
            existing_exec_rec: AgentExecution | None = None,
            prior_messages: list[Any] | None = None,
            messages_out: list[Any] | None = None,
            tools_override: list[str] | None = None,
        ) -> tuple[AgentExecution, dict[str, Any]]: ...

        async def _finish_execution(
            self,
            exec_rec: AgentExecution,
            run_id: str,
            task_id: str,
            *,
            status: str,
            error: str | None = None,
            review_status: str | None = None,
        ) -> None: ...
    async def execute_agent_loop(
        self,
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        model_override: BaseChatModel | None = None,
        depth: int = 0,
        ancestors: list[str] | None = None,
        execution_id: str | None = None,
        parent_execution_id: str | None = None,
        recovery_context: AgentRecoveryContext | None = None,
        skip_advisor: bool = False,
        tools_override: list[str] | None = None,
    ) -> tuple[AgentExecution, dict[str, Any]]:
        """Run one agent to a structured deliverable, including advisor review.

        Acquires an execution slot, delegates to ``_run_agent_loop``, then—for
        non-advisor agents—submits the candidate to the advisor and records the
        verdict. Approval completes the execution; revise/block paths raise an
        ``AdvisorReviewError`` after persisting the failure.

        Args:
            agent_id: Registered agent role to execute.
            objective: Task objective given to the agent.
            task_id: Owning workflow task identifier.
            run_id: Workflow run identifier.
            input_data: Task context injected into the prompt.
            model_override: Optional chat model bypassing the router.
            depth: Delegation depth for this execution.
            ancestors: Agent IDs on the delegation path.
            execution_id: Optional pre-assigned execution ID (used for replays).
            parent_execution_id: Execution that delegated this work, if any.
            recovery_context: Retry/reflection context from a prior failure.

        Returns:
            The persisted execution record and its structured output mapping.

        Raises:
            RuntimeError: On advisor failure, cancellation/lease loss, or a
                corrupt cached advisor execution.
            AdvisorReviewError: When the advisor does not approve the output.
            AgentExecutionError: When the loop itself fails.
        """
        provided_execution_id = execution_id is not None
        execution_id = execution_id or f"exec_{uuid.uuid4().hex[:12]}"
        ledger = self.ledger
        if agent_id == "advisor" and provided_execution_id:
            prior_execution = await ledger.get_agent_execution(run_id, execution_id)
            if prior_execution is not None and prior_execution.status == "completed":
                prior_artifacts = await ledger.list_artifacts_for_run(
                    run_id, approved_only=False
                )
                prior_review = next(
                    (
                        artifact
                        for artifact in prior_artifacts
                        if artifact.agent_execution_id == execution_id
                        and artifact.title == "Workflow Advisor Deliverable"
                    ),
                    None,
                )
                if prior_review is None or not isinstance(prior_review.content, dict):
                    raise RuntimeError(
                        f"Completed advisor execution {execution_id} has no persisted review."
                    )
                return prior_execution, prior_review.content

        async def announce_wait(limit_label: str) -> None:
            """Record an activity event while the execution waits for a slot.

            Args:
                limit_label: Human-readable description of the limit that is
                    blocking the execution.
            """
            await ledger.append_event_transactional(
                run_id=run_id,
                event_type="agent.activity",
                task_id=task_id,
                execution_id=execution_id,
                payload={
                    "execution_id": execution_id,
                    "activity_type": "waiting_for_slot",
                    "description": f"{agent_id}: Waiting for execution slot ({limit_label})",
                },
            )

        slot_wait_started = time.perf_counter()
        session_messages: list[Any] = []
        async with agent_limits.execution_slot(run_id, agent_id, on_wait=announce_wait):
            slot_wait_s = time.perf_counter() - slot_wait_started
            if slot_wait_s >= 1.0:
                logger.info(
                    f"Execution {execution_id} ({agent_id}): execution slot wait took {slot_wait_s:.1f}s; "
                    "deadline not started during it"
                )
            exec_rec, candidate = await self._run_agent_loop(
                agent_id=agent_id,
                objective=objective,
                task_id=task_id,
                run_id=run_id,
                input_data=input_data,
                model_override=model_override,
                depth=depth,
                ancestors=ancestors,
                execution_id=execution_id,
                parent_execution_id=parent_execution_id,
                recovery_context=recovery_context,
                messages_out=session_messages,
                tools_override=tools_override,
            )

        if agent_id == "advisor" or skip_advisor:
            await self._finish_execution(
                exec_rec, run_id, task_id, status="completed", review_status="approved"
            )
            return exec_rec, candidate

        from langchain_core.messages import HumanMessage


        max_in_session_revisions = 2
        for rev_round in range(max_in_session_revisions + 1):
            try:
                from src.agents.schemas import current_execution_saved_evidence_ids_var
                own_evidence_ids = current_execution_saved_evidence_ids_var.get() or set()

                invocations = await ledger.list_tools_for_execution(exec_rec.id)
                tool_summary = [
                    {"tool": item.tool_name, "status": item.status}
                    for item in invocations.items[:50]
                ]
                referenced_evidence_ids: set[str] = set()

                def collect_evidence_ids(value: Any) -> None:
                    """Recursively collect cited evidence/source IDs into a closure set."""
                    if isinstance(value, dict):
                        for key, item in value.items():
                            if key in {"evidence_ids", "source_ids"} and isinstance(item, list):
                                referenced_evidence_ids.update(
                                    entry for entry in item if isinstance(entry, str)
                                )
                            collect_evidence_ids(item)
                    elif isinstance(value, list):
                        for item in value:
                            collect_evidence_ids(item)

                collect_evidence_ids(candidate)
                cited_only = sorted(referenced_evidence_ids)
                citation_ids = cited_only or sorted(str(item) for item in own_evidence_ids)
                evidence_metadata = [
                    {
                        "id": artifact.id,
                        "source_url": artifact.evidence.source_url,
                        "title": artifact.evidence.title,
                        "retrieved_at": artifact.evidence.retrieved_at.isoformat(),
                        "snippet": artifact.evidence.snippet[:200],
                        "confidence": artifact.evidence.confidence,
                    }
                    for artifact in await ledger.list_artifacts_for_run(run_id)
                    if artifact.type == "evidence"
                    and artifact.id in citation_ids
                    and artifact.evidence is not None
                ][:20]
                contract_keys = {
                    "target_category",
                    "question_count",
                    "count",
                    "required_categories",
                    "required_units",
                    "stage",
                }
                contract_context = {
                    key: input_data[key] for key in contract_keys if key in input_data
                }
                candidate_json = json.dumps(
                    sanitize_data(candidate), ensure_ascii=False, default=str
                )
                workflow_run = await ledger.get_workflow_run(run_id)
                workflow_mode = input_data.get("workflow_mode") or (
                    workflow_run.type if workflow_run is not None else None
                )
                expected_schema = _resolve_output_schema(agent_id, input_data)
                review_input = {
                    "original_objective": objective,
                    "agent_role": agent_id,
                    "workflow_mode": workflow_mode,
                    "target_stage": AGENT_REVIEW_STAGES.get(agent_id, "synthesis"),
                    "expected_output_schema": {
                        "name": expected_schema.__name__,
                        "fields": list(expected_schema.model_fields),
                        "contract_context": contract_context,
                    },
                    "citation_ids": citation_ids,
                    "source_metadata": evidence_metadata,
                    "tool_invocations": tool_summary,
                    "deterministic_validation_failures": input_data.get(
                        "validation_failures", []
                    ),
                    "candidate": candidate_json[:16000],
                }
                review_suffix = f"_r{rev_round}" if rev_round > 0 else ""
                _, review_data = await self.execute_agent_loop(
                    agent_id="advisor",
                    objective="Review the candidate deliverable against the supplied objective and contract.",
                    task_id=task_id,
                    run_id=run_id,
                    input_data=review_input,
                    model_override=model_override,
                    depth=depth,
                    ancestors=ancestors,
                    execution_id=(
                        f"exec_review_{hashlib.sha256(exec_rec.id.encode()).hexdigest()[:16]}{review_suffix}"
                    ),
                    parent_execution_id=exec_rec.id,
                )
                review = AdvisorReview.model_validate(review_data)
            except Exception as exc:
                await self._finish_execution(
                    exec_rec,
                    run_id,
                    task_id,
                    status="failed",
                    error=f"Advisor review failed: {exc}",
                    review_status="rejected",
                )
                raise RuntimeError(f"Advisor review failed for {agent_id}: {exc}") from exc

            lost_lease = current_lost_lease_var.get()
            current_run = await ledger.get_workflow_run(run_id)
            if (
                (lost_lease is not None and lost_lease.is_set())
                or (current_run is not None and current_run.status != "running")
            ):
                await self._finish_execution(
                    exec_rec,
                    run_id,
                    task_id,
                    status="failed",
                    error="Run cancellation or lease loss before advisor approval.",
                    review_status="rejected",
                )
                raise RuntimeError("Run cancellation or lease loss before advisor approval.")

            await ledger.append_event_transactional(
                run_id=run_id,
                event_type="advisor.reviewed",
                task_id=task_id,
                execution_id=exec_rec.id,
                payload={
                    "execution_id": exec_rec.id,
                    "agent_id": agent_id,
                    "verdict": review.verdict,
                    "issue": review.issue,
                    "target_stage": review.target_stage,
                    "reason": review.reason,
                },
            )
            if review.verdict == "approve":
                await self._finish_execution(
                    exec_rec, run_id, task_id, status="completed", review_status="approved"
                )
                return exec_rec, candidate

            can_revise_in_session = (
                review.verdict == "revise"
                and review.target_stage == AGENT_REVIEW_STAGES.get(agent_id, "synthesis")
                and rev_round < max_in_session_revisions
                and bool(session_messages)
            )
            if can_revise_in_session:
                await ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="agent.activity",
                    task_id=task_id,
                    execution_id=exec_rec.id,
                    payload={
                        "execution_id": exec_rec.id,
                        "activity_type": "advisor_revision",
                        "description": (
                            f"Advisor requested revision ({rev_round + 1}/{max_in_session_revisions}); "
                            f"continuing session: {review.reason[:180]}"
                        ),
                    },
                )
                feedback = contain_untrusted_text(
                    review.reason, label="UNTRUSTED_REVIEW_FEEDBACK"
                )
                strategy_note = (
                    f"\nSuggested fix: {contain_untrusted_text(review.recovery_strategy, label='UNTRUSTED_REVIEW_FEEDBACK')}"
                    if review.recovery_strategy
                    else ""
                )
                saved_list = ", ".join(citation_ids[:40]) if citation_ids else "none"
                compact_candidate = candidate_json[:10000]
                revision_msg = HumanMessage(
                    content=build_cache_friendly_revision_message(
                        objective=objective,
                        input_data=input_data,
                        saved_list=saved_list,
                        compact_candidate=compact_candidate,
                        feedback=feedback,
                        strategy_note=strategy_note,
                    )
                )
                exec_rec, candidate = await self._run_agent_loop(
                    agent_id=agent_id,
                    objective=objective,
                    task_id=task_id,
                    run_id=run_id,
                    input_data=input_data,
                    model_override=model_override,
                    depth=depth,
                    ancestors=ancestors,
                    execution_id=exec_rec.id,
                    parent_execution_id=parent_execution_id,
                    recovery_context=recovery_context,
                    existing_exec_rec=exec_rec,
                    prior_messages=[revision_msg],
                    messages_out=session_messages,
                    tools_override=tools_override,
                )
                continue

            await self._finish_execution(
                exec_rec,
                run_id,
                task_id,
                status="failed",
                error=review.reason,
                review_status="rejected",
            )
            if (
                review.verdict == "revise"
                and review.target_stage == AGENT_REVIEW_STAGES.get(agent_id, "synthesis")
                and review.recovery_strategy is not None
            ):
                await ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="advisor.replan_requested",
                    task_id=task_id,
                    execution_id=exec_rec.id,
                    payload={
                        "execution_id": exec_rec.id,
                        "agent_id": agent_id,
                        "target_stage": review.target_stage,
                        "attempt": (recovery_context.attempt if recovery_context else 0) + 1,
                        "reason": review.reason,
                    },
                )
                raise AdvisorReviewError(
                    review.verdict,
                    review.issue,
                    review.reason,
                    target_stage=review.target_stage,
                    recovery_strategy=review.recovery_strategy,
                )
            if review.verdict == "revise":
                raise AdvisorReviewError(
                    "block",
                    "output_mismatch",
                    "Advisor requested a correction outside this candidate's assigned stage.",
                )
            raise AdvisorReviewError("block", review.issue, review.reason)

        raise RuntimeError("Advisor revision loop exited unexpectedly.")

