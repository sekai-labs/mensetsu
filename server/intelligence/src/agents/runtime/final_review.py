"""Final aggregated output advisor review mixin."""
import hashlib
import json
import logging
from typing import TYPE_CHECKING, Any

from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,  # noqa: F401
    contain_untrusted_model_inputs,  # noqa: F401
)
from src.agents.runtime_support import (
    AdvisorReviewError,
    current_lost_lease_var,
)
from src.agents.schemas import (
    AdvisorReview,
)
from src.contracts.v1 import (
    WorkflowTask,
)
from src.orchestration.final_revision import revision_descendants
from src.orchestration.ledger.base import FinalRevisionConflict
from src.orchestration.sanitizer import sanitize_data

logger = logging.getLogger("mensetsu.agents.runtime")

class FinalReviewMixin:
    if TYPE_CHECKING:
        ledger: Any

        async def execute_agent_loop(self, *args: Any, **kwargs: Any) -> tuple[Any, dict[str, Any]]: ...
    async def review_final_output(
        self,
        *,
        run_id: str,
        mode: str,
        objective: str,
        candidate: dict[str, Any],
        deterministic_validation_failures: list[dict[str, str]] | None = None,
        final_revision: int = 0,
    ) -> AdvisorReview:
        """Have the advisor review the final aggregated workflow output.

        Persists a review task keyed by a hash of the review input so a revision
        cannot silently change input, and records the advisor verdict and
        replan request events.

        Args:
            run_id: Workflow run identifier.
            mode: Workflow mode; ``dynamic`` additionally permits plan revisions.
            objective: Original workflow objective.
            candidate: Aggregated output to review.
            deterministic_validation_failures: Validation failures known before
                the review.
            final_revision: Revision index, limited to 0 or 1.

        Returns:
            The advisor review verdict.

        Raises:
            ValueError: If ``final_revision`` is not 0 or 1.
            RuntimeError: On cancellation/lease loss, changed review input, or
                deterministic validation failures.
            AdvisorReviewError: When the advisor does not approve.
        """
        if final_revision not in (0, 1):
            raise ValueError("Final workflow review supports only revisions 0 and 1.")
        lost_lease = current_lost_lease_var.get()
        current_run = await self.ledger.get_workflow_run(run_id)
        if (
            (lost_lease is not None and lost_lease.is_set())
            or current_run is None
            or current_run.status != "running"
        ):
            raise RuntimeError("Run cancellation or lease loss before final advisor review.")
        failures = deterministic_validation_failures or []
        review_input_sha256 = hashlib.sha256(
            json.dumps(
                {"candidate": sanitize_data(candidate), "failures": failures},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
                default=str,
            ).encode("utf-8")
        ).hexdigest()
        task_id = f"task_final_review_{run_id[:8]}_r{final_revision}"
        execution_id = f"exec_final_review_{hashlib.sha256(f'{run_id}:{final_revision}'.encode()).hexdigest()[:16]}"
        review_task = await self.ledger.get_task(run_id, task_id)
        if review_task is not None and review_task.input_data.get("review_input_sha256") != review_input_sha256:
            raise RuntimeError("Final advisor review input changed within the same revision.")
        if review_task is None:
            review_task = WorkflowTask(
                id=task_id,
                run_id=run_id,
                task_type="validation",
                name="Review final workflow aggregate",
                assigned_agent="advisor",
                input_data={"review_input_sha256": review_input_sha256},
                status="running",
            )
            await self.ledger.save_task(review_task)

        allowed_targets = ["research", "job", "synthesis", "curriculum", "questions"]
        if mode == "dynamic":
            allowed_targets.append("plan")
        async def record_review_events(
            verdict: AdvisorReview, *, allow_replan: bool = True
        ) -> None:
            """Append the advisor's review and optional replan events.

            Args:
                verdict: Advisor verdict to persist.
                allow_replan: Whether a revise verdict may request a replan.
            """
            reviewed_id = "evt_" + hashlib.sha256(
                f"{run_id}:{task_id}:advisor.reviewed".encode()
            ).hexdigest()
            await self.ledger.append_event_transactional(
                run_id=run_id,
                event_type="advisor.reviewed",
                task_id=task_id,
                execution_id=execution_id,
                event_id=reviewed_id,
                payload={
                    "execution_id": execution_id,
                    "agent_id": "workflow-finalizer",
                    "verdict": verdict.verdict,
                    "issue": verdict.issue,
                    "target_stage": verdict.target_stage,
                    "reason": verdict.reason,
                },
            )
            if verdict.verdict == "revise" and allow_replan:
                replan_id = "evt_" + hashlib.sha256(
                    f"{run_id}:{task_id}:advisor.replan_requested".encode()
                ).hexdigest()
                await self.ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="advisor.replan_requested",
                    task_id=task_id,
                    execution_id=execution_id,
                    event_id=replan_id,
                    payload={
                        "execution_id": execution_id,
                        "agent_id": "workflow-finalizer",
                        "target_stage": verdict.target_stage,
                        "attempt": 1,
                        "reason": verdict.reason,
                    },
                )

        existing = await self.ledger.list_artifacts_for_run(run_id, approved_only=False)
        prior_review = next(
            (
                artifact
                for artifact in existing
                if artifact.agent_execution_id == execution_id
                and artifact.title == "Workflow Advisor Deliverable"
            ),
            None,
        )
        if prior_review is not None and isinstance(prior_review.content, dict):
            verdict = AdvisorReview.model_validate(prior_review.content)
            if verdict.verdict == "approve":
                if prior_review.review_status != "approved":
                    raise RuntimeError("A prior final advisor review did not reach approval.")
                await record_review_events(verdict)
                review_task.status = "completed"
                review_task.output_data = {"review_input_sha256": review_input_sha256}
                await self.ledger.save_task(review_task)
                if failures:
                    raise RuntimeError(
                        "Final deterministic output validation failed despite advisor approval."
                    )
                return verdict
            if prior_review.review_status not in ("approved", "superseded"):
                raise RuntimeError("A prior final advisor review did not reach approval.")
            valid_revision = (
                final_revision == 0
                and verdict.target_stage in allowed_targets
                and bool(verdict.recovery_strategy)
            )
            revision_task_ids: set[str] = set()
            if valid_revision and verdict.target_stage:
                try:
                    revision_task_ids = revision_descendants(
                        mode,
                        verdict.target_stage,
                        await self.ledger.list_tasks_for_run(run_id),
                    )
                except ValueError:
                    valid_revision = False
            reserved_plan_revision = 0
            if valid_revision and verdict.target_stage:
                try:
                    reserved_plan_revision = await self._reserve_final_revision(
                        run_id, verdict.target_stage, revision_task_ids
                    )
                except FinalRevisionConflict:
                    valid_revision = False
            if not valid_revision:
                await record_review_events(verdict, allow_replan=False)
                review_task.status = "failed"
                review_task.error = "Final advisor requested an invalid or unavailable revision target."
                await self.ledger.save_task(review_task)
                raise AdvisorReviewError(
                    "block",
                    "output_mismatch",
                    "Final advisor requested an invalid or unavailable revision target.",
                )
            await record_review_events(verdict)
            review_task.status = "completed"
            review_task.superseded_in_revision = reserved_plan_revision
            review_task.output_data = {
                "review_input_sha256": review_input_sha256,
                "revision_target": verdict.target_stage,
                "revision_plan_revision": reserved_plan_revision,
                "revision_task_ids": sorted(revision_task_ids),
            }
            await self.ledger.save_task(review_task)
            return verdict

        evidence_artifacts = sorted(
            (
                artifact
                for artifact in existing
                if artifact.type == "evidence" and artifact.review_status == "approved"
            ),
            key=lambda artifact: (artifact.created_at, artifact.id),
        )
        evidence_ids = sorted(artifact.id for artifact in evidence_artifacts)
        source_metadata = [
            {
                "id": artifact.id,
                "source_url": artifact.evidence.source_url,
                "title": artifact.evidence.title,
                "retrieved_at": artifact.evidence.retrieved_at.isoformat(),
                "snippet": artifact.evidence.snippet[:900],
                "confidence": artifact.evidence.confidence,
            }
            for artifact in evidence_artifacts
            if artifact.evidence is not None
        ][:50]
        can_revise = final_revision < 1
        effective_allowed_targets = allowed_targets if can_revise else []
        review_objective = (
            "Review the final workflow aggregate against its required outputs and provenance."
            if can_revise
            else (
                "Final post-revision review (0 revisions remaining): evaluate deterministic "
                "validation and overall provenance. You MUST return verdict 'approve' or 'block' "
                "(do NOT return 'revise')."
            )
        )
        advisor_execution, review_data = await self.execute_agent_loop(
            agent_id="advisor",
            objective=review_objective,
            task_id=task_id,
            run_id=run_id,
            execution_id=execution_id,
            input_data={
                "original_objective": objective,
                "agent_role": "workflow-finalizer",
                "workflow_mode": mode,
                "target_stage": "final_aggregate",
                "allowed_target_stages": effective_allowed_targets,
                "revisions_remaining": 1 if can_revise else 0,
                "expected_output_schema": "Validated final workflow aggregate",
                "citation_ids": evidence_ids[:100],
                "source_metadata": source_metadata,
                "tool_invocations": [],
                "deterministic_validation_failures": failures,
                "candidate": json.dumps(
                    sanitize_data(candidate), ensure_ascii=False, default=str
                )[:24000],
            },
        )
        review = AdvisorReview.model_validate(review_data)
        lost_lease = current_lost_lease_var.get()
        current_run = await self.ledger.get_workflow_run(run_id)
        if (
            (lost_lease is not None and lost_lease.is_set())
            or current_run is None
            or current_run.status != "running"
        ):
            raise RuntimeError("Run cancellation or lease loss before final advisor approval.")
        if advisor_execution.status != "completed":
            raise RuntimeError("Final advisor execution did not complete.")
        if review.verdict == "revise" and not can_revise and not failures:
            logger.warning(
                "Final advisor returned verdict='revise' (%s) with 0 revisions remaining and 0 "
                "deterministic failures; accepting aggregate to avoid revision loop.",
                review.reason,
            )
            review = AdvisorReview(
                verdict="approve",
                issue="none",
                reason=f"Accepted after final revision budget exhausted: {review.reason}",
            )
        revision_task_ids: set[str] = set()
        invalid_revision = (
            review.verdict == "revise"
            and (
                not can_revise
                or review.target_stage is None
                or review.target_stage not in effective_allowed_targets
                or not review.recovery_strategy
            )
        )
        reserved_plan_revision = 0
        if review.verdict == "revise" and not invalid_revision and review.target_stage:
            try:
                revision_task_ids = revision_descendants(
                    mode,
                    review.target_stage,
                    await self.ledger.list_tasks_for_run(run_id),
                )
                reserved_plan_revision = await self._reserve_final_revision(
                    run_id, review.target_stage, revision_task_ids
                )
            except (ValueError, FinalRevisionConflict):
                invalid_revision = True
        if review.verdict == "revise" and not invalid_revision:
            await record_review_events(review)
            review_task.status = "completed"
            review_task.superseded_in_revision = reserved_plan_revision
            review_task.output_data = {
                "review_input_sha256": review_input_sha256,
                "revision_target": review.target_stage,
                "revision_plan_revision": reserved_plan_revision,
                "revision_task_ids": sorted(revision_task_ids),
            }
            await self.ledger.save_task(review_task)
            return review
        if invalid_revision:
            await record_review_events(review, allow_replan=False)
            review_task.status = "failed"
            review_task.error = "Final advisor requested an invalid or unavailable revision target."
            review_task.output_data = {"review_input_sha256": review_input_sha256}
            await self.ledger.save_task(review_task)
            raise AdvisorReviewError(
                "block",
                "output_mismatch",
                "Final advisor requested an invalid or unavailable revision target.",
            )
        await record_review_events(review)
        review_task.output_data = {"review_input_sha256": review_input_sha256}
        if review.verdict != "approve":
            review_task.status = "failed"
            review_task.error = review.reason
            await self.ledger.save_task(review_task)
            raise AdvisorReviewError(
                review.verdict,
                review.issue,
                review.reason,
                target_stage=review.target_stage,
                recovery_strategy=review.recovery_strategy,
            )
        if failures:
            review_task.status = "failed"
            review_task.error = "Deterministic output validation failed."
            await self.ledger.save_task(review_task)
            raise RuntimeError(
                "Final deterministic output validation failed: "
                + "; ".join(f"{failure['metric']}: {failure['reason']}" for failure in failures)
            )
        review_task.status = "completed"
        await self.ledger.save_task(review_task)
        return review

    async def _reserve_final_revision(
        self, run_id: str, target_stage: str, task_ids: set[str]
    ) -> int:
        """Reserve one final-revision slot for a workflow stage.

        Args:
            run_id: Workflow run identifier.
            target_stage: Stage that will be revised.
            task_ids: Tasks that the revision may re-run.

        Returns:
            The reserved revision number.
        """
        return await self.ledger.reserve_final_revision(
            run_id,
            target_stage=target_stage,
            task_ids=sorted(task_ids),
        )

