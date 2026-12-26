import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from src.contracts.v1 import (
    WorkflowDefinition,
    WorkflowRun,
)
from src.orchestration.shared import DEFINITIONS, get_ledger, job_queue

logger = logging.getLogger("mensetsu.orchestration.service")


class WorkflowCommandsMixin:
    @staticmethod
    async def list_definitions() -> list[WorkflowDefinition]:
        """Return all registered workflow definitions.

        Returns:
            The shared definition list exposed to API callers.
        """
        return DEFINITIONS

    @staticmethod
    async def create_run(
        workspace_id: str,
        user_id: str,
        workflow_id: str = "interview-preparation-hybrid",
        company_name: str = "Target Company",
        role_title: str = "Target Role",
        company_urls: list[str] | None = None,
        resume_text: str = "",
        resume_upload_id: str | None = None,
        resume_filename: str | None = None,
        job_description: str = "",
        jd_url: str | None = None,
        seniority: str | None = None,
        user_prompt: str | None = None,
        workflow_mode: str | None = None,
        llm_config: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> WorkflowRun:
        """Create a workflow run and enqueue its initial job.

        When an idempotency key is supplied, the run and a scoped request key
        are created atomically, and a repeated key with the same request hash
        returns the previously created run instead of creating another.

        Args:
            workspace_id: Owning workspace id.
            user_id: Owning user id.
            workflow_id: Registered workflow definition id.
            company_name: Target company for the workflow inputs.
            role_title: Target role title.
            company_urls: Optional company research URLs.
            resume_text: Resume contents.
            resume_upload_id: Optional stored resume upload id.
            resume_filename: Optional resume filename.
            job_description: Job description text.
            jd_url: Optional job description URL.
            seniority: Optional seniority hint.
            user_prompt: Optional free-form user instructions.
            workflow_mode: Optional workflow mode override.
            llm_config: Optional LLM configuration passed to the worker.
            idempotency_key: Optional client key making creation idempotent.

        Returns:
            The newly created, or previously reserved, workflow run.

        Raises:
            ValueError: If ``workflow_id`` is not a registered definition.
            IdempotencyConflict: If the key was reused with different inputs.
        """
        wf_def = next((d for d in DEFINITIONS if d.id == workflow_id), None)
        if wf_def is None:
            raise ValueError(
                f"Unknown workflow_id '{workflow_id}'. Known: {[d.id for d in DEFINITIONS]}"
            )

        run_id = f"run_{uuid.uuid4().hex}"
        run = WorkflowRun(
            id=run_id,
            workflow_id=wf_def.id,
            workflow_name=wf_def.name,
            workspace_id=workspace_id,
            user_id=user_id,
            type=wf_def.type,
            status="pending",
            current_phase="queued",
            plan_revision=1,
            last_seq=0,
        )

        active_ledger = get_ledger()
        if idempotency_key is not None:
            request = {
                "workspace_id": workspace_id,
                "user_id": user_id,
                "operation": "create_run",
                "workflow_id": wf_def.id,
                "company_name": company_name,
                "role_title": role_title,
                "company_urls": company_urls or [],
                "resume_text": resume_text,
                "resume_upload_id": resume_upload_id,
                "resume_filename": resume_filename,
                "job_description": job_description,
                "jd_url": jd_url,
                "seniority": seniority,
                "user_prompt": user_prompt,
                "workflow_mode": workflow_mode,
            }
            canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            request_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            scope_key = json.dumps(
                [user_id, workspace_id, "create_run", idempotency_key],
                separators=(",", ":"),
                ensure_ascii=False,
            )
            record_id = "idem_" + hashlib.sha256(scope_key.encode("utf-8")).hexdigest()
            run, _created = await active_ledger.create_idempotent_workflow_run(
                run, record_id, request_hash
            )
        else:
            await active_ledger.create_workflow_run(run)
            await active_ledger.append_event_transactional(
                run_id=run.id,
                event_type="workflow.created",
                payload={
                    "workflow_id": run.workflow_id,
                    "workspace_id": run.workspace_id,
                    "user_id": run.user_id,
                    "type": run.type,
                },
            )
            run.last_seq = 1

        await job_queue.enqueue_job(
            run_id=run.id,
            payload={
                "run_id": run.id,
                "workflow_id": run.workflow_id,
                "workspace_id": workspace_id,
                "user_id": user_id,
                "company_name": company_name,
                "role_title": role_title,
                "company_urls": company_urls or [],
                "resume_text": resume_text,
                "resume_upload_id": resume_upload_id,
                "resume_filename": resume_filename,
                "job_description": job_description,
                "jd_url": jd_url,
                "seniority": seniority,
                "user_prompt": user_prompt,
                "workflow_mode": workflow_mode,
                "llm_config": llm_config,
            },
            deduplicate_by_run_id=idempotency_key is not None,
        )
        return run

    @staticmethod
    async def resume_plan(run_id: str, prompt: str) -> dict[str, Any]:
        """Bump the run's plan revision and enqueue a planning resume.

        Args:
            run_id: Id of the run whose plan is being resumed.
            prompt: User prompt that drives the revised plan.

        Returns:
            Status payload with the run id and new plan revision.

        Raises:
            KeyError: If the run does not exist.
        """
        active_ledger = get_ledger()
        run = await active_ledger.get_workflow_run(run_id)
        if not run:
            raise KeyError(f"Workflow run '{run_id}' not found")

        new_revision = run.plan_revision + 1
        await active_ledger.update_workflow_run(run_id, {"plan_revision": new_revision})
        await active_ledger.append_event_transactional(
            run_id=run_id,
            event_type="plan.revised",
            payload={"run_id": run_id, "prompt": prompt, "plan_revision": new_revision},
        )

        await job_queue.enqueue_job(
            run_id=run.id,
            payload={
                "run_id": run.id,
                "workflow_id": run.workflow_id,
                "workspace_id": run.workspace_id,
                "user_id": run.user_id,
                "company_name": "Target Company",
                "role_title": "Target Role",
                "user_prompt": prompt,
                "plan_revision": new_revision,
                "resume_plan": True,
            },
        )

        return {"status": "plan_resumed", "run_id": run_id, "plan_revision": new_revision}

    @staticmethod
    async def cancel_run(run_id: str) -> WorkflowRun:
        """Cancel a run unless it is already terminal.

        Publishes a cancellation signal (best effort), transitions the run to
        ``cancelled`` from pending/running, sweeps remaining work to terminal
        (best effort), and appends a cancellation event.

        Args:
            run_id: Id of the run to cancel.

        Returns:
            The run after cancellation, or its current state when it was
            already terminal or the transition did not apply.

        Raises:
            KeyError: If the run does not exist.
        """
        active_ledger = get_ledger()
        run = await active_ledger.get_workflow_run(run_id)
        if not run:
            raise KeyError("Run not found")
        if run.status in ("completed", "failed", "cancelled"):
            return run

        try:
            await job_queue.cancel_run(run_id)
        except Exception as ce:
            logger.warning(f"Could not publish cancellation signal for run {run_id}: {ce}")

        transitioned = await active_ledger.transition_workflow_run_status(
            run_id,
            "cancelled",
            from_statuses=("pending", "running"),
            updates={
                "current_phase": "cancelled",
                "completed_at": datetime.now(timezone.utc),
            },
        )
        if not transitioned:
            current = await active_ledger.get_workflow_run(run_id)
            return current or run

        try:
            await active_ledger.sweep_run_to_terminal(run_id, reason="run cancelled")
        except Exception as se:
            logger.error(f"Run-end sweep failed for cancelled run {run_id}: {se}")
        await active_ledger.append_event_transactional(
            run_id=run_id,
            event_type="workflow.cancelled",
            payload={"reason": "User cancellation requested", "cancelled_by": "api"},
        )
        cancelled = await active_ledger.get_workflow_run(run_id)
        return cancelled or run

    @staticmethod
    async def delete_run(run_id: str) -> dict[str, Any]:
        """Cancel if active, then permanently delete a workflow run and its records.

        Args:
            run_id: Id of the run to delete.

        Returns:
            Dictionary confirming ``{"deleted": True, "run_id": run_id}``.

        Raises:
            KeyError: If the run does not exist.
        """
        active_ledger = get_ledger()
        run = await active_ledger.get_workflow_run(run_id)
        if not run:
            raise KeyError("Run not found")
        if run.status in ("pending", "running"):
            try:
                await job_queue.cancel_run(run_id)
            except Exception as ce:
                logger.warning(f"Could not publish cancellation signal before deleting {run_id}: {ce}")
        await active_ledger.delete_workflow_run(run_id)
        return {"deleted": True, "run_id": run.id}

