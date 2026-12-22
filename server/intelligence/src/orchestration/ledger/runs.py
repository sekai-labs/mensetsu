"""Workflow run persistence and progress tracking."""
import asyncio
import uuid
from typing import Any

from pydantic import TypeAdapter

from src.contracts.v1 import (
    ExecutionEvent,
    RunsPageResponse,
    WorkflowProgress,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration.id_validator import validate_id
from src.orchestration.ledger.base import (
    DYNAMIC_EXPANDABLE_PHASES,
    NON_TERMINAL_RUN_STATUSES,
    PROGRESS_RETRY_ATTEMPTS,
    RUN_STATUSES,
    TERMINAL_RUN_STATUSES,
    WORKFLOW_RUN_ALLOWED_FIELDS,
    FinalRevisionConflict,
    IdempotencyConflict,
    extract_rows,
    retry_on_write_conflict,
)
from src.orchestration.ledger.events import (
    _describe_event,
    _event_severity,
    publish_committed_event,
)


class RunMixin:
    async def create_idempotent_workflow_run(
        self,
        run: WorkflowRun,
        idempotency_record_id: str,
        request_hash: str,
    ) -> tuple[WorkflowRun, bool]:
        """Atomically reserve a scoped request key with its run and creation event."""
        vars_payload = {
            "idempotency_record_id": idempotency_record_id,
            "request_hash": request_hash,
            "run_id": validate_id(run.id, "run_id"),
            "workspace_id": validate_id(run.workspace_id, "workspace_id"),
            "user_id": run.user_id,
            "workflow_id": run.workflow_id,
            "workflow_name": run.workflow_name,
            "type": run.type,
            "status": run.status,
            "current_phase": run.current_phase,
            "plan_revision": run.plan_revision,
            "final_revision_target": run.final_revision_target,
            "final_revisions_used": run.final_revisions_used,
            "progress": run.progress.model_dump(),
            "last_seq": 1,
            "event_id": f"evt_{uuid.uuid4().hex}",
            "event_payload": {
                "workflow_id": run.workflow_id,
                "workspace_id": run.workspace_id,
                "user_id": run.user_id,
                "type": run.type,
            },
        }
        transaction = (
            "BEGIN TRANSACTION;\n"
            "CREATE type::record('run_idempotency', $idempotency_record_id) CONTENT {"
            "request_hash: $request_hash, run_id: type::record('workflow_run', $run_id), "
            "user_id: $user_id, workspace_id: type::record('workspace', $workspace_id), "
            "operation: 'create_run', created_at: time::now()};\n"
            "CREATE type::record('workflow_run', $run_id) CONTENT {"
            "workspace_id: type::record('workspace', $workspace_id), user_id: $user_id, "
            "workflow_id: $workflow_id, workflow_name: $workflow_name, type: $type, "
            "status: $status, current_phase: $current_phase, plan_revision: $plan_revision, "
            "final_revision_target: $final_revision_target, final_revisions_used: $final_revisions_used, "
            "progress: $progress, last_seq: $last_seq, created_at: time::now(), "
            "updated_at: time::now()};\n"
            "CREATE type::record('execution_event', string::concat($run_id, '_1')) CONTENT {"
            "schema_version: '1.0', event_id: $event_id, run_id: type::record('workflow_run', $run_id), "
            "seq: 1, ts: time::now(), type: 'workflow.created', payload: $event_payload};\n"
            "COMMIT TRANSACTION;"
        )
        try:
            await self.db.execute_query(transaction, vars=vars_payload)
        except Exception:
            rows: list[dict[str, Any]] = []
            for attempt in range(5):
                result = await self.db.execute_query(
                    "SELECT * FROM type::record('run_idempotency', $record_id);",
                    vars={"record_id": idempotency_record_id},
                )
                rows = extract_rows(result)
                if rows:
                    break
                await asyncio.sleep(0.01 * (attempt + 1))
            if not rows:
                raise
            record = rows[0]
            if record.get("request_hash") != request_hash:
                raise IdempotencyConflict(
                    "Idempotency-Key was already used with a different request."
                )
            stored_run_id = record.get("run_id")
            if isinstance(stored_run_id, dict):
                stored_run_id = stored_run_id.get("id")
            if isinstance(stored_run_id, str):
                stored_run_id = stored_run_id.split(":", 1)[-1]
            if not isinstance(stored_run_id, str):
                raise RuntimeError("Idempotency reservation has an invalid run reference.")
            for attempt in range(5):
                existing = await self.get_workflow_run(stored_run_id)
                if existing is not None:
                    return existing, False
                await asyncio.sleep(0.01 * (attempt + 1))
            raise RuntimeError("Idempotency reservation has no persisted workflow run.")

        run.last_seq = 1
        event = TypeAdapter(ExecutionEvent).validate_python(
            {
                "event_id": vars_payload["event_id"],
                "run_id": run.id,
                "seq": 1,
                "type": "workflow.created",
                "payload": vars_payload["event_payload"],
            }
        )
        await publish_committed_event(event)
        try:
            await self.append_execution_log(
                run_id=run.id,
                message=_describe_event("workflow.created", vars_payload["event_payload"]),
                severity=_event_severity("workflow.created"),
                component="workflow",
                attributes={"event_type": "workflow.created", "seq": 1},
                seq=1,
            )
        except Exception as log_error:
            from src.orchestration.ledger.base import logger

            logger.warning(f"Failed to write execution log for workflow.created: {log_error}")
        return run, True
    async def create_workflow_run(self, run: WorkflowRun) -> WorkflowRun:
        """Upsert a workflow run record and return the run unchanged.

        Args:
            run: Run to persist; its id and workspace_id must be valid
                identifiers.

        Returns:
            The same ``run`` instance reflecting what was written.
        """
        clean_id = validate_id(run.id, "run_id")
        clean_ws = validate_id(run.workspace_id, "workspace_id")

        set_items = [
            "workspace_id = type::record('workspace', $workspace_id)",
            "user_id = $user_id",
            "workflow_id = $workflow_id",
            "workflow_name = $workflow_name",
            "type = $type",
            "status = $status",
            "current_phase = $current_phase",
            "plan_revision = $plan_revision",
            "final_revision_target = $final_revision_target",
            "final_revisions_used = $final_revisions_used",
            "progress = $progress",
            "last_seq = $last_seq",
            "created_at = time::now()",
            "updated_at = time::now()",
        ]
        if run.error_message:
            set_items.append("error_message = $error_message")

        set_joined = ", ".join(set_items)
        query = "UPSERT type::record('workflow_run', $run_id) SET " + set_joined + ";"
        vars_payload = {
            "run_id": clean_id,
            "workspace_id": clean_ws,
            "user_id": run.user_id,
            "workflow_id": run.workflow_id,
            "workflow_name": run.workflow_name,
            "type": run.type,
            "status": run.status,
            "current_phase": run.current_phase,
            "plan_revision": run.plan_revision,
            "final_revision_target": run.final_revision_target,
            "final_revisions_used": run.final_revisions_used,
            "progress": run.progress.model_dump(),
            "last_seq": run.last_seq,
        }
        if run.error_message:
            vars_payload["error_message"] = run.error_message
        await self.db.execute_query(query, vars=vars_payload)
        return run

    async def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        """Fetch a workflow run by id.

        Args:
            run_id: Id of the run, optionally prefixed with ``workflow_run:``.

        Returns:
            The run with record prefixes stripped, or None when absent.
        """
        clean_id = validate_id(run_id, "run_id")
        query = "SELECT * FROM type::record('workflow_run', $run_id);"
        res = await self.db.execute_query(query, vars={"run_id": clean_id})
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    rows = item["result"]
                    if rows and isinstance(rows, list):
                        row = dict(rows[0])
                        if "workspace_id" in row and isinstance(row["workspace_id"], str):
                            row["workspace_id"] = row["workspace_id"].replace("workspace:", "")
                        if "id" in row and isinstance(row["id"], str):
                            row["id"] = row["id"].replace("workflow_run:", "")
                        return WorkflowRun.model_validate(row)
        return None

    @staticmethod
    def _build_update_assignments(
        clean_updates: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        """Translate run update fields into SurrealQL assignments and vars.

        Only keys in ``WORKFLOW_RUN_ALLOWED_FIELDS`` with non-None values are
        emitted. Timestamps are serialized to ISO strings with first-write-wins
        semantics for ``started_at``; models are dumped to dicts. An
        ``updated_at = time::now()`` assignment is always appended.

        Args:
            clean_updates: Raw update mapping already stripped of immutable
                keys.

        Returns:
            Tuple of the assignment fragments and the matching query variables.
        """
        assignments: list[str] = []
        vars_payload: dict[str, Any] = {}
        for k, v in clean_updates.items():
            if k in WORKFLOW_RUN_ALLOWED_FIELDS and v is not None:
                if k == "started_at":
                    assignments.append("started_at = started_at ?? type::datetime($started_at)")
                    vars_payload[k] = v.isoformat() if hasattr(v, "isoformat") else str(v)
                elif k == "completed_at":
                    assignments.append("completed_at = type::datetime($completed_at)")
                    vars_payload[k] = v.isoformat() if hasattr(v, "isoformat") else str(v)
                else:
                    assignments.append(f"{k} = ${k}")
                    vars_payload[k] = v.model_dump() if hasattr(v, "model_dump") else v
        assignments.append("updated_at = time::now()")
        return assignments, vars_payload

    async def update_workflow_run(self, run_id: str, updates: dict[str, Any]) -> bool:
        """Apply a partial update to a run, protecting terminal states.

        The ``id`` key is ignored. When ``status`` is among the updates, rows
        already in a terminal status are only updated if the new status is the
        same, so an update cannot silently resurrect a finished run.

        Args:
            run_id: Id of the run to update.
            updates: Field values to set; unknown or None fields are dropped.

        Returns:
            True when a row was updated, False when the run was absent or
            blocked by its terminal status.
        """
        clean_id = validate_id(run_id, "run_id")
        clean_updates = dict(updates)
        clean_updates.pop("id", None)

        assignments, vars_payload = self._build_update_assignments(clean_updates)
        vars_payload["run_id"] = clean_id
        query = "UPDATE type::record('workflow_run', $run_id) SET " + ", ".join(assignments)
        if clean_updates.get("status") is not None:
            vars_payload["terminal_statuses"] = sorted(TERMINAL_RUN_STATUSES)
            query += (
                " WHERE status NOT IN $terminal_statuses OR status = $status"
            )
        query += ";"
        return bool(extract_rows(await self.db.execute_query(query, vars=vars_payload)))

    async def transition_workflow_run_status(
        self,
        run_id: str,
        to_status: str,
        *,
        from_statuses: tuple[str, ...] | list[str] | None = None,
        updates: dict[str, Any] | None = None,
    ) -> bool:
        """Transition a run to a new status only from allowed source states.

        Args:
            run_id: Id of the run to transition.
            to_status: Target status; must be a known run status.
            from_statuses: Source statuses the transition may start from;
                defaults to the non-terminal statuses.
            updates: Additional fields to set atomically with the status.

        Returns:
            True when the transition applied, False when the run was not in an
            allowed source status (or no source statuses were allowed).

        Raises:
            ValueError: If ``to_status`` or any source status is unknown.
        """
        if to_status not in RUN_STATUSES:
            raise ValueError(f"Unknown workflow run status '{to_status}'.")
        allowed_from = tuple(from_statuses if from_statuses is not None else NON_TERMINAL_RUN_STATUSES)
        unknown = [status for status in allowed_from if status not in RUN_STATUSES]
        if unknown:
            raise ValueError(f"Unknown source workflow run status: {unknown}.")
        if not allowed_from:
            return False

        clean_id = validate_id(run_id, "run_id")
        clean_updates = dict(updates or {})
        clean_updates.pop("id", None)
        clean_updates["status"] = to_status

        assignments, vars_payload = self._build_update_assignments(clean_updates)
        vars_payload["run_id"] = clean_id
        vars_payload["from_statuses"] = list(allowed_from)
        query = (
            "UPDATE type::record('workflow_run', $run_id) SET "
            + ", ".join(assignments)
            + " WHERE status IN $from_statuses;"
        )
        return bool(extract_rows(await self.db.execute_query(query, vars=vars_payload)))

    async def refresh_run_progress(self, run_id: str) -> WorkflowProgress:
        """Recompute and persist progress from the run's non-superseded tasks.

        Task counts per status are aggregated, with the denominator being the
        larger of the task total and the planned phase count. Dynamic runs in
        an expandable phase report no percentage and an estimate instead.
        Write conflicts are retried.

        Args:
            run_id: Id of the workflow run to refresh.

        Returns:
            The progress that was computed and stored.
        """
        clean_run_id = validate_id(run_id, "run_id")

        async def attempt_refresh() -> WorkflowProgress:
            """Perform one progress aggregation and persist attempt.

            Returns:
                The freshly computed workflow progress.
            """
            res = await self.db.execute_query(
                "SELECT status, count() AS n FROM workflow_task "
                "WHERE run_id = type::record('workflow_run', $run_id) "
                "AND superseded_in_revision = NONE GROUP BY status;",
                vars={"run_id": clean_run_id},
            )
            counts: dict[str, int] = {}
            last = res[-1] if isinstance(res, list) and res else None
            for row in (last.get("result") if isinstance(last, dict) else None) or []:
                if isinstance(row, dict) and row.get("status") in WorkflowProgress.model_fields:
                    counts[row["status"]] = int(row.get("n", 0))
            total = sum(counts.values())
            run = await self.get_workflow_run(clean_run_id)
            planned = (run.progress.phase_count or 0) if run else 0
            denominator = max(total, planned)
            plan_expandable = bool(
                run and run.type == "dynamic" and run.current_phase in DYNAMIC_EXPANDABLE_PHASES
            )
            if plan_expandable:
                percentage = None
            elif denominator:
                percentage = int(counts.get("completed", 0) * 100 / denominator)
            else:
                percentage = 0
            progress = WorkflowProgress(
                total_tasks=denominator,
                percentage=percentage,
                estimate=plan_expandable or total < planned,
                phase_index=counts.get("completed", 0),
                phase_count=planned or None,
                **counts,
            )
            await self.update_workflow_run(clean_run_id, {"progress": progress})
            return progress

        return await retry_on_write_conflict(
            attempt_refresh,
            f"progress refresh for {clean_run_id}",
            attempts=PROGRESS_RETRY_ATTEMPTS,
        )

    async def reserve_final_revision(
        self,
        run_id: str,
        *,
        target_stage: str,
        task_ids: list[str],
    ) -> int:
        """Atomically reserve the run's single final revision for one stage.

        Supersedes the displaced stage/descendant tasks and their approved
        artifacts in the same transaction, then records a deterministic marker
        task so replay resumes the revision instead of reserving a second one.
        Returns the new run plan revision.
        """
        clean_run_id = validate_id(run_id, "run_id")
        if not target_stage:
            raise ValueError("Final revision target stage is required.")
        marker_id = f"task_final_revision_{clean_run_id[:8]}"
        marker = await self.get_task(clean_run_id, marker_id)
        if marker is not None and marker.status == "completed":
            reserved_target = marker.output_data.get("target_stage")
            if reserved_target != target_stage:
                raise FinalRevisionConflict(
                    f"Run {clean_run_id} already reserved its final revision for '{reserved_target}'."
                )
            marker_revision = int(marker.output_data.get("plan_revision") or 0)
            if marker_revision:
                return marker_revision
            run = await self.get_workflow_run(clean_run_id)
            return int(run.plan_revision) if run else 1

        current = await self.get_workflow_run(clean_run_id)
        if current is None or current.status != "running":
            raise RuntimeError(
                f"Run {clean_run_id} is not running; refusing to reserve a final revision."
            )
        if current.final_revisions_used and current.final_revision_target != target_stage:
            raise FinalRevisionConflict(
                f"Run {clean_run_id} already reserved its final revision for "
                f"'{current.final_revision_target}'."
            )

        scoped_ids = [f"{clean_run_id}__{task_id}" for task_id in task_ids]
        transaction = (
            "BEGIN TRANSACTION;\n"
            "LET $reserved = (UPDATE type::record('workflow_run', $run_id) "
            "SET final_revisions_used = 1, "
            "final_revision_target = $target_stage, "
            "plan_revision = (plan_revision ?? 1) + 1, "
            "updated_at = time::now() "
            "WHERE status = 'running' AND (final_revisions_used ?? 0) = 0 RETURN AFTER);\n"
            "UPDATE workflow_task SET superseded_in_revision = $reserved[0].plan_revision "
            "WHERE run_id = type::record('workflow_run', $run_id) "
            "AND superseded_in_revision = NONE "
            "AND array::len($reserved) > 0 "
            "AND record::id(id) IN $scoped_ids;\n"
            "UPDATE artifact SET review_status = 'superseded' "
            "WHERE run_id = type::record('workflow_run', $run_id) "
            "AND task_id IN $task_ids "
            "AND review_status = 'approved' "
            "AND array::len($reserved) > 0;\n"
            "COMMIT TRANSACTION;"
        )
        await retry_on_write_conflict(
            lambda: self.db.execute_query(
                transaction,
                vars={
                    "run_id": clean_run_id,
                    "target_stage": target_stage,
                    "scoped_ids": scoped_ids,
                    "task_ids": list(task_ids),
                },
            ),
            f"final revision reservation for {clean_run_id}",
            attempts=PROGRESS_RETRY_ATTEMPTS,
        )
        refreshed = await self.get_workflow_run(clean_run_id)
        if refreshed is None or refreshed.final_revisions_used < 1:
            raise RuntimeError(
                f"Final revision reservation for {clean_run_id} did not commit."
            )
        if refreshed.final_revision_target != target_stage:
            raise FinalRevisionConflict(
                f"Run {clean_run_id} already reserved its final revision for "
                f"'{refreshed.final_revision_target}'."
            )
        reserved_revision = int(refreshed.plan_revision or 1)
        marker_task = WorkflowTask(
            id=marker_id,
            run_id=clean_run_id,
            task_type="validation",
            name="Final workflow revision reservation",
            assigned_agent="advisor",
            status="completed",
            attempt=1,
            added_in_revision=reserved_revision,
            dependencies=[f"task_final_review_{clean_run_id[:8]}_r0"],
            output_data={
                "target_stage": target_stage,
                "plan_revision": reserved_revision,
                "superseded_task_ids": sorted(task_ids),
            },
        )
        await self.save_task(marker_task)
        return reserved_revision

    async def list_workflow_runs(
        self,
        workspace_id: str | None = None,
        status: str | None = None,
        run_type: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> RunsPageResponse:
        """List workflow runs with optional filters, newest first.

        Args:
            workspace_id: Optional workspace id filter.
            status: Optional exact status filter.
            run_type: Optional run type filter.
            limit: Maximum number of runs to return.
            cursor: Id of the last run of the previous page, or None for the
                first page.

        Returns:
            A page whose ``next_cursor`` is set only when the page was full.
        """
        conditions = []
        vars_payload: dict[str, Any] = {"limit": limit}

        if workspace_id:
            clean_ws = validate_id(workspace_id, "workspace_id")
            conditions.append("workspace_id = type::record('workspace', $workspace_id)")
            vars_payload["workspace_id"] = clean_ws
        if status:
            conditions.append("status = $status")
            vars_payload["status"] = status
        if run_type:
            conditions.append("type = $run_type")
            vars_payload["run_type"] = run_type
        if cursor:
            clean_cur = validate_id(cursor, "cursor")
            conditions.append("id < type::record('workflow_run', $cursor)")
            vars_payload["cursor"] = clean_cur

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        query = (
            "SELECT * FROM workflow_run " + where_clause + " ORDER BY created_at DESC LIMIT $limit;"
        )
        res = await self.db.execute_query(query, vars=vars_payload)
        items: list[WorkflowRun] = []
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        row = dict(r)
                        if "workspace_id" in row and isinstance(row["workspace_id"], str):
                            row["workspace_id"] = row["workspace_id"].replace("workspace:", "")
                        if "id" in row and isinstance(row["id"], str):
                            row["id"] = row["id"].replace("workflow_run:", "")
                        items.append(WorkflowRun.model_validate(row))
        next_cursor = items[-1].id if len(items) == limit else None
        return RunsPageResponse(items=items, next_cursor=next_cursor)
