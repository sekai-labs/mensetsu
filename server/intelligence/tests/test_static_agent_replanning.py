"""Regression tests for bounded replanning in static workflow agent retries."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.agents.runtime import agent_runtime
from src.evals import OutputQualityError
from src.orchestration.final_revision import revision_descendants
from src.orchestration.static_curriculum import build_curriculum_nodes
from src.orchestration.static_questions import build_question_nodes
from src.orchestration.static_research import build_research_nodes
from src.orchestration.static_support import StaticWorkflowState
from src.orchestration.static_synthesis import build_synthesis_nodes


class FakeLedger:
    def __init__(self):
        self.tasks: dict[str, object] = {}
        self.events: list[dict] = []
        self.db = None

    async def list_tasks_for_run(self, run_id):
        return list(self.tasks.values())

    async def get_task(self, run_id, task_id):
        return self.tasks.get(task_id)

    async def next_task_attempt(self, run_id, task_id):
        existing = self.tasks.get(task_id)
        return existing.attempt + 1 if existing is not None else 1

    async def save_task(self, task):
        self.tasks[task.id] = task

    async def append_event_transactional(self, **kwargs):
        self.events.append(kwargs)

    async def list_artifacts_for_run(self, run_id):
        return []


def build_support(ledger: FakeLedger) -> SimpleNamespace:
    return SimpleNamespace(
        ledger=ledger,
        db=None,
        check_lease=lambda: None,
        set_phase=AsyncMock(),
        completed_task_deliverable=AsyncMock(return_value=None),
    )


@pytest.mark.asyncio
async def test_company_research_second_attempt_replans_with_prior_error(monkeypatch):
    ledger = FakeLedger()
    calls: list[dict] = []

    async def fake_execute_agent_loop(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("injected company research failure")
        return SimpleNamespace(id="exec_company_recovered", public_summary={}), {
            "overview": "Recovered company research"
        }

    monkeypatch.setattr(agent_runtime, "execute_agent_loop", fake_execute_agent_loop)
    company_node, _, _ = build_research_nodes(build_support(ledger))
    state = StaticWorkflowState(
        run_id="run_static_company_replan",
        workspace_id="ws_static_company_replan",
        company_name="Acme Systems",
        company_urls=["https://acme.example.com"],
        role_title="Staff Engineer",
        job_description="Build distributed services.",
    )

    result = await company_node(state)

    assert result == {
        "research_results": {"company": {"overview": "Recovered company research"}}
    }
    assert len(calls) == 2
    assert calls[0]["recovery_context"] is None
    recovery = calls[1]["recovery_context"]
    assert recovery is not None
    assert recovery.attempt == 1
    assert "injected company research failure" in recovery.previous_error
    assert "source-finding" in recovery.alternative_strategy
    assert calls[1]["agent_id"] == "company-research"
    assert calls[1]["task_id"] == calls[0]["task_id"]
    assert calls[1]["objective"] == calls[0]["objective"]
    assert calls[1]["input_data"]["retry_attempt"] == 2

    task = ledger.tasks[f"task_company_{state.run_id[:8]}"]
    assert task.status == "completed"
    assert task.attempt == 2
    assert "task.retrying" in [event["event_type"] for event in ledger.events]


@pytest.mark.asyncio
async def test_question_batch_retry_replans_with_prior_error(monkeypatch):
    ledger = FakeLedger()
    calls: list[dict] = []
    failed_once = False

    async def fake_execute_agent_loop(**kwargs):
        nonlocal failed_once
        calls.append(kwargs)
        batch = kwargs["input_data"]
        category = batch["target_category"]
        part = batch["batch_part"]
        if (category, part) == ("system_design", 2) and not failed_once:
            failed_once = True
            raise RuntimeError("injected question batch failure")
        questions = [
            {
                "question": f"{category} question {index}",
                "difficulty": "medium",
                "skills_tested": ["Python"],
                "interviewer_intent": "Assess fundamentals",
                "answer_outline": ["Explain the approach"],
                "expected_signals": ["Clear reasoning"],
                "pitfalls": ["Vague answer"],
                "follow_ups": ["Why that tradeoff?"],
            }
            for index in range(batch["count"])
        ]
        return (
            SimpleNamespace(id=f"exec_q_{category}_{part}_{len(calls)}", public_summary={}),
            {"questions": questions},
        )

    monkeypatch.setattr(agent_runtime, "execute_agent_loop", fake_execute_agent_loop)
    generate_node, _, _ = build_question_nodes(build_support(ledger))
    state = StaticWorkflowState(
        run_id="run_static_question_replan",
        workspace_id="ws_static_question_replan",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        curriculum={
            "skills": [{"name": "Python"}, {"name": "Distributed Systems"}]
        },
    )

    result = await generate_node(state)

    assert len(result["questions"]) == 7 * 3 * 5
    batch_calls = [
        call
        for call in calls
        if call["input_data"]["target_category"] == "system_design"
        and call["input_data"]["batch_part"] == 2
    ]
    assert len(calls) == 7 * 3 + 1
    assert len(batch_calls) == 2
    assert batch_calls[0]["recovery_context"] is None
    recovery = batch_calls[1]["recovery_context"]
    assert recovery is not None
    assert recovery.attempt == 1
    assert "injected question batch failure" in recovery.previous_error
    assert "question angle" in recovery.alternative_strategy
    assert batch_calls[1]["agent_id"] == "interview-generation"
    assert batch_calls[1]["task_id"] == batch_calls[0]["task_id"]
    assert batch_calls[1]["objective"] == batch_calls[0]["objective"]


@pytest.mark.asyncio
async def test_curriculum_second_attempt_replans_with_prior_error(monkeypatch):
    ledger = FakeLedger()
    calls: list[dict] = []

    async def fake_execute_agent_loop(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("injected curriculum graph build failure")
        stage = kwargs["input_data"].get("curriculum_stage")
        if stage == "graph":
            return SimpleNamespace(id="exec_curriculum_graph", public_summary={}), {
                "skills": [
                    {
                        "name": f"Skill {i}",
                        "slug": f"skill-{i}",
                        "category": "Architecture",
                        "candidate_status": "gap",
                        "importance": "mandatory",
                    }
                    for i in range(6)
                ],
                "relations": [
                    {"source": f"Skill {i}", "target": f"Skill {i}", "relation": "complements"}
                    for i in range(6)
                ],
                "summary": "Recovered graph",
            }
        target_skills = kwargs["input_data"].get("target_skills", [])
        return SimpleNamespace(id=f"exec_unit_{len(calls)}", public_summary={}), {
            "learning_units": [
                {
                    "title": f"Study {skill['name']}",
                    "skill": skill["name"],
                    "summary": f"Fundamentals of {skill['name']}",
                    "deep_dive_markdown": f"Content for {skill['name']}",
                    "prerequisites": [],
                    "estimated_minutes": 45,
                }
                for skill in target_skills
            ]
        }

    monkeypatch.setattr(agent_runtime, "execute_agent_loop", fake_execute_agent_loop)
    curriculum_node = build_curriculum_nodes(build_support(ledger))
    state = StaticWorkflowState(
        run_id="run_static_curriculum_replan",
        workspace_id="ws_static_curriculum_replan",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        parsed_resume={"extracted_skills": [{"name": "Skill 0"}]},
        match_analysis={"gaps": ["Skill 1", "Skill 2"]},
        research_results={
            "job": {"requirements": [{"skill": "Skill 0"}]},
            "tech": {"topics": [{"name": "Skill 1"}]},
        },
    )

    result = await curriculum_node(state)

    assert len(result["curriculum"]["skills"]) == 6
    assert len(result["curriculum"]["learning_units"]) >= 6
    assert len(calls) >= 3
    assert calls[0]["recovery_context"] is None
    recovery = calls[1]["recovery_context"]
    assert recovery is not None
    assert recovery.attempt == 1
    assert "injected curriculum graph build failure" in recovery.previous_error
    assert "curriculum" in recovery.alternative_strategy.lower() or "smaller steps" in recovery.alternative_strategy.lower()
    assert calls[1]["agent_id"] == "curriculum"
    assert calls[1]["task_id"] == calls[0]["task_id"]
    assert calls[1]["objective"] == calls[0]["objective"]

    task = ledger.tasks[f"task_curriculum_{state.run_id[:8]}"]
    assert task.status == "completed"
    assert task.attempt == 2
    assert "task.retrying" in [event["event_type"] for event in ledger.events]


@pytest.mark.asyncio
async def test_synthesis_second_attempt_replans_with_prior_error(monkeypatch):
    ledger = FakeLedger()
    calls: list[dict] = []

    async def fake_execute_agent_loop(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("injected synthesis evaluation failure")
        return SimpleNamespace(id="exec_synth_recovered", public_summary={}), {
            "overall_match_ratio": 0.85,
            "strengths": [{"skill": "Python", "evidence_quote": "5 years Python"}],
            "gaps": [],
            "risks": [],
            "wording_improvements": [],
        }

    monkeypatch.setattr(agent_runtime, "execute_agent_loop", fake_execute_agent_loop)
    synthesize_node = build_synthesis_nodes(build_support(ledger))
    state = StaticWorkflowState(
        run_id="run_static_synth_replan",
        workspace_id="ws_static_synth_replan",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        parsed_resume={"extracted_skills": [{"name": "Python"}]},
        research_results={
            "job": {"role_summary": "Staff Engineer", "requirements": []},
            "company": {"overview": "Acme overview", "claims": []},
            "tech": {"topics": []},
        },
    )

    result = await synthesize_node(state)

    assert result["match_analysis"]["overall_match_ratio"] == 0.85
    assert len(calls) == 2
    assert calls[0]["recovery_context"] is None
    recovery = calls[1]["recovery_context"]
    assert recovery is not None
    assert recovery.attempt == 1
    assert "injected synthesis evaluation failure" in recovery.previous_error
    assert "claim-to-evidence" in recovery.alternative_strategy
    assert calls[1]["agent_id"] == "evidence-evaluator"
    assert calls[1]["task_id"] == calls[0]["task_id"]
    assert calls[1]["objective"] == calls[0]["objective"]

    task = ledger.tasks[f"task_synth_{state.run_id[:8]}"]
    assert task.status == "completed"
    assert task.attempt == 2
    assert "task.retrying" in [event["event_type"] for event in ledger.events]


@pytest.mark.asyncio
async def test_static_final_review_passes_deterministic_failures(monkeypatch):
    from src.orchestration.static_outputs import build_final_review_node

    ledger = FakeLedger()
    support = build_support(ledger)
    review_node = build_final_review_node(support, mode="full")
    state = StaticWorkflowState(
        run_id="run_static_contract_check",
        workspace_id="ws_static_contract_check",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        questions=[{"question": f"Valid question {i}?", "skills_tested": ["Rust"]} for i in range(100)],
        curriculum={
            "skills": [{"name": "Rust"}],
            "relations": [{"source": "Rust", "target": "Rust", "relation": "complements"}],
        },
        research_results={
            "company": {
                "claims": [
                    {
                        "statement": "Unsupported claim",
                        "evidence_ids": ["ev_nonexistent_artifact"],
                    }
                ]
            }
        },
    )

    async def reject_failed_output(**kwargs):
        assert kwargs["deterministic_validation_failures"] == [
            {
                "metric": "citation_provenance",
                "reason": "claim 1 cites unknown evidence ev_nonexistent_artifact",
            }
        ]
        assert kwargs["final_revision"] == 0
        raise OutputQualityError("citation_provenance: unknown evidence")

    monkeypatch.setattr(agent_runtime, "review_final_output", reject_failed_output)

    with pytest.raises(OutputQualityError) as exc_info:
        await review_node(state)

    assert "citation_provenance" in str(exc_info.value)


@pytest.mark.asyncio
async def test_static_final_review_routes_questions_revision_to_fresh_bank(monkeypatch):
    from src.agents.schemas import AdvisorReview
    from src.orchestration.static_outputs import build_final_review_node

    class RevisionLedger(FakeLedger):
        async def get_workflow_run(self, run_id):
            return SimpleNamespace(plan_revision=2)

    ledger = RevisionLedger()
    support = build_support(ledger)
    review_node = build_final_review_node(support, mode="full")
    state = StaticWorkflowState(
        run_id="run_static_questions_revision",
        workspace_id="ws_static_questions_revision",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        questions=[{"question": "Old question?", "skills_tested": []}],
        curriculum={"skills": [{"name": "Rust"}]},
        research_results={"company": {"claims": []}},
    )

    async def request_questions_revision(**kwargs):
        assert kwargs["final_revision"] == 0
        return AdvisorReview(
            verdict="revise",
            issue="incomplete",
            target_stage="questions",
            reason="The question bank is incomplete.",
            recovery_strategy="Generate the full bank with all categories.",
        )

    monkeypatch.setattr(agent_runtime, "review_final_output", request_questions_revision)

    result = await review_node(state)

    assert result["final_revision"] == 1
    assert result["revision_target"] == "questions"
    assert result["revision_plan_revision"] == 2
    assert result["revision_recovery_strategy"] == (
        "Generate the full bank with all categories."
    )
    assert result["questions"] == []
    assert "curriculum" not in result
    assert result["revision_returned_to_outer"] is False


@pytest.mark.asyncio
async def test_static_final_review_returns_research_revision_to_dynamic_outer(monkeypatch):
    from src.agents.schemas import AdvisorReview
    from src.orchestration.static_outputs import build_final_review_node

    class RevisionLedger(FakeLedger):
        async def get_workflow_run(self, run_id):
            return SimpleNamespace(plan_revision=2)

    ledger = RevisionLedger()
    support = build_support(ledger)
    review_node = build_final_review_node(support, mode="outputs_only")
    state = StaticWorkflowState(
        run_id="run_dynamic_research_revision",
        workspace_id="ws_dynamic_research_revision",
        company_name="Acme Systems",
        role_title="Staff Engineer",
        workflow_mode="dynamic",
        research_results={"company": {"claims": []}},
    )

    async def request_research_revision(**kwargs):
        return AdvisorReview(
            verdict="revise",
            issue="unsupported_claim",
            target_stage="research",
            reason="Company claims are unsupported.",
            recovery_strategy="Refetch sources for the company dossier.",
        )

    monkeypatch.setattr(agent_runtime, "review_final_output", request_research_revision)

    result = await review_node(state)

    assert result["revision_target"] == "research"
    assert result["revision_returned_to_outer"] is True
    assert "final_revision" not in result


@pytest.mark.asyncio
async def test_static_research_revision_uses_versioned_task_ids(monkeypatch):
    ledger = FakeLedger()
    calls: list[dict] = []

    async def fake_execute_agent_loop(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(id=f"exec_{len(calls)}", public_summary={}), {
            "overview": "Revised company research"
        }

    monkeypatch.setattr(agent_runtime, "execute_agent_loop", fake_execute_agent_loop)
    company_node, _, _ = build_research_nodes(build_support(ledger))
    state = StaticWorkflowState(
        run_id="run_static_research_revision",
        workspace_id="ws_static_research_revision",
        company_name="Acme Systems",
        company_urls=["https://acme.example.com"],
        role_title="Staff Engineer",
        job_description="Build distributed services.",
        final_revision=1,
        revision_plan_revision=2,
        revision_recovery_strategy="Refetch company sources.",
    )

    await company_node(state)

    task_id = f"task_company_{state.run_id[:8]}_final_r1"
    assert calls[0]["task_id"] == task_id
    assert calls[0]["input_data"]["review_recovery_strategy"] == (
        "Refetch company sources."
    )
    assert ledger.tasks[task_id].added_in_revision == 2


def test_revision_descendants_follow_finite_dag_branches():
    tasks = [
        SimpleNamespace(id="task_company_research_r0", task_type="research", name="Company research"),
        SimpleNamespace(id="task_technical_research_r0", task_type="research", name="Technical research"),
        SimpleNamespace(id="task_job_analysis_r0", task_type="analysis", name="Job analysis"),
        SimpleNamespace(id="task_synthesis_r0", task_type="synthesis", name="Synthesis"),
        SimpleNamespace(id="task_curriculum_r0", task_type="curriculum", name="Curriculum"),
        SimpleNamespace(id="task_qgen_r0", task_type="questions", name="Question generation"),
        SimpleNamespace(id="task_persist_r0", task_type="persistence", name="Persist outputs"),
    ]
    research = revision_descendants("static", "research", tasks)
    assert "task_company_research_r0" in research
    assert "task_technical_research_r0" in research
    assert "task_job_analysis_r0" not in research
    assert {"task_synthesis_r0", "task_curriculum_r0", "task_qgen_r0", "task_persist_r0"} <= research


def test_final_revision_rejects_planning_outside_dynamic_mode():
    planner = [SimpleNamespace(id="task_planner_r0", task_type="planner", name="Dynamic planner")]
    assert revision_descendants("dynamic", "plan", planner) == {"task_planner_r0"}
    with pytest.raises(ValueError, match="no revisable planner"):
        revision_descendants("static", "plan", planner)


def test_static_graph_exposes_revision_routes():
    from langgraph.checkpoint.memory import InMemorySaver

    from src.orchestration.static_workflow import build_static_workflow

    ledger = FakeLedger()
    full = build_static_workflow(checkpointer=InMemorySaver(), ledger=ledger, db_client=None)
    full_nodes = set(full.get_graph().nodes)
    assert {
        "final_review",
        "revision_requested",
        "revise_research",
        "persist_outputs",
        "synthesize",
        "curriculum",
        "generate_questions",
    } <= full_nodes

    outputs_only = build_static_workflow(
        checkpointer=InMemorySaver(), ledger=ledger, db_client=None, mode="outputs_only"
    )
    outputs_nodes = set(outputs_only.get_graph().nodes)
    assert "final_review" in outputs_nodes
    assert "normalize" not in outputs_nodes
    assert "company_research" not in outputs_nodes
@pytest.mark.asyncio
async def test_static_question_revision_reruns_stage_then_reviews_again(monkeypatch):
    from langgraph.checkpoint.memory import InMemorySaver

    from src.agents.schemas import AdvisorReview
    from src.contracts.v1 import WorkflowTask
    from src.orchestration import static_outputs, static_workflow
    from src.orchestration.static_support import stage_task_id

    ledger = FakeLedger()
    calls = {"questions": 0, "reviews": [], "persist": 0}

    async def get_workflow_run(_run_id):
        return SimpleNamespace(plan_revision=2)

    ledger.get_workflow_run = get_workflow_run
    support = SimpleNamespace(ledger=ledger, db=None, check_lease=lambda: None)

    async def noop(_state):
        return {}

    async def generate_questions(state):
        calls["questions"] += 1
        questions = [{"question": "Original question"}]
        if state.final_revision:
            questions = [{"question": "Revised question"}]
            task_id = stage_task_id("task_qgen", state.run_id, state)
            ledger.tasks[task_id] = WorkflowTask(
                id=task_id,
                run_id=state.run_id,
                task_type="question_generation",
                name="Revised question generation",
                assigned_agent="question-generator",
                status="completed",
                added_in_revision=state.revision_plan_revision,
            )
        return {"questions": questions}

    async def persist_outputs(_state):
        calls["persist"] += 1
        return {}

    async def resolve_aggregate(_support, state):
        return SimpleNamespace(candidate={"questions": state.questions}, failures=[])

    async def review_final_output(**kwargs):
        calls["reviews"].append(
            (kwargs["final_revision"], kwargs["candidate"]["questions"][0]["question"])
        )
        if kwargs["final_revision"] == 0:
            return AdvisorReview(
                verdict="revise",
                issue="incomplete",
                reason="The question bank needs another pass.",
                target_stage="questions",
                recovery_strategy="Replace the question bank.",
            )
        return AdvisorReview(
            verdict="approve",
            issue="none",
            reason="The revised question bank is complete.",
        )

    monkeypatch.setattr(static_workflow, "build_support", lambda *_args: support)
    monkeypatch.setattr(static_workflow, "build_input_nodes", lambda *_args: noop)
    monkeypatch.setattr(static_workflow, "build_research_nodes", lambda *_args: (noop, noop, noop))
    monkeypatch.setattr(static_workflow, "build_synthesis_nodes", lambda *_args: noop)
    monkeypatch.setattr(static_workflow, "build_curriculum_nodes", lambda *_args: noop)
    monkeypatch.setattr(
        static_workflow,
        "build_question_nodes",
        lambda *_args: (generate_questions, noop, lambda _state: "final_review"),
    )
    monkeypatch.setattr(
        static_workflow,
        "build_output_nodes",
        lambda *_args: persist_outputs,
    )
    monkeypatch.setattr(static_outputs, "resolve_final_aggregate", resolve_aggregate)
    monkeypatch.setattr(agent_runtime, "review_final_output", review_final_output)

    graph = static_workflow.build_static_workflow(
        checkpointer=InMemorySaver(),
        ledger=ledger,
        mode="outputs_only",
    )
    result = await graph.ainvoke(
        StaticWorkflowState(
            run_id="run_static_final_revision",
            workspace_id="ws_static_final_revision",
            company_name="Acme",
            role_title="Staff Engineer",
        ),
        config={"configurable": {"thread_id": "static-final-revision"}},
    )

    assert calls["questions"] == 2
    assert calls["reviews"] == [
        (0, "Original question"),
        (1, "Revised question"),
    ]
    assert calls["persist"] == 1
    assert result["final_revision"] == 1
    assert result["questions"] == [{"question": "Revised question"}]
