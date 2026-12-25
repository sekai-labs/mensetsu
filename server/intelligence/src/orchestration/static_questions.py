"""Question generation and validation nodes for the static workflow."""
import logging
import time
from typing import Any

from src.agents.registry import registry
from src.agents.runtime import agent_runtime
from src.agents.runtime_support import (
    AgentRecoveryContext,
    classify_failure,
    failure_category_is_blocking,
)
from src.agents.schemas import (
    current_knowledge_graph_skill_names_var,
    validate_question_skill_names,
)
from src.contracts.v1 import WorkflowTask
from src.orchestration.common.batching import run_warmed_batches
from src.orchestration.common.evidence import build_evidence_citations
from src.orchestration.common.retry import run_with_recovery
from src.orchestration.common.task_events import emit_task_completed, emit_task_started
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.static_support import (
    BATCHES_PER_CATEGORY,
    MIN_QUESTIONS_PER_CATEGORY,
    QUESTION_CATEGORIES,
    QUESTIONS_PER_BATCH,
    StaticNodeSupport,
    StaticWorkflowState,
    stage_task_id,
    with_revision_guidance,
)

logger = logging.getLogger("mensetsu.orchestration.static_workflow")


def build_question_nodes(support: StaticNodeSupport):
    """Create question generation, validation, and loop-condition callables.

    Args:
        support: Shared ledger and phase collaborators.

    Returns:
        A tuple of ``(generate_questions_node, validate_questions_node,
        validate_condition)``.
    """
    ledger = support.ledger
    check_lease = support.check_lease
    set_phase = support.set_phase

    async def generate_questions_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Generate the full question book across categories in parallel batches.

        Reuses a completed generation task when questions are still available.

        Args:
            state: Static workflow state with curriculum and research context.

        Returns:
            ``{"questions": ..., "validation_loop_count": ...}``.

        Raises:
            BaseException: The first blocking batch error or the final task error.
        """

        check_lease()
        task_id = stage_task_id("task_qgen", state.run_id, state)
        existing = await ledger.get_task(state.run_id, task_id)
        if existing is not None and existing.status == "completed" and not state.questions:
            stored_questions = existing.output_data.get("questions")
            if isinstance(stored_questions, list) and stored_questions:
                return {
                    "questions": stored_questions,
                    "validation_loop_count": state.validation_loop_count + 1,
                }
        await set_phase(state, "building_interview_question_book", 75)
        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="generation",
            name="Generate Question Book & Rubrics",
            assigned_agent="interview-generation",
            dependencies=[stage_task_id("task_curriculum", state.run_id, state)],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        gaps_list = (state.match_analysis or {}).get("gaps", [])
        tech_top = [
            t.get("name")
            for t in (state.research_results.get("tech", {}) or {}).get("topics", [])
            if isinstance(t, dict)
        ]
        culture_notes = (state.research_results.get("company", {}) or {}).get(
            "engineering_culture", []
        )

        all_artifacts = await ledger.list_artifacts_for_run(state.run_id)
        evidence_items = build_evidence_citations(all_artifacts)
        knowledge_graph_skills = [
            skill["name"]
            for skill in state.curriculum.get("skills", [])
            if isinstance(skill, dict) and skill.get("name")
        ]
        qgen_input_base = with_revision_guidance({
            "company_name": state.company_name,
            "role_title": state.role_title,
            "target_topics": tech_top[:5],
            "candidate_gaps": gaps_list[:4],
            "culture_signals": culture_notes[:3],
            "evidence_citations": evidence_items,
            "knowledge_graph_skills": knowledge_graph_skills,
        }, state)

        batch_configs = [
            (cat, part, QUESTIONS_PER_BATCH)
            for cat in QUESTION_CATEGORIES
            for part in range(1, BATCHES_PER_CATEGORY + 1)
        ]

        async def generate_category(
            category_name: str,
            part: int,
            count: int,
            recovery_context: AgentRecoveryContext | None = None,
        ):
            """Generate one category batch and validate its skills against the graph.

            Args:
                category_name: Question category key.
                part: One-based batch index within the category.
                count: Exact number of questions to request.
                recovery_context: Optional reflection context for retries.

            Returns:
                The execution record and the agent's structured question payload.

            Raises:
                ValueError: If a question references an unknown skill.
            """
            cat_input = {
                **qgen_input_base,
                "target_topics": tech_top[part - 1 :: BATCHES_PER_CATEGORY][:3]
                or tech_top[:3],
                "target_category": category_name,
                "count": count,
                "batch_part": part,
                "batches_per_category": BATCHES_PER_CATEGORY,
            }
            skill_names_token = current_knowledge_graph_skill_names_var.set(
                frozenset(knowledge_graph_skills)
            )
            try:
                rec, data = await agent_runtime.execute_agent_loop(
                    agent_id="interview-generation",
                    objective=(
                        f"Generate exactly {count} {category_name} interview questions with rigorous rubrics "
                        f"for {state.role_title} at {state.company_name} "
                        f"(batch {part} of {BATCHES_PER_CATEGORY}; focus on the given target_topics)"
                    ),
                    task_id=task.id,
                    run_id=state.run_id,
                    input_data=cat_input,
                    recovery_context=recovery_context,
                )
            finally:
                current_knowledge_graph_skill_names_var.reset(skill_names_token)
            questions = (
                data.get("questions", [])
                if isinstance(data, dict)
                else getattr(data, "questions", [])
            )
            for question in questions:
                question_data = (
                    question if isinstance(question, dict) else question.model_dump()
                )
                validate_question_skill_names(
                    question_data.get("skills_tested", []),
                    frozenset(knowledge_graph_skills),
                )
            return rec, data

        async def generate_category_with_recovery(
            cat: str, part: int, count: int
        ):
            """Run one category batch through the bounded recovery helper.

            Args:
                cat: Question category key.
                part: One-based batch index.
                count: Required question count.

            Returns:
                The execution record and question payload.

            Raises:
                BaseException: The final failure when all attempts fail.
            """
            async def run_batch(
                _attempt: int, recovery_context: AgentRecoveryContext | None
            ):
                """Adapt the recovery callback to ``generate_category``.

                Args:
                    _attempt: Unused attempt index from the recovery helper.
                    recovery_context: Reflection context for this attempt.

                Returns:
                    The execution record and question payload.
                """
                return await generate_category(cat, part, count, recovery_context)

            outcome = await run_with_recovery(
                "interview-generation",
                run_batch,
                max_attempts=2,
                definition=registry.get("interview-generation"),
                reflection_on_final=True,
            )
            if outcome.succeeded:
                return outcome.value  # type: ignore[return-value]
            assert outcome.error is not None
            raise outcome.error

        async def execute_questions(
            attempt: int, recovery_context: AgentRecoveryContext | None
        ):
            """Run all batch jobs, enforce category minimums, and format questions.

            Args:
                attempt: One-based task attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                Execution records and formatted question dictionaries.

            Raises:
                BaseException: A blocking batch error or short-delivery
                ``ValueError`` when any category under-delivers.
            """
            results = await run_warmed_batches(
                batch_configs,
                lambda item: generate_category_with_recovery(*item),
                return_exceptions=True,
            )
            errors = [result for result in results if isinstance(result, BaseException)]
            if errors:
                blocking = [
                    error
                    for error in errors
                    if failure_category_is_blocking(classify_failure(error))
                ]
                raise (blocking or errors)[0]

            all_raw_questions = []
            per_category: dict[str, int] = {cat: 0 for cat in QUESTION_CATEGORIES}
            executions = []
            for (cat, _part, _count), item in zip(batch_configs, results):
                if isinstance(item, BaseException) or item is None:
                    continue
                rec, q_data = item
                executions.append(rec)
                raw_list = (
                    q_data.get("questions", [])
                    if isinstance(q_data, dict)
                    else getattr(q_data, "questions", [])
                )
                for item in raw_list:
                    all_raw_questions.append((cat, item))
                per_category[cat] += len(raw_list)
            short = {c: n for c, n in per_category.items() if n < MIN_QUESTIONS_PER_CATEGORY}
            if short:
                raise ValueError(
                    f"Question batches under-delivered (need >= {MIN_QUESTIONS_PER_CATEGORY} per category): {short}"
                )

            formatted_questions: list[dict[str, Any]] = []
            start_offset = len(formatted_questions)
            for idx, (batch_cat, q) in enumerate(all_raw_questions):
                q_dict = q if isinstance(q, dict) else q.model_dump()
                formatted_questions.append(
                    {
                        "id": f"q_{state.workspace_id}_{start_offset + idx + 1}",
                        "category": batch_cat,
                        "question": q_dict["question"],
                        "difficulty": q_dict["difficulty"],
                        "skills_tested": q_dict["skills_tested"],
                        "interviewer_intent": q_dict["interviewer_intent"],
                        "answer_outline": q_dict["answer_outline"],
                        "strong_answer_rubric": q_dict["expected_signals"],
                        "common_weaknesses": q_dict["pitfalls"],
                        "follow_up_questions": q_dict["follow_ups"],
                    }
                )
            return executions, formatted_questions

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="interview-generation",
            execute=execute_questions,
            max_attempts=1,
            log_label=f"Question generation task {task.id}",
        )
        if not outcome.succeeded or outcome.execution is None or outcome.output is None:
            assert outcome.error is not None
            raise outcome.error

        executions, formatted_questions = outcome.execution, outcome.output
        dur = (time.perf_counter() - start_t) * 1000
        await complete_task(
            ledger,
            state.run_id,
            task,
            executions,
            dur,
            f"Generated {len(formatted_questions)} questions across {len(QUESTION_CATEGORIES)} categories in {len(batch_configs)} parallel batches.",
            output_data={"questions": formatted_questions},
        )
        return {
            "questions": formatted_questions,
            "validation_loop_count": state.validation_loop_count + 1,
        }

    async def validate_questions_node(state: StaticWorkflowState) -> dict[str, Any]:
        """Audit generated questions for minimum text and rubric completeness.

        Reuses a completed validation task when it already holds at least 15
        valid questions.

        Args:
            state: Static workflow state with generated questions.

        Returns:
            The filtered valid questions and an incremented validation loop count.
        """

        check_lease()
        task_id = stage_task_id("task_qval", state.run_id, state)
        existing = await ledger.get_task(state.run_id, task_id)
        if existing is not None and existing.status == "completed":
            stored_valid = existing.output_data.get("valid_questions")
            if isinstance(stored_valid, list) and len(stored_valid) >= 15:
                return {
                    "questions": stored_valid,
                    "validation_loop_count": state.validation_loop_count + 1,
                }
        start_t = time.perf_counter()
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="validation",
            name="Audit Question Book & Evaluation Rubrics",
            assigned_agent="evidence-evaluator",
            dependencies=[stage_task_id("task_qgen", state.run_id, state)],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )
        first_attempt = await ledger.next_task_attempt(task.run_id, task.id)
        task.attempt = first_attempt
        await ledger.save_task(task)
        await emit_task_started(
            ledger, state.run_id, task.id, first_attempt, task.assigned_agent
        )

        valid_questions = []
        for q in state.questions:
            q_text = q.get("question", "")
            outline = q.get("answer_outline", [])
            signals = q.get("strong_answer_rubric", [])
            if q_text and len(q_text) >= 10 and (outline or signals):
                valid_questions.append(q)

        dur = (time.perf_counter() - start_t) * 1000
        task.status = "completed"
        task.output_data = {
            "valid_count": len(valid_questions),
            "total_count": len(state.questions),
            "valid_questions": valid_questions,
        }
        await ledger.save_task(task)
        await emit_task_completed(
            ledger,
            state.run_id,
            task.id,
            dur,
            f"Audit accepted {len(valid_questions)} of {len(state.questions)} questions.",
        )
        return {
            "questions": valid_questions,
            "validation_loop_count": state.validation_loop_count + 1,
        }

    def validate_condition(state: StaticWorkflowState) -> str:
        """Route back to generation when the question book is short.

        Args:
            state: Static workflow state with questions and loop count.

        Returns:
            ``"generate_questions"`` if under 15 questions and under 4 loops,
            otherwise ``"final_review"``.
        """
        if len(state.questions) < 15 and state.validation_loop_count < 4:
            return "generate_questions"
        return "final_review"

    return generate_questions_node, validate_questions_node, validate_condition
