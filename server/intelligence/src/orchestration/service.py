import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from src.contracts.v1 import (
    AgentExecution,
    AgentExecutionsPageResponse,
    ArtifactsPageResponse,
    DelegationGraphResponse,
    DelegationsPageResponse,
    EventsHistoryPageResponse,
    LogsPageResponse,
    RunsPageResponse,
    TaskGraphResponse,
    ToolInvocationsPageResponse,
    ToolOutputResponse,
    WorkflowDefinition,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration.shared import DEFINITIONS, get_ledger, job_queue

logger = logging.getLogger("mensetsu.orchestration.service")


class WorkflowService:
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
    async def list_runs(
        run_ids: list[str] | None = None,
        workspace_id: str | None = None,
        status: str | None = None,
        run_type: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> RunsPageResponse:
        """List runs by explicit ids or through filtered pagination.

        Args:
            run_ids: Optional explicit ids to fetch; when provided, at most 100
                and the other filters are ignored.
            workspace_id: Optional workspace filter.
            status: Optional status filter.
            run_type: Optional run type filter.
            limit: Maximum number of runs in a paginated page.
            cursor: Pagination cursor for the filtered listing.

        Returns:
            A page of runs; ``next_cursor`` is always None for explicit ids.

        Raises:
            ValueError: If more than 100 explicit ``run_ids`` are supplied.
        """
        active_ledger = get_ledger()
        if run_ids:
            if len(run_ids) > 100:
                raise ValueError("Maximum 100 run_ids allowed.")
            runs = []
            for r_id in run_ids:
                run = await active_ledger.get_workflow_run(r_id)
                if run:
                    runs.append(run)
            return RunsPageResponse(items=runs, next_cursor=None)

        return await active_ledger.list_workflow_runs(
            workspace_id=workspace_id,
            status=status,
            run_type=run_type,
            limit=limit,
            cursor=cursor,
        )

    @staticmethod
    async def get_run(run_id: str) -> WorkflowRun | None:
        """Fetch a workflow run by id.

        Args:
            run_id: Id of the run to fetch.

        Returns:
            The run, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_workflow_run(run_id)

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
    async def get_task(run_id: str, task_id: str) -> WorkflowTask | None:
        """Fetch a single task within a run.

        Args:
            run_id: Id of the run owning the task.
            task_id: Id of the task to fetch.

        Returns:
            The task, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_task(run_id, task_id)

    @staticmethod
    async def list_agents(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> AgentExecutionsPageResponse:
        """Return one page of agent executions for a run.

        Args:
            run_id: Id of the run to list executions for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of agent executions.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_agent_executions_page(run_id, cursor, limit)

    @staticmethod
    async def get_agent(run_id: str, execution_id: str) -> AgentExecution | None:
        """Fetch a single agent execution within a run.

        Args:
            run_id: Id of the run owning the execution.
            execution_id: Id of the execution to fetch.

        Returns:
            The execution, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_agent_execution(run_id, execution_id)

    @staticmethod
    async def list_agent_tools(
        run_id: str,
        execution_id: str,
        cursor: str | None = None,
        limit: int = 50,
    ) -> ToolInvocationsPageResponse:
        """Return one page of tool invocations for an agent execution.

        Args:
            run_id: Id of the run owning the execution.
            execution_id: Execution whose tool calls are listed.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of tool invocations.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_tools_for_execution(
            execution_id=execution_id, cursor=cursor, limit=limit
        )

    @staticmethod
    async def get_tool_output(
        run_id: str,
        tool_invocation_id: str,
        offset: int = 0,
        limit: int = 1000,
    ) -> ToolOutputResponse | None:
        """Return a UTF-8-safe byte slice of a tool invocation's output.

        Boundaries are advanced past continuation bytes so the returned chunk
        never splits a multi-byte character; offsets are clamped to the stored
        byte length.

        Args:
            run_id: Id of the run owning the invocation.
            tool_invocation_id: Tool invocation whose output is read.
            offset: Byte offset to start from; negative values clamp to 0.
            limit: Maximum bytes to return; values below 1 clamp to 1.

        Returns:
            The output slice with its byte offsets and ``has_more`` flag, or
            None when the invocation does not exist.
        """
        active_ledger = get_ledger()
        tool = await active_ledger.get_tool_invocation(run_id, tool_invocation_id)
        if not tool:
            return None
        summary = tool.output_summary or ""
        encoded_summary = summary.encode("utf-8")
        total_bytes = len(encoded_summary)
        start = min(max(offset, 0), total_bytes)
        while start < total_bytes and encoded_summary[start] & 0xC0 == 0x80:
            start += 1

        effective_limit = max(limit, 1)
        end = min(start + effective_limit, total_bytes)
        while end < total_bytes and encoded_summary[end] & 0xC0 == 0x80:
            end += 1

        chunk = encoded_summary[start:end].decode("utf-8")
        return ToolOutputResponse(
            tool_invocation_id=tool_invocation_id,
            offset=start,
            limit=effective_limit,
            total_bytes=total_bytes,
            has_more=end < total_bytes,
            content=chunk,
        )

    @staticmethod
    async def list_delegations(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> DelegationsPageResponse:
        """Return one page of delegations for a run.

        Args:
            run_id: Id of the run to list delegations for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of delegations.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_delegations_page(run_id, cursor, limit)

    @staticmethod
    async def list_artifacts(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> ArtifactsPageResponse:
        """Return one page of approved artifacts for a run.

        Args:
            run_id: Id of the run to list artifacts for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of artifacts.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_artifacts_page(run_id, cursor, limit)

    @staticmethod
    async def get_logs(
        run_id: str,
        cursor: str | None = None,
        limit: int = 100,
        severity: str | None = None,
        task_id: str | None = None,
        execution_id: str | None = None,
    ) -> LogsPageResponse:
        """Return one filtered page of execution logs for a run.

        Args:
            run_id: Id of the run to list logs for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of entries in the page.
            severity: Optional severity filter.
            task_id: Optional task id filter.
            execution_id: Optional execution id filter.

        Returns:
            The requested page of log entries.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_logs_page(
            run_id=run_id,
            cursor=cursor,
            limit=limit,
            severity=severity,
            task_id=task_id,
            execution_id=execution_id,
        )

    @staticmethod
    async def get_task_graph(run_id: str) -> TaskGraphResponse:
        """Return the task dependency graph for a run.

        Args:
            run_id: Id of the run to project.

        Returns:
            Task nodes and dependency edges.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_task_graph(run_id)

    @staticmethod
    async def get_delegation_graph(run_id: str) -> DelegationGraphResponse:
        """Return the agent delegation graph for a run.

        Args:
            run_id: Id of the run to project.

        Returns:
            Agent nodes and delegation edges.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_delegation_graph(run_id)

    @staticmethod
    async def get_events_history(
        run_id: str,
        after_seq: int = 0,
        limit: int = 50,
    ) -> EventsHistoryPageResponse:
        """Return event history for a run after a sequence number.

        Args:
            run_id: Id of the run to read history for.
            after_seq: Return events with a strictly greater sequence.
            limit: Maximum number of events to return.

        Returns:
            The history page and the run's current last sequence.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_events_history(
            run_id=run_id, after_seq=after_seq, limit=limit
        )
