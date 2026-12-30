import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from src.contracts.v1 import (
    PlanRevisedPayload,
    WorkflowDefinition,
    WorkflowRun,
)
from src.orchestration.shared import DEFINITIONS, get_ledger, job_queue

logger = logging.getLogger("mensetsu.orchestration.service")

_CREATE_PAYLOAD_KEY_PREFIX = "mensetsu:create_payload:"
_CREATE_PAYLOAD_TTL_SECONDS = 7 * 24 * 60 * 60
_PLACEHOLDER_COMPANY = "Target Company"
_PLACEHOLDER_ROLE = "Target Role"


def _empty_run_context() -> dict[str, Any]:
    """Return the job-payload fields shared by all workflow definitions."""
    return {
        "company_name": "",
        "role_title": "",
        "company_urls": [],
        "resume_text": "",
        "resume_upload_id": None,
        "resume_filename": None,
        "job_description": "",
        "jd_url": None,
        "seniority": None,
        "user_prompt": None,
        "workflow_mode": "hybrid",
        "llm_config": None,
    }


async def _queue_client() -> Any | None:
    """Return the job queue's Redis client when the backend exposes one."""
    get_client = getattr(job_queue, "get_client", None)
    if get_client is None:
        return None
    try:
        return await get_client()
    except Exception as error:
        logger.warning(f"Could not open the queue Redis client for run context: {error}")
        return None


async def _remember_create_payload(run_id: str, payload: dict[str, Any]) -> None:
    """Persist non-secret run inputs so a later resume can rebuild the job payload."""
    client = await _queue_client()
    if client is None:
        return
    safe_payload = {key: value for key, value in payload.items() if key != "llm_config"}
    try:
        await client.set(
            f"{_CREATE_PAYLOAD_KEY_PREFIX}{run_id}",
            json.dumps(safe_payload, ensure_ascii=False, separators=(",", ":")),
            ex=_CREATE_PAYLOAD_TTL_SECONDS,
            nx=True,
        )
    except Exception as error:
        logger.warning(f"Could not persist create payload for run {run_id}: {error}")


async def _load_create_payload(run_id: str) -> dict[str, Any] | None:
    """Load the create payload stored when the run was enqueued."""
    client = await _queue_client()
    if client is None:
        return None
    try:
        raw = await client.get(f"{_CREATE_PAYLOAD_KEY_PREFIX}{run_id}")
        if not raw:
            return None
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else None
    except Exception as error:
        logger.warning(f"Could not load create payload for run {run_id}: {error}")
        return None


async def _forget_create_payload(run_id: str) -> None:
    """Drop the cached create payload after its run is deleted."""
    client = await _queue_client()
    if client is None:
        return
    try:
        await client.delete(f"{_CREATE_PAYLOAD_KEY_PREFIX}{run_id}")
    except Exception as error:
        logger.warning(f"Could not delete create payload for run {run_id}: {error}")


def _first_query_row(response: Any) -> dict[str, Any] | None:
    """Extract the first dict row from a SurrealDB query response."""
    if not isinstance(response, list):
        return None
    for item in response:
        if not isinstance(item, dict) or not item.get("result"):
            continue
        result = item["result"]
        if isinstance(result, dict):
            return result
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
    return None


