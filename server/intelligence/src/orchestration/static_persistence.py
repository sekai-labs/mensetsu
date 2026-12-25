"""Persistence and completion finalization nodes for the static workflow."""
import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from src.contracts.v1 import WorkflowTask
from src.evals import validate_run_outputs
from src.generation.persistence import persist_record
from src.orchestration.common.persistence import (
    claim_record,
    company_research_record,
    interview_question_record,
    job_description_record,
    learning_session_records,
    learning_unit_record,
    match_analysis_record,
    resume_record,
    skill_record,
    skill_relation_record,
    source_record,
)
from src.orchestration.common.task_lifecycle import (
    begin_task,
    complete_task,
    fail_task,
)
from src.orchestration.id_validator import validate_id
from src.orchestration.ledger.base import extract_rows
from src.orchestration.static_support import (
    TOTAL_MIN_QUESTIONS,
    StaticNodeSupport,
    StaticWorkflowState,
    stage_task_id,
)

logger = logging.getLogger("mensetsu.orchestration.static_workflow")


def build_persistence_nodes(
    support: StaticNodeSupport, generate_questions_node, resolve_aggregate
):
    """Create the domain-entity persistence and run finalization nodes.

    Args:
        support: Shared ledger, database, and lease collaborators.
        generate_questions_node: Callable used to reach the minimum question count.
        resolve_aggregate: Async aggregate resolver for validation and data.

    Returns:
        The ``persist_outputs_node`` callable.
    """
    ledger = support.ledger
    db = support.db
    check_lease = support.check_lease

    async def persist_outputs_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Persist domain entities once, then finalize the workflow run.

        Args:
            state: Static workflow state with questions and curriculum.

        Returns:
            An empty mapping; side effects live in SurrealDB and the run record.

        Raises:
            Exception: Re-raised after marking the persistence task failed.
        """

        check_lease()
        ws_id = state.workspace_id
        persist_task_id = stage_task_id("task_persist", state.run_id, state)
        existing_persist = await ledger.get_task(state.run_id, persist_task_id)
        if existing_persist is None or existing_persist.status != "completed":
            try:
                await persist_domain_entities(state, persist_task_id)
            except Exception as exc:
                task = await ledger.get_task(state.run_id, persist_task_id)
                if task is not None and task.status == "running":
                    await fail_task(
                        ledger, state.run_id, task, task.attempt, str(exc) or exc.__class__.__name__
                    )
                raise
        await finalize_run(state, ws_id)
        return {}

    async def persist_domain_entities(state: StaticWorkflowState, persist_task_id: str) -> None:
        """Write resume, research, curriculum, and question records to SurrealDB.

        Tops up the question list when it is below ``TOTAL_MIN_QUESTIONS`` and
        raises if the aggregate fails validation.

        Args:
            state: Static workflow state supplying all domain content.
            persist_task_id: Task identifier recorded for the persistence stage.

        Raises:
            RuntimeError: When aggregate output validation fails.
            BaseException: The first failed concurrent question write, if any.
        """
        while len(state.questions) < TOTAL_MIN_QUESTIONS:
            q_res = await generate_questions_node(state)
            state.questions = q_res.get("questions", state.questions)

        ws_id = state.workspace_id
        aggregate = await resolve_aggregate(support, state)
        aggregate.validation.raise_if_invalid(
            context=f"static run {state.run_id} persistence"
        )
        comp_data = aggregate.company
        all_evidence_artifacts = aggregate.evidence_artifacts
        evidence_arts = [a for a in all_evidence_artifacts if a.evidence]
        curr_obj = aggregate.curriculum
        skill_nodes = aggregate.skills
        skill_edges = aggregate.relations

        start_t = time.perf_counter()
        task = WorkflowTask(
            id=persist_task_id,
            run_id=state.run_id,
            task_type="persistence",
            name="Persist Domain Entities to SurrealDB",
            assigned_agent="curriculum",
            dependencies=[stage_task_id("task_qgen", state.run_id, state)],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        await begin_task(ledger, state.run_id, task, task.assigned_agent)

        await persist_record(
            db_client=db,
            table="resume",
            record_id=f"res_{ws_id}",
            fields=resume_record(ws_id, state.resume_text, state.parsed_resume),
        )

        await persist_record(
            db_client=db,
            table="job_description",
            record_id=f"jd_{ws_id}",
            fields=job_description_record(
                ws_id,
                state.role_title,
                state.job_description,
                state.research_results.get("job", {}),
                strict_role_summary=True,
            ),
        )

        source_by_evidence: dict[str, tuple[str, str, str]] = {}
        for ea in evidence_arts:
            src_rec_id, src_fields = source_record(ws_id, ea)
            await persist_record(
                db_client=db,
                table="source",
                record_id=src_rec_id,
                fields=src_fields,
            )
            source_by_evidence[ea.id] = (src_rec_id, ea.evidence.source_url, ea.evidence.snippet)

        if comp_data is not None:
            await persist_record(
                db_client=db,
                table="company_research",
                record_id=f"res_{ws_id}",
                fields=company_research_record(ws_id, state.company_name, comp_data),
            )

        company_claims = comp_data["claims"] if comp_data is not None else []
        for idx, claim in enumerate(company_claims):
            c_dict = claim if isinstance(claim, dict) else claim.model_dump()
            linked = [
                source_by_evidence[eid]
                for eid in c_dict["evidence_ids"]
                if eid in source_by_evidence
            ]
            if not linked:
                continue
            claim_id, claim_fields = claim_record(
                ws_id, state.run_id, idx, c_dict, linked[0]
            )
            await persist_record(
                db_client=db,
                table="claim",
                record_id=claim_id,
                fields=claim_fields,
            )

        match_obj = state.match_analysis or {}
        await persist_record(
            db_client=db,
            table="match_analysis",
            record_id=f"match_{ws_id}",
            fields=match_analysis_record(ws_id, match_obj),
        )

        if not skill_nodes:
            logger.error(
                f"Persist outputs for {state.run_id}: curr_obj has no skills! curr_obj keys: {list(curr_obj.keys())}, state.curriculum: {bool(state.curriculum)}"
            )
        for s in skill_nodes:
            skill_id, skill_fields = skill_record(ws_id, s)
            await persist_record(
                db_client=db,
                table="skill",
                record_id=skill_id,
                fields=skill_fields,
            )
        for e in skill_edges:
            relation_id, relation_fields = skill_relation_record(ws_id, e)
            await persist_record(
                db_client=db,
                table="skill_relation",
                record_id=relation_id,
                fields=relation_fields,
            )

        learning_units = curr_obj.get("learning_units", [])
        for idx, lu in enumerate(learning_units):
            unit_id, unit_fields = learning_unit_record(ws_id, idx, lu)
            await persist_record(
                db_client=db,
                table="learning_unit",
                record_id=unit_id,
                fields=unit_fields,
            )
            for ses_id, ses_fields in learning_session_records(ws_id, unit_id, lu):
                await persist_record(
                    db_client=db,
                    table="learning_session",
                    record_id=ses_id,
                    fields=ses_fields,
                )

        write_slots = asyncio.Semaphore(8)

        async def persist_question(index: int, question: dict[str, Any]) -> None:
            """Persist one interview question under the shared write semaphore.

            Args:
                index: Zero-based question position used for the record ID.
                question: Question payload to persist.

            Raises:
                Exception: Propagated from the underlying persistence call.
            """
            question_id, question_fields = interview_question_record(
                ws_id, index, question, include_id_field=True
            )
            async with write_slots:
                await persist_record(
                    db_client=db,
                    table="interview_question",
                    record_id=question_id,
                    fields=question_fields,
                )

        write_results = await asyncio.gather(
            *(persist_question(index, question) for index, question in enumerate(state.questions)),
            return_exceptions=True,
        )
        for result in write_results:
            if isinstance(result, BaseException):
                raise result

        dur = (time.perf_counter() - start_t) * 1000
        await complete_task(
            ledger,
            state.run_id,
            task,
            None,
            dur,
            "All domain entities persisted to SurrealDB.",
        )

    async def finalize_run(state: StaticWorkflowState, ws_id: str) -> None:
        """Verify persisted counts and transition the run to completed.

        Skips finalization for cancelled or no-longer-active runs and reports
        degraded reasons for missing research.

        Args:
            state: Static workflow state with final outputs.
            ws_id: Workspace identifier used for persistence queries.

        Raises:
            ValueError: When persisted skill, relation, unit, or question counts
                fall below their minimums.
            RuntimeError: When final output validation reports failures.
        """
        persisted_skills = await db.execute_query(
            "SELECT * FROM skill WHERE workspace_id = type::record('workspace', $ws);",
            vars={"ws": ws_id},
        )
        persisted_skill_count = len(extract_rows(persisted_skills))

        persisted_relations = await db.execute_query(
            "SELECT * FROM skill_relation WHERE workspace_id = type::record('workspace', $ws);",
            vars={"ws": ws_id},
        )
        persisted_rel_count = len(extract_rows(persisted_relations))

        persisted_units = await db.execute_query(
            "SELECT * FROM learning_unit WHERE workspace_id = type::record('workspace', $ws);",
            vars={"ws": ws_id},
        )
        persisted_unit_count = len(extract_rows(persisted_units))

        persisted_qs = await db.execute_query(
            "SELECT * FROM interview_question WHERE workspace_id = type::record('workspace', $ws);",
            vars={"ws": ws_id},
        )
        persisted_q_count = len(extract_rows(persisted_qs))

        if persisted_skill_count < 12:
            raise ValueError(
                f"Curriculum persistence check failed: expected >= 12 skills, got {persisted_skill_count}"
            )
        if persisted_rel_count < 10:
            raise ValueError(
                f"Curriculum persistence check failed: expected >= 10 relations, got {persisted_rel_count}"
            )
        if persisted_unit_count < 6:
            raise ValueError(
                f"Curriculum persistence check failed: expected >= 6 learning units, got {persisted_unit_count}"
            )
        if persisted_q_count < 15:
            raise ValueError(
                f"Question book persistence check failed: expected >= 15 questions, got {persisted_q_count}"
            )

        clean_run_id = validate_id(state.run_id, "run_id")
        run_record = await ledger.get_workflow_run(clean_run_id)
        if run_record is not None and run_record.status == "cancelled":
            logger.info(
                f"Run {clean_run_id} was cancelled before finalization; skipping completion."
            )
            return
        final_artifacts = await ledger.list_artifacts_for_run(state.run_id)
        final_evidence_artifacts = [a for a in final_artifacts if a.type == "evidence"]
        final_curriculum = state.curriculum or {}
        if not final_curriculum.get("skills"):
            c_art = next(
                (
                    a
                    for a in final_artifacts
                    if (a.task_id or "").startswith(f"task_curriculum_{state.run_id[:8]}")
                    or (a.type == "research_report" and "curriculum" in a.title.lower())
                ),
                None,
            )
            if c_art and isinstance(c_art.content, dict):
                final_curriculum = c_art.content
        validate_run_outputs(
            company=state.research_results.get("company"),
            evidence_artifacts=final_evidence_artifacts,
            questions=state.questions,
            skills=final_curriculum.get("skills", []),
            relations=final_curriculum.get("relations", []),
            missing_research=state.missing_research,
        ).raise_if_invalid(context=f"static run {clean_run_id} finalization")
        progress = await ledger.refresh_run_progress(clean_run_id)
        now_completed_at = datetime.now(timezone.utc)
        started_at = run_record.started_at if run_record else None
        calculated_duration_ms = (
            (now_completed_at - started_at).total_seconds() * 1000 if started_at else 0.0
        )

        degraded_reasons = [
            f"{area} research unavailable: {reason}" if reason else f"{area} research unavailable"
            for area, reason in sorted(state.missing_research.items())
        ]
        completed = await ledger.transition_workflow_run_status(
            clean_run_id,
            "completed",
            from_statuses=("pending", "running"),
            updates={
                "current_phase": "completed",
                "completed_at": now_completed_at,
                "duration_ms": calculated_duration_ms,
                "progress": progress.model_copy(update={"percentage": 100, "estimate": False}),
                "degraded": bool(degraded_reasons),
                "degraded_reasons": degraded_reasons,
            },
        )
        if not completed:
            logger.info(
                f"Run {clean_run_id} is no longer active; skipping completion finalization."
            )
            return
        await ledger.sweep_run_to_terminal(clean_run_id, reason="run completed")

        from src.generation.progress import update_workspace_progress

        try:
            await update_workspace_progress(workspace_id=ws_id, phase="ready", percent=100, db=db)
        except Exception as pe:
            logger.warning(f"Could not update workspace progress: {pe}")

        total_tasks_count = progress.total_tasks

        artifacts_list = await ledger.list_artifacts_for_run(state.run_id)
        await ledger.append_event_transactional(
            run_id=state.run_id,
            event_type="workflow.completed",
            payload={
                "duration_ms": calculated_duration_ms,
                "total_tasks": total_tasks_count,
                "artifacts_count": len(artifacts_list),
                "degraded": bool(degraded_reasons),
                "degraded_reasons": degraded_reasons,
            },
        )

    return persist_outputs_node
