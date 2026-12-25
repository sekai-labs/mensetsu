"""Curriculum and learning-unit generation for the hybrid workflow."""
import asyncio
import logging
import time
from typing import Any

from src.agents.agent_tools.youtube_tools import search_youtube_videos
from src.agents.registry import registry
from src.agents.runtime import agent_runtime
from src.agents.runtime_support import (
    AgentRecoveryContext,
    describe_blocked_outcome,
    failure_category_is_blocking,
)
from src.contracts.v1 import WorkflowTask
from src.generation.persistence import persist_record
from src.orchestration.common.batching import run_warmed_batches
from src.orchestration.common.evidence import build_evidence_citations
from src.orchestration.common.persistence import learning_session_records, learning_unit_record
from src.orchestration.common.retry import run_with_recovery
from src.orchestration.common.task_events import (
    emit_task_blocked,
    emit_task_completed,
    emit_task_failed,
)
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.hybrid_support import (
    CURRICULUM_MIN_UNITS,
    CURRICULUM_UNIT_CONCURRENCY,
    HybridWorkflowState,
    check_lease,
    hybrid_stage_task_id,
)
from src.orchestration.ledger import SurrealLedgerRepository
from src.orchestration.ledger.base import extract_rows

logger = logging.getLogger("mensetsu.orchestration.hybrid_workflow")