async def _load_run_context_from_db(active_ledger: Any, run: WorkflowRun) -> dict[str, Any]:
    """Load real workspace/resume/JD inputs for a run whose payload expired."""
    db = getattr(active_ledger, "db", None)
    if db is None:
        return {}
    workspace_id = str(run.workspace_id).replace("workspace:", "")
    context: dict[str, Any] = {}
    queries = (
        (
            "workspace",
            "SELECT company_name, role_title, seniority, company_urls, user_prompt, workflow_mode "
            "FROM type::record('workspace', $record_id);",
            workspace_id,
            (
                "company_name",
                "role_title",
                "seniority",
                "company_urls",
                "user_prompt",
                "workflow_mode",
            ),
        ),
        (
            "resume",
            "SELECT raw_text, source_upload_id, source_filename FROM ONLY type::record('resume', $record_id);",
            f"res_{workspace_id}",
            ("resume_text", "resume_upload_id", "resume_filename"),
        ),
        (
            "job_description",
            "SELECT raw_text, jd_url FROM ONLY type::record('job_description', $record_id);",
            f"jd_{workspace_id}",
            ("job_description", "jd_url"),
        ),
    )
    for table, query, record_id, fields in queries:
        try:
            row = _first_query_row(
                await db.execute_query(query, vars={"record_id": record_id})
            )
        except Exception as error:
            logger.warning(
                f"Could not load {table} context for workspace {workspace_id}: {error}"
            )
            continue
        if not row:
            continue
        for field in fields:
            if field in ("resume_text", "job_description"):
                value = row.get("raw_text")
            elif field == "resume_upload_id":
                raw_upload = row.get("source_upload_id")
                value = (
                    str(raw_upload).removeprefix("resume_upload:")
                    if raw_upload
                    else None
                )
            elif field == "resume_filename":
                value = row.get("source_filename")
            else:
                value = row.get(field)
            if value:
                context[field] = value
    return context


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

        job_payload = {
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
        }
        await _remember_create_payload(run.id, job_payload)
        try:
            await job_queue.enqueue_job(
                run_id=run.id,
                payload=job_payload,
                deduplicate_by_run_id=idempotency_key is not None,
            )
        except Exception:
            await _forget_create_payload(run.id)
            raise
        return run

    @staticmethod
    async def resume_plan(
        run_id: str,
        prompt: str,
        llm_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Bump the run's plan revision and enqueue a planning resume.

        Args:
            run_id: Id of the run whose plan is being resumed.
            prompt: User prompt that drives the revised plan.
            llm_config: Fresh provider configuration supplied by the API.

        Returns:
            Status payload with the run id and new plan revision.

        Raises:
            KeyError: If the run does not exist.
            ValueError: If the run is completed, failed, or cancelled.
        """
        active_ledger = get_ledger()
        run = await active_ledger.get_workflow_run(run_id)
        if not run:
            raise KeyError(f"Workflow run '{run_id}' not found")
        if run.status not in ("pending", "running"):
            raise ValueError(
                f"Workflow run '{run_id}' cannot resume planning from status '{run.status}'."
            )

        new_revision = run.plan_revision + 1
        await active_ledger.update_workflow_run(run_id, {"plan_revision": new_revision})
        await active_ledger.append_event_transactional(
            run_id=run_id,
            event_type="plan.revised",
            payload=PlanRevisedPayload(
                revision=new_revision,
                reason=prompt,
            ).model_dump(),
        )

        context = _empty_run_context()
        stored_payload = await _load_create_payload(run.id)
        if stored_payload is None:
            context.update(await _load_run_context_from_db(active_ledger, run))
        else:
            context.update(stored_payload)
            if (
                context.get("company_name") in (None, "", _PLACEHOLDER_COMPANY)
                or context.get("role_title") in (None, "", _PLACEHOLDER_ROLE)
            ):
                db_context = await _load_run_context_from_db(active_ledger, run)
                for field in ("company_name", "role_title"):
                    if context.get(field) in (
                        None,
                        "",
                        _PLACEHOLDER_COMPANY,
                        _PLACEHOLDER_ROLE,
                    ) and db_context.get(field):
                        context[field] = db_context[field]
        context.update(
            {
                "run_id": run.id,
                "workflow_id": run.workflow_id,
                "workspace_id": run.workspace_id,
                "user_id": run.user_id,
                "user_prompt": prompt,
                "plan_revision": new_revision,
                "resume_plan": True,
                "llm_config": llm_config,
            }
        )
        await job_queue.enqueue_job(run_id=run.id, payload=context)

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
        await _forget_create_payload(run.id)
        return {"deleted": True, "run_id": run.id}

