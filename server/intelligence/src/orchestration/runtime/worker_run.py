"""Job execution, workflow graph invocation, and failure handling."""
import asyncio
import contextlib
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from src.contracts.v1 import WorkflowProgress
from src.orchestration.dynamic_workflow import DynamicWorkflowState, build_dynamic_workflow
from src.orchestration.runtime.worker_retry import is_retryable_error
from src.orchestration.static_workflow import StaticWorkflowState

STATIC_TASK_COUNT = 9

logger = logging.getLogger("mensetsu.worker")


class WorkerRunMixin:
    if TYPE_CHECKING:
        def __getattr__(self, name: str) -> Any: ...
    async def execute_job(self, job_data: dict) -> None:
        """Run one queued workflow job under a lease with heartbeat and cancel watch.

        Sets the tenant ledger and lease context, prepares or resumes the run,
        executes the graph, and acknowledges only when the run completes under a
        live lease. Failures are delegated to ``_handle_job_failure``.

        Args:
            job_data: Queue envelope with ``run_id``, ``msg_id``, ``payload``,
                and an optional ``reclaimed`` flag.

        Raises:
            asyncio.CancelledError: Re-raised to preserve external cancellation.
        """
        run_id = job_data["run_id"]
        msg_id = job_data["msg_id"]
        payload = job_data["payload"]
        is_reclaimed = job_data.get("reclaimed", False)

        lease = await self._acquire_job_lease(run_id)
        if lease is None:
            return
        lease_token, ttl_ms = lease

        lost_lease_event = asyncio.Event()
        hb_task = asyncio.create_task(
            self._heartbeat_loop(run_id, msg_id, lease_token, ttl_ms, lost_lease_event)
        )

        try:
            from src.agents.runtime import (
                current_ledger_var,
                current_lost_lease_var,
                llm_config_scope,
            )

            current_ledger_var.set(self.ledger)
            current_lost_lease_var.set(lost_lease_event)

            if not await self._prepare_run(run_id, msg_id, payload, lost_lease_event):
                return

            config = {"configurable": {"thread_id": run_id}}
            existing_checkpoint = await self._saver.aget_tuple(config) if self._saver else None

            if is_reclaimed or existing_checkpoint is not None:
                await self._record_resume(run_id, existing_checkpoint)

            graph, input_val = self._build_workflow(run_id, payload, existing_checkpoint)

            async def invoke_graph():
                """Invoke the compiled graph within the payload's LLM config scope."""
                with llm_config_scope(payload.get("llm_config")):
                    await graph.ainvoke(input_val, config=config)

            graph_task = asyncio.create_task(invoke_graph())
            watch_task = asyncio.create_task(
                self._watch_cancellation(run_id, lost_lease_event)
            )
            try:
                done, _ = await asyncio.wait(
                    {graph_task, watch_task}, return_when=asyncio.FIRST_COMPLETED
                )
            except asyncio.CancelledError:
                graph_task.cancel()
                watch_task.cancel()
                await asyncio.gather(graph_task, watch_task, return_exceptions=True)
                raise

            if watch_task in done:
                reason = watch_task.result()
                graph_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await graph_task
                if reason == "lease_lost":
                    logger.warning(
                        f"Lease was lost during execution of {run_id}. Aborting graph without acknowledging."
                    )
                    return
                await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
                return

            watch_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await watch_task
            await graph_task

            run_obj = await self.ledger.get_workflow_run(run_id)
            if run_obj and run_obj.status == "cancelled":
                await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
                return
            if not run_obj or run_obj.status != "completed":
                raise RuntimeError(
                    f"Workflow execution graph for {run_id} terminated without completing finalize node."
                )
            if lost_lease_event.is_set():
                logger.warning(f"Lease was lost before acknowledging {run_id}. Not acknowledging.")
                return
            await self.queue.ack_job(msg_id)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            await self._handle_job_failure(run_id, msg_id, payload, e, lost_lease_event)
        finally:
            lost_lease_event.set()
            hb_task.cancel()
            await self._release_job_lease(run_id, lease_token)

    async def _prepare_run(
        self, run_id: str, msg_id: str, payload: dict, lost_lease_event: asyncio.Event
    ) -> bool:
        """Validate run state and transition a fresh pending run to running.

        Acknowledges or closes cancelled/terminal runs without executing.

        Args:
            run_id: Workflow run being processed.
            msg_id: Queue message identifier for acknowledgment.
            payload: Job payload with workflow identity and progress fields.
            lost_lease_event: Set when the lease heartbeat fails.

        Returns:
            ``True`` when the graph should execute, ``False`` when the run was
            already terminal or cancellation handling took over.
        """
        run = await self.ledger.get_workflow_run(run_id)
        if run is None:
            logger.info(f"Run {run_id} no longer exists. Acknowledging stale job without executing.")
            await self.queue.ack_job(msg_id)
            return False
        if run and run.status == "cancelled":
            logger.info(f"Run {run_id} is cancelled. Closing open work and acknowledging message.")
            await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
            return False
        if run and run.status in ("completed", "failed"):
            logger.info(f"Run {run_id} is already terminal ({run.status}). Acknowledging message.")
            await self.queue.ack_job(msg_id)
            return False

        if run and run.status == "pending" and not run.started_at:
            wf_type = payload.get("workflow_id", "interview-preparation-hybrid")
            is_static = wf_type == "interview-preparation-static"
            is_hybrid = wf_type == "interview-preparation-hybrid"
            planned = STATIC_TASK_COUNT if is_static else (6 if is_hybrid else 0)
            started = await self.ledger.transition_workflow_run_status(
                run_id,
                "running",
                from_statuses=("pending",),
                updates={
                    "started_at": datetime.now(timezone.utc),
                    "current_phase": "running",
                    "progress": WorkflowProgress(
                        total_tasks=planned,
                        pending=planned,
                        percentage=0,
                        estimate=True,
                        phase_index=0,
                        phase_count=planned or None,
                    ),
                },
            )
            if not started:
                refreshed = await self.ledger.get_workflow_run(run_id)
                if refreshed and refreshed.status == "cancelled":
                    await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
                return False
            await self.ledger.append_event_transactional(
                run_id=run_id,
                event_type="workflow.started",
                payload={
                    "plan_revision": run.plan_revision or 1,
                    "initial_tasks_count": planned,
                },
            )
            await self._set_workspace_progress(payload, "preparing_input", 2)
        return True

    async def _record_resume(self, run_id: str, existing_checkpoint) -> None:
        """Emit execution-resumed and worker-recovered events for a resumed run.

        Args:
            run_id: Workflow run being resumed.
            existing_checkpoint: Checkpoint tuple used to report the resume step.
        """
        from_step = 1
        if existing_checkpoint and existing_checkpoint.metadata:
            from_step = int(existing_checkpoint.metadata.get("step", 1))

        current_tasks = await self.ledger.list_tasks_for_run(run_id)
        non_completed = len([t for t in current_tasks if t.status != "completed"])

        await self.ledger.append_event_transactional(
            run_id=run_id,
            event_type="execution.resumed",
            payload={"thread_id": run_id, "from_step": from_step},
        )
        await self.ledger.append_event_transactional(
            run_id=run_id,
            event_type="worker.recovered",
            payload={
                "worker_id": self.worker_id,
                "run_id": run_id,
                "resumed_tasks_count": max(1, non_completed),
            },
        )

    def _build_workflow(self, run_id: str, payload: dict, existing_checkpoint) -> tuple:
        """Select and compile the workflow graph and build its initial state.

        Args:
            run_id: Workflow run identifier.
            payload: Job payload with workflow ID and state fields.
            existing_checkpoint: Present when resuming, in which case no new
                input state is supplied to the graph.

        Returns:
            A tuple of ``(compiled_graph, initial_state_or_none)``.
        """
        wf_id = payload.get("workflow_id", "interview-preparation-static")
        if wf_id == "interview-preparation-static":
            from src.agents.runtime import current_ledger_var
            from src.orchestration.runtime import worker as worker_module

            current_ledger_var.set(self.ledger)
            graph = worker_module.build_static_workflow(
                checkpointer=self._saver, ledger=self.ledger, db_client=self.ledger.db
            )
            initial_state = StaticWorkflowState(
                run_id=run_id,
                workspace_id=payload["workspace_id"],
                user_id=payload.get("user_id", ""),
                company_name=payload["company_name"],
                role_title=payload["role_title"],
                company_urls=payload.get("company_urls", []),
                resume_text=payload.get("resume_text", ""),
                resume_upload_id=payload.get("resume_upload_id"),
                resume_filename=payload.get("resume_filename"),
                job_description=payload.get("job_description", ""),
                jd_url=payload.get("jd_url"),
                seniority=payload.get("seniority"),
            )
        elif wf_id == "interview-preparation-hybrid":
            from src.orchestration.hybrid_workflow import (
                HybridWorkflowState,
                build_hybrid_workflow,
            )

            graph = build_hybrid_workflow(checkpointer=self._saver, ledger=self.ledger)
            initial_state = HybridWorkflowState(
                run_id=run_id,
                workspace_id=payload["workspace_id"],
                user_id=payload.get("user_id", ""),
                company_name=payload["company_name"],
                role_title=payload["role_title"],
                company_urls=payload.get("company_urls", []),
                resume_text=payload.get("resume_text", ""),
                resume_upload_id=payload.get("resume_upload_id"),
                resume_filename=payload.get("resume_filename"),
                job_description=payload.get("job_description", ""),
                jd_url=payload.get("jd_url"),
                seniority=payload.get("seniority"),
                user_prompt=payload.get("user_prompt"),
                workflow_mode=payload.get("workflow_mode", "hybrid"),
                llm_config=payload.get("llm_config"),
                plan_revision=int(payload.get("plan_revision", 1)),
            )
        else:
            graph = build_dynamic_workflow(checkpointer=self._saver, ledger=self.ledger)
            initial_state = DynamicWorkflowState(
                run_id=run_id,
                workspace_id=payload["workspace_id"],
                user_id=payload.get("user_id", ""),
                company_name=payload["company_name"],
                role_title=payload["role_title"],
                company_urls=payload.get("company_urls", []),
                resume_text=payload.get("resume_text", ""),
                resume_upload_id=payload.get("resume_upload_id"),
                resume_filename=payload.get("resume_filename"),
                job_description=payload.get("job_description", ""),
                jd_url=payload.get("jd_url"),
                seniority=payload.get("seniority"),
            )
        input_val = None if existing_checkpoint is not None else initial_state
        return graph, input_val

    async def _handle_job_failure(
        self,
        run_id: str,
        msg_id: str,
        payload: dict,
        e: Exception,
        lost_lease_event: asyncio.Event,
    ) -> None:
        """Reschedule transient failures or mark the run failed and acknowledge.

        Args:
            run_id: Workflow run that failed.
            msg_id: Queue message identifier.
            payload: Job payload carrying the attempt count.
            e: Exception raised by graph execution.
            lost_lease_event: Set when the worker no longer holds its lease.
        """
        err_str = str(e)
        logger.error(f"Job execution failed for {run_id}: {e}")

        if lost_lease_event.is_set():
            logger.warning(f"Lease was lost during execution of {run_id}. Not acknowledging.")
            return
        run = await self.ledger.get_workflow_run(run_id)
        if run and run.status == "cancelled":
            await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
            return

        exc_name = e.__class__.__name__
        orig_e = getattr(e, "__cause__", None) or e
        is_transient = is_retryable_error(e) or is_retryable_error(orig_e)

        current_attempt = int(payload.get("attempt_count", 1))

        if is_transient and current_attempt < self.max_attempts:
            delay_ms = int(1000 * (2 ** (current_attempt - 1)))
            logger.info(
                f"Transient failure for {run_id} (exc={exc_name}). Attempt {current_attempt}/{self.max_attempts}. Re-scheduling with delay {delay_ms}ms."
            )
            await self.ledger.append_event_transactional(
                run_id=run_id,
                event_type="workflow.retrying",
                payload={
                    "attempt": current_attempt,
                    "next_attempt": current_attempt + 1,
                    "delay_ms": delay_ms,
                    "error_category": exc_name,
                },
            )

            new_payload = dict(payload)
            new_payload["attempt_count"] = current_attempt + 1
            await self.queue.reschedule_job(
                run_id=run_id,
                payload=new_payload,
                msg_id=msg_id,
                delay_ms=delay_ms,
                dedupe_key=f"{self.queue.stream_key}:retry:{run_id}:{current_attempt + 1}",
            )
        else:
            transitioned = True
            if run:
                failed_at = datetime.now(timezone.utc)
                run_updates = {
                    "current_phase": "failed",
                    "error_message": err_str,
                    "completed_at": failed_at,
                }
                if run.started_at:
                    run_updates["duration_ms"] = (
                        failed_at - run.started_at
                    ).total_seconds() * 1000
                transitioned = await self.ledger.transition_workflow_run_status(
                    run_id,
                    "failed",
                    from_statuses=("pending", "running"),
                    updates=run_updates,
                )
                if not transitioned:
                    fresh = await self.ledger.get_workflow_run(run_id)
                    if fresh and fresh.status == "cancelled":
                        await self._close_cancelled_job(run_id, msg_id, lost_lease_event)
                        return
                    logger.warning(
                        f"Run {run_id} is already terminal ({fresh.status if fresh else 'missing'}); not overwriting."
                    )
                    await self.queue.ack_job(msg_id)
                    return
            if transitioned:
                try:
                    await self.ledger.sweep_run_to_terminal(run_id, reason="run failed")
                except Exception as se:
                    logger.error(f"Run-end sweep failed for {run_id}: {se}")
                await self.ledger.append_event_transactional(
                    run_id=run_id,
                    event_type="workflow.failed",
                    payload={"error": err_str, "failed_task_id": None},
                )
                await self._set_workspace_progress(
                    payload, "failed", 0, error_message=err_str
                )
                logger.info(
                    f"Run {run_id} failed; workspace status is only downgraded if it was not already ready."
                )
            await self.queue.ack_job(msg_id)

    async def _set_workspace_progress(
        self, payload: dict, phase: str, percent: int, error_message: str | None = None
    ) -> None:
        """Best-effort workspace progress update, logging rather than raising.

        Args:
            payload: Job payload providing ``workspace_id``; no-op without it.
            phase: Workspace phase name.
            percent: Completion percentage in the range 0-100.
            error_message: Optional failure reason to persist.
        """
        workspace_id = payload.get("workspace_id")
        if not workspace_id:
            return
        from src.generation.progress import update_workspace_progress

        try:
            await update_workspace_progress(
                workspace_id=workspace_id,
                phase=phase,
                percent=percent,
                error_message=error_message,
                db=self.ledger.db,
            )
        except Exception as pe:
            logger.warning(f"Could not update workspace progress for {workspace_id}: {pe}")

    async def _wrapped_execute(self, job_data: dict) -> None:
        """Execute a job and always release the worker concurrency semaphore.

        Args:
            job_data: Queue envelope forwarded to ``execute_job``.
        """
        try:
            await self.execute_job(job_data)
        finally:
            self._semaphore.release()
