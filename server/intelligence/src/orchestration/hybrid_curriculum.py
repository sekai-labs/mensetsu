"""Curriculum and learning-unit generation for the hybrid workflow."""
import asyncio
import logging
import time
from typing import Any

from src.agents.registry import registry
from src.agents.runtime import agent_runtime
from src.agents.runtime_support import (
    AgentRecoveryContext,
    describe_blocked_outcome,
    failure_category_is_blocking,
)
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.batching import run_warmed_batches
from src.orchestration.common.evidence import build_evidence_citations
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
    if not outcome.succeeded:
        return {
            "curriculum": {},
            "failed_task_ids": [task.id],
            "missing_outputs": {"knowledge graph": task.error},
        }
    graph_rec = outcome.execution
    graph_data = outcome.output
    graph_dict = graph_data if isinstance(graph_data, dict) else graph_data.model_dump()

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

    async def generate_unit(
        target: dict[str, Any],
    ) -> tuple[Any | None, dict[str, Any] | None, dict[str, Any] | None]:
        """Generate and validate exactly one learning unit for a target skill.

        Args:
            target: Skill dictionary; ``name`` is used as the unit's skill key.

        Returns:
            A tuple ``(execution, unit, failure)`` where ``failure`` is
            populated only when generation ultimately fails.
        """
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

            async def operation(
                _offset: int, unit_recovery_context: AgentRecoveryContext | None
            ):
                """Execute a single unit-generation attempt and enforce its contract.

                Args:
                    _offset: Unused retry offset required by the recovery helper.
                    unit_recovery_context: Reflection context for this attempt.

                Returns:
                    The agent execution record and the single validated unit.

                Raises:
                    ValueError: If the agent returns a count or skill mismatch.
                """
                execution, result = await agent_runtime.execute_agent_loop(
                    agent_id="curriculum",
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
                return execution, unit

            outcome = await run_with_recovery(
                "curriculum",
                operation,
                max_attempts=2,
                definition=registry.get("curriculum"),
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

    unit_results = await run_warmed_batches(targets, generate_unit)
    learning_units: list[Any] = []
    unit_failures: list[dict[str, Any]] = []
    for execution, unit, failure in unit_results:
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
