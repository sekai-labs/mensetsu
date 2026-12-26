"""Curriculum and knowledge-graph node for the static workflow."""
import logging
import time
from typing import Any

from src.agents.runtime import agent_runtime
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.batching import run_warmed_batches
from src.orchestration.common.evidence import build_evidence_citations
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.static_support import (
    CURRICULUM_MIN_UNITS,
    CURRICULUM_UNIT_BATCH_SIZE,
    StaticNodeSupport,
    StaticWorkflowState,
    stage_task_id,
    with_revision_guidance,
)

logger = logging.getLogger("mensetsu.orchestration.static_workflow")


def build_curriculum_nodes(support: StaticNodeSupport):
    """Create the static curriculum knowledge-graph and learning-unit node.

    Args:
        support: Shared ledger, database, and phase collaborators.

    Returns:
        The ``curriculum_node`` callable for the static workflow graph.
    """
    ledger = support.ledger
    check_lease = support.check_lease
    set_phase = support.set_phase

    async def curriculum_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Build or restore the skill graph and prerequisite-ordered units.

        Reuses a completed curriculum task when present; otherwise generates
        the graph and unit batches and records the stage task.

        Args:
            state: Static workflow state with research and match results.

        Returns:
            ``{"curriculum": ...}`` with skills, relations, units, and summary.

        Raises:
            RuntimeError: When task attempts fail before producing a curriculum.
        """

        check_lease()
        task_id = stage_task_id("task_curriculum", state.run_id, state)
        tasks = await ledger.list_tasks_for_run(state.run_id)
        matching_task = next((t for t in tasks if t.id == task_id), None)
        if matching_task and matching_task.status == "completed":
            curr_existing = state.curriculum
            if not curr_existing:
                arts = await ledger.list_artifacts_for_run(state.run_id)
                task_art = next(
                    (
                        a
                        for a in arts
                        if a.task_id == task_id
                        or (
                            a.type == "research_report"
                            and a.agent_execution_id
                            and "curriculum" in a.title.lower()
                        )
                    ),
                    None,
                )
                if task_art:
                    curr_existing = task_art.content
            return {"curriculum": curr_existing or {}}

        await set_phase(state, "constructing_knowledge_graph", 60)
        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="curriculum",
            name="Construct Knowledge Graph & Curriculum",
            assigned_agent="curriculum",
            dependencies=[stage_task_id("task_synth", state.run_id, state)],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        match_gaps = (state.match_analysis or {}).get("gaps", [])
        job_skills = [
            r.get("skill")
            for r in (state.research_results.get("job", {}) or {}).get("requirements", [])
            if isinstance(r, dict)
        ]
        tech_topics = [
            t.get("name")
            for t in (state.research_results.get("tech", {}) or {}).get("topics", [])
            if isinstance(t, dict)
        ]

        all_artifacts = await ledger.list_artifacts_for_run(state.run_id)
        evidence_items = build_evidence_citations(all_artifacts)

        curriculum_input = with_revision_guidance({
            "target_company": state.company_name,
            "target_role": state.role_title,
            "identified_gaps": match_gaps[:5],
            "job_skills": job_skills[:8],
            "architecture_topics": tech_topics[:6],
            "evidence_citations": evidence_items,
        }, state)

        async def generate_unit_batch(
            skill_batch: list[dict[str, Any]],
            all_skill_names: list[str],
            recovery_context: AgentRecoveryContext | None = None,
        ) -> tuple[Any, list[dict[str, Any]]]:
            """Generate learning units for a subset of prioritized skills.

            Args:
                skill_batch: Skills assigned to this batch.
                all_skill_names: Full skill list used for prerequisite context.
                recovery_context: Optional reflection context for retries.

            Returns:
                The execution record and the batch's learning-unit dictionaries.
            """
            target_names = [s["name"] for s in skill_batch]
            rec, data = await agent_runtime.execute_agent_loop(
                agent_id="curriculum",
                objective=f"Write one prerequisite-aware learning unit for each of: {', '.join(target_names)}",
                task_id=task.id,
                run_id=state.run_id,
                input_data={
                    **curriculum_input,
                    "curriculum_stage": "units",
                    "target_skills": skill_batch,
                    "required_units": len(skill_batch),
                    "knowledge_graph_skills": all_skill_names,
                },
                recovery_context=recovery_context,
            )
            batch_dict = (
                data
                if isinstance(data, dict)
                else (data.model_dump() if hasattr(data, "model_dump") else {})
            )
            units = batch_dict.get("learning_units", [])
            if len(units) != len(skill_batch):
                raise ValueError(
                    f"Expected {len(skill_batch)} learning unit(s) for {', '.join(target_names)}, "
                    f"got {len(units)}"
                )
            return rec, units

        async def execute_curriculum(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Generate the knowledge graph then fan out unit batches.

            Args:
                attempt: One-based task attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                Execution records and the combined curriculum mapping, including
                a temporary ``_batch_count`` used for completion messaging.
            """
            graph_rec, graph_data = await agent_runtime.execute_agent_loop(
                agent_id="curriculum",
                objective="Construct the knowledge graph of skills and prerequisite relations",
                task_id=task.id,
                run_id=state.run_id,
                input_data={**curriculum_input, "curriculum_stage": "graph"},
                recovery_context=recovery_context,
            )
            graph_dict = graph_data if isinstance(graph_data, dict) else graph_data.model_dump()
            skills = graph_dict.get("skills", [])
            skill_names = [s.get("name", "") for s in skills if isinstance(s, dict)]
            unit_targets = [
                s
                for s in skills
                if isinstance(s, dict) and s.get("candidate_status") != "verified"
            ]
            if len(unit_targets) < CURRICULUM_MIN_UNITS:
                unit_targets += [
                    s for s in skills if isinstance(s, dict) and s not in unit_targets
                ]
            unit_targets = unit_targets[:CURRICULUM_MIN_UNITS]
            batches = [
                unit_targets[i : i + CURRICULUM_UNIT_BATCH_SIZE]
                for i in range(0, len(unit_targets), CURRICULUM_UNIT_BATCH_SIZE)
            ]
            unit_results = await run_warmed_batches(
                batches,
                lambda b: generate_unit_batch(b, skill_names, recovery_context),
                return_exceptions=True,
            )
            learning_units: list[dict[str, Any]] = []
            executions = [graph_rec]
            batch_errors: list[BaseException] = []
            for item in unit_results:
                if isinstance(item, BaseException):
                    batch_errors.append(item)
                    logger.warning("Curriculum unit batch failed: %s", item)
                    continue
                rec, units = item
                executions.append(rec)
                learning_units.extend(units)
            if len(learning_units) < CURRICULUM_MIN_UNITS and batch_errors:
                raise batch_errors[0]
            return executions, {
                "skills": skills,
                "relations": graph_dict.get("relations", []),
                "learning_units": learning_units,
                "summary": graph_dict.get("summary", ""),
                "_batch_count": len(batches),
            }

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="curriculum",
            execute=execute_curriculum,
            max_attempts=2,
            emit_retry_mode=True,
            log_label=f"Curriculum generation task {task.id}",
        )
        if not outcome.succeeded or outcome.execution is None or outcome.output is None:
            assert outcome.error is not None
            reason = outcome.failure["reason"] if outcome.failure else str(outcome.error)
            cat = outcome.failure["category"] if outcome.failure else "unknown"
            raise RuntimeError(f"Curriculum {cat}: {reason}") from outcome.error

        executions, curriculum = outcome.execution, dict(outcome.output)
        batch_count = curriculum.pop("_batch_count", 0)
        dur = (time.perf_counter() - start_t) * 1000
        await complete_task(
            ledger,
            state.run_id,
            task,
            executions,
            dur,
            f"{curriculum['summary']} Generated {len(curriculum['learning_units'])} learning units in {batch_count} parallel batches.",
        )
        return {"curriculum": curriculum}

    return curriculum_node