async def execute_curriculum_node(
    state: HybridWorkflowState, ledger: SurrealLedgerRepository, set_run_phase=None
) -> dict[str, Any]:
    """Build the knowledge graph and one learning unit per prioritized skill.

    Persists a single ``curriculum`` stage task and merges graph and unit
    outputs into the workflow state. Stops early with failure metadata when
    fewer than ``CURRICULUM_MIN_UNITS`` units can be generated.

    Args:
        state: Current hybrid workflow state with research and match results.
        ledger: Persistence gateway for tasks, artifacts, and events.
        set_run_phase: Optional callback receiving ``(run_id, phase, percent)``.

    Returns:
        State updates containing ``curriculum`` and either completed or failed
        task identifiers plus missing-output reasons.

    Raises:
        RuntimeError: Propagated from lease checks when the worker lease is lost.
    """
    check_lease()
    if set_run_phase:
        await set_run_phase(state.run_id, "constructing_knowledge_graph", 75)
    start_t = time.perf_counter()

    task_id = hybrid_stage_task_id(
        f"task_curriculum_{state.run_id[:8]}", state.final_revision
    )
    task = WorkflowTask(
        id=task_id,
        run_id=state.run_id,
        task_type="curriculum",
        name="Construct Knowledge Graph & Curriculum",
        assigned_agent="curriculum",
        dependencies=[
            hybrid_stage_task_id(
                f"task_synthesize_{state.run_id[:8]}", state.final_revision
            )
        ],
        added_in_revision=state.revision_plan_revision,
        status="running",
    )
    match_gaps = (state.match_analysis or {}).get("gaps", [])
    job = state.research_results.get("job", {}) or {}
    tech = state.research_results.get("tech", {}) or {}
    all_artifacts = await ledger.list_artifacts_for_run(state.run_id)
    evidence_items = build_evidence_citations(
        all_artifacts,
        limit=10,
        require_evidence=True,
        prefer_evidence_title=True,
    )
    curriculum_input = {
        "target_company": state.company_name,
        "target_role": state.role_title,
        "identified_gaps": match_gaps[:5],
        "job_skills": [
            item.get("skill", "") for item in job.get("requirements", []) if isinstance(item, dict)
        ][:8],
        "architecture_topics": [
            item.get("name", "")
            for item in tech.get("topics", [])
            if isinstance(item, dict) and item.get("name")
        ][:6],
        "evidence_citations": evidence_items,
        "user_prompt": state.user_prompt or "",
    }
    if state.final_revision > 0 and state.revision_recovery_strategy:
        curriculum_input["review_recovery_strategy"] = state.revision_recovery_strategy
    await ledger.append_event_transactional(
        run_id=state.run_id,
        event_type="agent.activity",
        task_id=task.id,
        execution_id=task.id,
        payload={
            "execution_id": task.id,
            "activity_type": "curriculum_graph",
            "description": f"Building the prerequisite graph for {state.role_title}.",
        },
    )

    async def execute_graph(
        attempt: int, recovery_context: AgentRecoveryContext | None
    ):
        """Run the curriculum agent's knowledge-graph stage attempt.

        Args:
            attempt: One-based attempt number supplied by the task runner.
            recovery_context: Reflection context from a prior failed attempt.

        Returns:
            The agent execution record and structured graph output.
        """
        return await agent_runtime.execute_agent_loop(
            agent_id="curriculum",
            objective="Construct the knowledge graph of skills and prerequisite relations",
            task_id=task.id,
            run_id=state.run_id,
            input_data={**curriculum_input, "curriculum_stage": "graph"},
            recovery_context=recovery_context,
        )

    outcome = await run_task_attempts(
        ledger=ledger,
        run_id=state.run_id,
        task=task,
        agent_id="curriculum",
        execute=execute_graph,
        max_attempts=2,
        emit_retry_mode=True,
        log_label=f"Knowledge graph task {task.id}",
    )
    if not outcome.succeeded or outcome.execution is None or outcome.output is None:
        return {
            "curriculum": {},
            "failed_task_ids": [task.id],
            "missing_outputs": {"knowledge graph": task.error},
        }
    graph_rec = outcome.execution
    graph_data = outcome.output
    graph_dict = (
        graph_data
        if isinstance(graph_data, dict)
        else (graph_data.model_dump() if hasattr(graph_data, "model_dump") else {})
    )

    task.execution_ids.append(graph_rec.id)
    skills = graph_dict.get("skills", [])
    skill_names = [skill.get("name", "") for skill in skills if isinstance(skill, dict)]
    targets = [
        skill
        for skill in skills
        if isinstance(skill, dict) and skill.get("candidate_status") != "verified"
    ]
    if len(targets) < CURRICULUM_MIN_UNITS:
        targets.extend(skill for skill in skills if skill not in targets)
    targets = targets[:CURRICULUM_MIN_UNITS]
    if set_run_phase:
        await set_run_phase(state.run_id, "generating_lessons", 80)

    await ledger.append_event_transactional(
        run_id=state.run_id,
        event_type="agent.activity",
        task_id=task.id,
        execution_id=task.id,
        payload={
            "execution_id": task.id,
            "activity_type": "curriculum_units",
            "description": (
                f"Generating one evidence-grounded lesson for each of "
                f"{len(targets)} prioritized skills."
            ),
        },
    )
    semaphore = asyncio.Semaphore(CURRICULUM_UNIT_CONCURRENCY)
    session_semaphore = asyncio.Semaphore(4)

    # Idempotent checkpoint lookup: reuse units/sessions already persisted in SurrealDB.
    existing_units_by_skill: dict[str, dict[str, Any]] = {}
    existing_sessions_by_unit: dict[str, list[dict[str, Any]]] = {}
    try:
        lu_res = await ledger.db.execute_query(
            "SELECT *, <string>id AS raw_id FROM learning_unit "
            "WHERE workspace_id = type::record('workspace', $ws);",
            vars={"ws": state.workspace_id},
        )
        for row in extract_rows(lu_res):
            sk = str(row.get("skill") or "").strip().lower()
            if sk:
                existing_units_by_skill[sk] = row
        ls_res = await ledger.db.execute_query(
            "SELECT *, <string>id AS raw_id FROM learning_session "
            "WHERE workspace_id = type::record('workspace', $ws) ORDER BY created_at ASC;",
            vars={"ws": state.workspace_id},
        )
        for row in extract_rows(ls_res):
            lu_ref = str(row.get("learning_unit_id") or "").replace("learning_unit:", "").strip("`")
            if lu_ref:
                existing_sessions_by_unit.setdefault(lu_ref, []).append(row)
    except Exception as exc:
        logger.warning("Checkpoint lookup failed (continuing fresh): %s", exc)

    indexed_targets = [(idx, target) for idx, target in enumerate(targets)]

    async def generate_unit(
        indexed_target: tuple[int, dict[str, Any]],
    ) -> tuple[Any | None, dict[str, Any] | None, dict[str, Any] | None]:
        """Generate (or resume) one learning unit + parallel Guided Sessions."""
        unit_idx, target = indexed_target
        target_key = str(target.get("name") or "").strip().lower()
        existing_row = existing_units_by_skill.get(target_key)
        if existing_row:
            raw_lu_id = str(existing_row.get("raw_id") or "").replace("learning_unit:", "").strip("`")
            existing_ses = existing_sessions_by_unit.get(raw_lu_id, [])
            if existing_ses or (existing_row.get("chapters") or []):
                logger.info(
                    "Reusing persisted learning_unit %s for skill %s (%d sessions)",
                    raw_lu_id,
                    target["name"],
                    len(existing_ses),
                )
                if existing_ses:
                    reused_sessions = [
                        {
                            "session_id": s.get("session_key") or f"ses_{i + 1}",
                            "title": s.get("title", ""),
                            "estimated_minutes": s.get("estimated_minutes", 15),
                            "focus_area": s.get("focus_area", ""),
                            "content_markdown": s.get("content_markdown", ""),
                        }
                        for i, s in enumerate(existing_ses)
                    ]
                else:
                    reused_sessions = [
                        {
                            "session_id": ch.get("session_id") or ch.get("id") or f"ses_{i + 1}",
                            "title": ch.get("title", ""),
                            "estimated_minutes": ch.get("estimated_minutes", 15),
                            "focus_area": ch.get("focus_area") or ch.get("summary") or "",
                            "content_markdown": ch.get("content_markdown") or ch.get("content") or "",
                        }
                        for i, ch in enumerate(existing_row.get("chapters") or [])
                        if isinstance(ch, dict)
                    ]
                reused_unit = {
                    "skill": existing_row.get("skill", target["name"]),
                    "title": existing_row.get("title", target["name"]),
                    "prerequisites": existing_row.get("prerequisites") or [],
                    "estimated_minutes": existing_row.get("estimated_minutes", 60),
                    "summary": existing_row.get("summary", ""),
                    "lesson_notes": existing_row.get("lesson_notes") or "",
                    "depth_tier": existing_row.get("depth_tier") or "standard",
                    "deep_dive_markdown": existing_row.get("content_markdown") or "",
                    "sessions": reused_sessions,
                    "video_resources": existing_row.get("video_resources") or [],
                    "video_url": existing_row.get("video_url"),
                    "video_title": existing_row.get("video_title"),
                    "evidence_ids": ["checkpoint_resumed"],
                }
                return None, reused_unit, None

        cand_status = str(target.get("candidate_status") or "unverified").lower()
        if cand_status == "verified":
            depth_tier = "refresher"
        elif cand_status in {"gap", "missing"}:
            depth_tier = "deep_dive"
        else:
            depth_tier = "standard"

        objective = f"Write one prerequisite-aware learning unit for {target['name']}."
        unit_input = {
            **curriculum_input,
            "curriculum_stage": "units",
            "target_skills": [target],
            "candidate_status": cand_status,
            "depth_tier": depth_tier,
            "knowledge_graph_skills": skill_names,
        }
        async with semaphore:

            async def write_single_session(outline: dict[str, Any], unit_data: dict[str, Any]) -> dict[str, Any]:
                ses_id = str(outline.get("session_id") or "ses_1")
                ses_title = str(outline.get("title") or "Session")
                ses_input = {
                    "target_company": state.company_name,
                    "target_role": state.role_title,
                    "target_skill": target["name"],
                    "lesson_title": unit_data.get("title", ""),
                    "lesson_summary": unit_data.get("summary", ""),
                    "depth_tier": depth_tier,
                    "session_outline": outline,
                }
                async with session_semaphore:
                    _ses_exec, ses_raw = await agent_runtime.execute_agent_loop(
                        agent_id="session-writer",
                        objective=f"Author Guided Session '{ses_title}' ({ses_id}) for {target['name']}.",
                        task_id=task.id,
                        run_id=state.run_id,
                        input_data=ses_input,
                        skip_advisor=True,
                    )
                    ses_dict = ses_raw if isinstance(ses_raw, dict) else ses_raw.model_dump()
                    return {
                        "session_id": ses_dict.get("session_id") or ses_id,
                        "title": ses_dict.get("title") or ses_title,
                        "estimated_minutes": int(ses_dict.get("estimated_minutes") or outline.get("estimated_minutes") or 20),
                        "focus_area": ses_dict.get("focus_area") or outline.get("focus_area") or "",
                        "content_markdown": ses_dict.get("content_markdown") or "",
                    }

            async def operation(
                _offset: int, unit_recovery_context: AgentRecoveryContext | None
            ):
                """Execute a single unit-generation attempt and fan out session-writer."""
                execution, result = await agent_runtime.execute_agent_loop(
                    agent_id="lesson-writer",
                    objective=objective,
                    task_id=task.id,
                    run_id=state.run_id,
                    input_data=unit_input,
                    recovery_context=unit_recovery_context,
                    skip_advisor=True,
                )
                result_dict = result if isinstance(result, dict) else result.model_dump()
                units = result_dict.get("learning_units", [])
                if len(units) != 1:
                    raise ValueError(
                        f"Expected one learning unit for {target['name']}, got {len(units)}"
                    )
                unit = units[0] if isinstance(units[0], dict) else units[0].model_dump()
                if unit.get("skill") != target["name"]:
                    raise ValueError(
                        f"Generated learning unit for {unit.get('skill')!r}; "
                        f"expected {target['name']!r}"
                    )
                unit.setdefault("depth_tier", depth_tier)

                # Tier 3: warm prefix cache on session 1, then fan out remaining sessions
                outlines = unit.get("session_outlines") or []
                max_sessions = 2 if depth_tier == "refresher" else (4 if depth_tier == "deep_dive" else 3)
                if outlines and not unit.get("sessions"):
                    authored_sessions = await run_warmed_batches(
                        outlines[:max_sessions],
                        lambda o: write_single_session(
                            o if isinstance(o, dict) else o.model_dump(),
                            unit,
                        ),
                        return_exceptions=True,
                    )
                    valid_sessions: list[dict[str, Any]] = []
                    for ses_item in authored_sessions:
                        if isinstance(ses_item, BaseException):
                            logger.warning(
                                "Session writer failed for %s: %s",
                                target["name"],
                                ses_item,
                            )
                            continue
                        if isinstance(ses_item, dict):
                            valid_sessions.append(ses_item)
                    unit["sessions"] = valid_sessions

                if not unit.get("video_resources"):
                    videos = await search_youtube_videos(
                        f"{target['name']} {unit.get('title', '')} engineering deep dive",
                        limit=3,
                    )
                    if videos:
                        unit["video_resources"] = videos
                        unit["video_url"] = videos[0]["url"]
                        unit["video_title"] = videos[0]["title"]

                # Immediate SurrealDB checkpoint so completed units survive partial failures
                unit["_unit_idx"] = unit_idx
                lu_id, lu_fields = learning_unit_record(state.workspace_id, unit_idx, unit)
                await persist_record(ledger.db, "learning_unit", lu_id, lu_fields)
                for ses_id, ses_fields in learning_session_records(state.workspace_id, lu_id, unit):
                    await persist_record(ledger.db, "learning_session", ses_id, ses_fields)

                return execution, unit

            outcome = await run_with_recovery(
                "lesson-writer",
                operation,
                max_attempts=2,
                definition=registry.get("lesson-writer"),
            )
            if outcome.succeeded:
                execution, unit = outcome.value  # type: ignore[misc]
                return execution, unit, None
            assert outcome.error is not None
            failure = describe_blocked_outcome(
                "curriculum",
                outcome.error,
                attempts=outcome.attempts,
                definition=registry.get("curriculum"),
                last_strategy=outcome.last_strategy,
            )
            failure["target_skill"] = target["name"]
            logger.warning(
                f"Learning unit generation for {target['name']} failed "
                f"({failure['category']}): {failure['reason']}"
            )
            return None, None, failure

    unit_results = await run_warmed_batches(indexed_targets, generate_unit)
    learning_units: list[Any] = []
    unit_failures: list[dict[str, Any]] = []
    for item in unit_results:
        if isinstance(item, BaseException):
            continue
        execution, unit, failure = item
        if execution is not None:
            task.execution_ids.append(execution.id)
        if unit is not None:
            learning_units.append(unit)
        if failure is not None:
            unit_failures.append(failure)

    curriculum = {
        "skills": skills,
        "relations": graph_dict.get("relations", []),
        "learning_units": learning_units,
        "summary": graph_dict.get("summary", ""),
    }
    complete = len(learning_units) >= CURRICULUM_MIN_UNITS
    task.output_data = {"curriculum": curriculum}
    if not complete:
        failure_text = "; ".join(
            f"{failure['target_skill']}: {failure['reason']}"
            for failure in unit_failures[:6]
        )
        task.error = (
            f"Generated {len(learning_units)} of {CURRICULUM_MIN_UNITS} "
            f"required learning units."
            + (f" {failure_text}" if failure_text else "")
        )
    duration_ms = (time.perf_counter() - start_t) * 1000
    if complete:
        task.status = "completed"
        await ledger.save_task(task)
        await emit_task_completed(
            ledger,
            state.run_id,
            task.id,
            duration_ms,
            f"{graph_dict.get('summary', '')} Generated "
            f"{len(learning_units)} prerequisite-ordered learning units.",
        )
        return {"curriculum": curriculum, "completed_task_ids": [task.id]}

    blocked_failures = [
        failure
        for failure in unit_failures
        if failure_category_is_blocking(failure.get("category", "unknown"))
    ]
    if blocked_failures:
        primary = blocked_failures[0]
        blocked = {
            "agent_id": "curriculum",
            "attempts": task.attempt,
            "category": primary["category"],
            "reason": task.error or primary["reason"],
            "unit_failures": unit_failures,
        }
        task.status = "blocked"
        task.output_data["blocked"] = blocked
        await ledger.save_task(task)
        await emit_task_blocked(ledger, state.run_id, task.id, blocked, task.attempt)
        return {
            "curriculum": curriculum,
            "failed_task_ids": [task.id],
            "missing_outputs": {"learning plan": task.error or primary["reason"]},
        }

    task.status = "failed"
    task.output_data["failure"] = {"unit_failures": unit_failures}
    await ledger.save_task(task)
    await emit_task_failed(
        ledger,
        state.run_id,
        task.id,
        task.attempt,
        task.error or "incomplete learning plan",
    )
    return {
        "curriculum": curriculum,
        "failed_task_ids": [task.id],
        "missing_outputs": {"learning plan": task.error or "incomplete learning plan"},
    }
