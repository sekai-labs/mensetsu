"""Curriculum hand-off and interview question generation nodes for the hybrid workflow."""
import asyncio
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
from src.orchestration.common.task_lifecycle import complete_task
from src.orchestration.common.task_runner import run_task_attempts
from src.orchestration.hybrid_curriculum import execute_curriculum_node
from src.orchestration.hybrid_support import (
    QUESTION_BATCH_MAX_ATTEMPTS,
    QUESTION_BATCHES_PER_CATEGORY,
    QUESTION_CATEGORIES,
    QUESTION_GENERATION_CONCURRENCY,
    QUESTIONS_PER_BATCH,
    HybridWorkflowState,
    _question_batch_plan,
    _stage_deliverable,
    check_lease,
    hybrid_stage_task_id,
)


def build_hybrid_question_nodes(ledger, set_run_phase):
    """Create curriculum and interview-question generation nodes.

    Args:
        ledger: Persistence gateway for artifacts, tasks, and events.
        set_run_phase: Callback receiving ``(run_id, phase, percent)``.

    Returns:
        Mapping with ``curriculum_node`` and ``interview_node``.
    """
    async def curriculum_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Delegate curriculum construction to the shared hybrid implementation.

        Args:
            state: Current hybrid workflow state.

        Returns:
            Curriculum state updates from ``execute_curriculum_node``.
        """
        return await execute_curriculum_node(state, ledger, set_run_phase)

    async def interview_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Generate, deduplicate, and validate the full interview question book.

        Runs category batches concurrently, requires at least 100 questions
        spanning every category, and records partial output on failure.

        Args:
            state: Workflow state with curriculum and research context.

        Returns:
            Updates with ``questions`` and completion or failure metadata.

        Raises:
            RuntimeError: Propagated when blocking batch failures are raised.
        """
        check_lease()
        await set_run_phase(state.run_id, "building_interview_question_book", 90)
        start_t = time.perf_counter()

        task_id = hybrid_stage_task_id(
            f"task_questions_{state.run_id[:8]}", state.final_revision
        )
        task = WorkflowTask(
            id=task_id,
            run_id=state.run_id,
            task_type="generation",
            name="Generate Interview Question Book",
            assigned_agent="interview-generation",
            dependencies=[
                hybrid_stage_task_id(
                    f"task_curriculum_{state.run_id[:8]}", state.final_revision
                )
            ],
            added_in_revision=state.revision_plan_revision,
            status="running",
        )

        artifacts = await ledger.list_artifacts_for_run(state.run_id)
        prefix = state.run_id[:8]
        company = state.research_results.get("company") or _stage_deliverable(
            artifacts, f"task_company_{prefix}", "research_report", state.final_revision
        )
        technical = state.research_results.get("tech") or _stage_deliverable(
            artifacts, f"task_tech_{prefix}", "research_report", state.final_revision
        )
        topics = [
            item.get("name", "")
            for item in technical.get("topics", [])
            if isinstance(item, dict) and item.get("name")
        ]
        topics.extend(
            item.get("name", "")
            for item in company.get("tech_stack", [])
            if isinstance(item, dict) and item.get("name")
        )
        evidence_citations = build_evidence_citations(
            artifacts,
            limit=10,
            require_evidence=True,
            prefer_evidence_title=True,
        )
        candidate_background = {
            "summary": state.parsed_resume.get("summary", ""),
            "skills": [
                skill.get("name", "")
                for skill in state.parsed_resume.get("extracted_skills", [])
                if isinstance(skill, dict) and skill.get("name")
            ][:12],
            "experience_highlights": state.parsed_resume.get("experience_highlights", [])[:5],
        }
        knowledge_graph_skills = [
            skill["name"]
            for skill in state.curriculum.get("skills", [])
            if isinstance(skill, dict) and skill.get("name")
        ]
        if not knowledge_graph_skills:
            knowledge_graph_skills = list(
                dict.fromkeys(
                    [
                        g.get("skill", "")
                        for g in state.match_analysis.get("gaps", [])
                        if isinstance(g, dict) and g.get("skill")
                    ]
                    + candidate_background["skills"]
                )
            )[:20]
        input_base = {
            "company_name": state.company_name,
            "role_title": state.role_title,
            "target_topics": topics[:5],
            "candidate_gaps": state.match_analysis.get("gaps", [])[:4],
            "culture_signals": company.get("engineering_culture", [])[:3],
            "candidate_background": candidate_background,
            "knowledge_graph_skills": knowledge_graph_skills,
            "evidence_citations": evidence_citations,
            "user_prompt": state.user_prompt or "",
        }
        if state.final_revision > 0 and state.revision_recovery_strategy:
            input_base["review_recovery_strategy"] = state.revision_recovery_strategy

        semaphore = asyncio.Semaphore(QUESTION_GENERATION_CONCURRENCY)

        async def generate_batch(
            category: str,
            part: int,
            count: int,
            recovery_context: AgentRecoveryContext | None,
        ) -> tuple[Any, list[Any]]:
            """Generate one category batch and validate its count and skill names.

            Args:
                category: Question category key, e.g. ``"system_design"``.
                part: One-based batch index within the category.
                count: Exact number of questions the agent must return.
                recovery_context: Reflection context for this attempt.

            Returns:
                The execution record and the generated question list.

            Raises:
                ValueError: If the count differs or a skill is off the graph.
            """
            objective = (
                f"Generate exactly {count} distinct {category} interview questions with complete "
                f"evaluation rubrics for {state.role_title} at {state.company_name} "
                f"(batch {part} of {QUESTION_BATCHES_PER_CATEGORY})."
            )
            batch_input = {
                **input_base,
                "target_category": category,
                "count": count,
                "batch_part": part,
                "batches_per_category": QUESTION_BATCHES_PER_CATEGORY,
            }
            async with semaphore:
                skill_names_token = current_knowledge_graph_skill_names_var.set(
                    frozenset(knowledge_graph_skills)
                )
                try:
                    execution, result = await agent_runtime.execute_agent_loop(
                        agent_id="interview-generation",
                        objective=objective,
                        task_id=task.id,
                        run_id=state.run_id,
                        input_data=batch_input,
                        recovery_context=recovery_context,
                        skip_advisor=True,
                    )
                finally:
                    current_knowledge_graph_skill_names_var.reset(skill_names_token)
                result_dict = result if isinstance(result, dict) else result.model_dump()
                questions = result_dict.get("questions", [])
                for question in questions:
                    question_data = (
                        question if isinstance(question, dict) else question.model_dump()
                    )
                    validate_question_skill_names(
                        question_data.get("skills_tested", []),
                        frozenset(knowledge_graph_skills),
                    )
                if len(questions) != count:
                    raise ValueError(
                        f"{category} batch {part} returned {len(questions)} questions; expected {count}"
                    )
                return execution, questions

        async def generate_batch_with_recovery(
            category: str, part: int, count: int
        ) -> tuple[Any, list[Any]]:
            """Run a batch through the bounded recovery helper.

            Args:
                category: Question category key.
                part: One-based batch index.
                count: Required question count.

            Returns:
                The execution record and generated questions.

            Raises:
                BaseException: The final failure when all attempts fail.
            """
            async def run_batch(
                _attempt: int, recovery_context: AgentRecoveryContext | None
            ):
                """Adapt the recovery callback to ``generate_batch``.

                Args:
                    _attempt: Unused attempt index from the recovery helper.
                    recovery_context: Reflection context for this attempt.

                Returns:
                    The execution record and generated questions.
                """
                return await generate_batch(category, part, count, recovery_context)

            outcome = await run_with_recovery(
                "interview-generation",
                run_batch,
                max_attempts=QUESTION_BATCH_MAX_ATTEMPTS,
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
            """Fan out all batches, deduplicate, and validate the question bank.

            Args:
                attempt: One-based task attempt number.
                recovery_context: Reflection context from a prior failure.

            Returns:
                The execution records and formatted question dictionaries.

            Raises:
                BaseException: When a blocking batch fails or the bank is short.
            """
            plan = _question_batch_plan()
            results = await run_warmed_batches(
                plan,
                lambda item: generate_batch_with_recovery(*item),
                return_exceptions=True,
            )
            per_category = {category: 0 for category in QUESTION_CATEGORIES}
            formatted_questions = []
            failures = []
            batch_errors: list[BaseException] = []
            executions = []
            seen_questions = set()
            for (category, part, _count), result in zip(plan, results):
                if isinstance(result, BaseException):
                    batch_errors.append(result)
                    failures.append(f"{category} batch {part}: {result}")
                    continue
                execution, batch = result
                executions.append(execution)
                for question in batch:
                    item = question if isinstance(question, dict) else question.model_dump()
                    normalized = " ".join(item["question"].casefold().split())
                    if normalized in seen_questions:
                        failures.append(f"{category} batch {part}: duplicate question")
                        continue
                    seen_questions.add(normalized)
                    per_category[category] += 1
                    index = len(formatted_questions) + 1
                    formatted_questions.append(
                        {
                            "id": f"q_{state.workspace_id}_{index}",
                            "category": category,
                            "question": item["question"],
                            "difficulty": item["difficulty"],
                            "skills_tested": item["skills_tested"],
                            "interviewer_intent": item["interviewer_intent"],
                            "answer_outline": item["answer_outline"],
                            "strong_answer_rubric": item["expected_signals"],
                            "common_weaknesses": item["pitfalls"],
                            "follow_up_questions": item["follow_ups"],
                        }
                    )

            missing_categories = {
                category: count
                for category, count in per_category.items()
                if count < QUESTIONS_PER_BATCH * QUESTION_BATCHES_PER_CATEGORY
            }
            complete = len(formatted_questions) >= 100 and not missing_categories
            task.output_data = {"questions": formatted_questions}
            if batch_errors:
                blocking = [
                    error
                    for error in batch_errors
                    if failure_category_is_blocking(classify_failure(error))
                ]
                raise (blocking or batch_errors)[0]
            if not complete:
                failures.append(
                    f"question bank incomplete: {len(formatted_questions)}/100 questions; "
                    f"category counts {missing_categories}"
                )
                raise ValueError("; ".join(failures[:8]) or "incomplete question bank")
            return executions, formatted_questions

        outcome = await run_task_attempts(
            ledger=ledger,
            run_id=state.run_id,
            task=task,
            agent_id="interview-generation",
            execute=execute_questions,
            max_attempts=1,
            emit_retry_mode=True,
            log_label=f"Question generation task {task.id}",
        )
        duration_ms = (time.perf_counter() - start_t) * 1000
        if not outcome.succeeded:
            partial_questions = (task.output_data or {}).get("questions", [])
            return {
                "questions": partial_questions,
                "failed_task_ids": [task.id],
                "missing_outputs": {
                    "interview question bank": task.error or "incomplete output"
                },
            }

        executions = outcome.execution
        assert executions is not None
        formatted_questions = outcome.output or []
        await complete_task(
            ledger,
            state.run_id,
            task,
            executions,
            duration_ms,
            f"Generated {len(formatted_questions)} interview questions "
            f"across {len(QUESTION_CATEGORIES)} categories.",
            output_data={"questions": formatted_questions},
        )
        return {
            "questions": formatted_questions,
            "completed_task_ids": [task.id],
        }

    return {
        "curriculum_node": curriculum_node,
        "interview_node": interview_node,
    }
