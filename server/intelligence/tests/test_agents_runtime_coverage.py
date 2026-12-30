from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, ValidationError

from src.agents import agent_tools, recovery, runtime_support, schemas
from src.agents import runtime as runtime_module
from src.agents.registry import registry
from src.contracts.v1 import (
    AgentExecution,
    Artifact,
    Delegation,
    EvidenceProvenance,
    ExecutionBudgets,
    ExecutionBudgetsUsed,
    SourceLink,
    ToolInvocation,
    ToolInvocationsPageResponse,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration.ledger.base import FinalRevisionConflict


class InMemoryAgentLedger:
    def __init__(self) -> None:
        self.artifacts: dict[str, list[Artifact]] = {}
        self.executions: dict[tuple[str, str], AgentExecution] = {}
        self.delegations: dict[str, list[Delegation]] = {}
        self.tools: dict[str, list[ToolInvocation]] = {}
        self.tasks: dict[tuple[str, str], WorkflowTask] = {}
        self.runs: dict[str, WorkflowRun] = {}
        self.events: list[dict[str, Any]] = []
        self.reserve_revision_result: int = 2
        self.reserve_conflict: bool = False
        self.fail_save_delegation: bool = False

    async def save_artifact(self, artifact: Artifact) -> None:
        items = [a for a in self.artifacts.get(artifact.run_id, []) if a.id != artifact.id]
        items.append(artifact.model_copy(deep=True))
        self.artifacts[artifact.run_id] = items

    async def set_artifact_review_status(self, artifact_id: str, review_status: str) -> None:
        for run_id, items in self.artifacts.items():
            for idx, item in enumerate(items):
                if item.id == artifact_id:
                    items[idx] = item.model_copy(update={"review_status": review_status})

    async def list_artifacts_for_run(self, run_id: str, *, approved_only: bool = True) -> list[Artifact]:
        items = self.artifacts.get(run_id, [])
        if approved_only:
            items = [a for a in items if a.review_status == "approved"]
        return [a.model_copy(deep=True) for a in items]

    async def save_agent_execution(self, execution: AgentExecution) -> None:
        self.executions[(execution.run_id, execution.id)] = execution.model_copy(deep=True)

    async def get_agent_execution(self, run_id: str, execution_id: str) -> AgentExecution | None:
        rec = self.executions.get((run_id, execution_id))
        return rec.model_copy(deep=True) if rec else None

    async def save_delegation(self, delegation: Delegation) -> None:
        if self.fail_save_delegation:
            raise RuntimeError("delegation ledger write error")
        items = [d for d in self.delegations.get(delegation.run_id, []) if d.id != delegation.id]
        items.append(delegation.model_copy(deep=True))
        self.delegations[delegation.run_id] = items

    async def list_delegations_for_run(self, run_id: str) -> list[Delegation]:
        return [d.model_copy(deep=True) for d in self.delegations.get(run_id, [])]

    async def save_tool_invocation(self, inv: ToolInvocation, run_id: str | None = None) -> None:
        items = [t for t in self.tools.get(inv.execution_id, []) if t.id != inv.id]
        items.append(inv.model_copy(deep=True))
        self.tools[inv.execution_id] = items

    async def list_tools_for_execution(
        self, execution_id: str, cursor: str | None = None, limit: int = 50
    ) -> ToolInvocationsPageResponse:
        return ToolInvocationsPageResponse(
            items=[t.model_copy(deep=True) for t in self.tools.get(execution_id, [])],
            next_cursor=None,
        )

    async def get_task(self, run_id: str, task_id: str) -> WorkflowTask | None:
        t = self.tasks.get((run_id, task_id))
        return t.model_copy(deep=True) if t else None

    async def save_task(self, task: WorkflowTask) -> None:
        self.tasks[(task.run_id, task.id)] = task.model_copy(deep=True)

    async def list_tasks_for_run(self, run_id: str) -> list[WorkflowTask]:
        return [t.model_copy(deep=True) for (rid, _), t in self.tasks.items() if rid == run_id]

    async def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        r = self.runs.get(run_id)
        return r.model_copy(deep=True) if r else None

    async def reserve_final_revision(
        self, run_id: str, *, target_stage: str, task_ids: list[str]
    ) -> int:
        if self.reserve_conflict:
            raise FinalRevisionConflict("already reserved")
        return self.reserve_revision_result

    async def append_event_transactional(self, **kwargs: Any) -> dict[str, Any]:
        self.events.append(kwargs)
        return kwargs


def make_run(run_id: str = "run_agents_1", status: str = "running") -> WorkflowRun:
    return WorkflowRun(
        id=run_id,
        workflow_id="interview-preparation-static",
        workflow_name="Static",
        workspace_id="ws_1",
        user_id="u_1",
        type="static",
        status=status,
    )


def make_ev(
    artifact_id: str,
    run_id: str = "run_agents_1",
    exec_id: str = "exec_parent",
    snippet: str = "Distributed consensus with Raft and Rust.",
    review_status: str = "approved",
) -> Artifact:
    return Artifact(
        id=artifact_id,
        run_id=run_id,
        task_id="task_1",
        agent_execution_id=exec_id,
        type="evidence",
        title=f"Title {artifact_id}",
        source_links=[SourceLink(title=f"Title {artifact_id}", url=f"https://acme.test/{artifact_id}")],
        evidence=EvidenceProvenance(
            source_url=f"https://acme.test/{artifact_id}",
            title=f"Title {artifact_id}",
            snippet=snippet,
            confidence=0.9,
        ),
        content={"snippet": snippet},
        review_status=review_status,
    )


def test_recovery_module_all_helpers():
    hr = recovery.HelperResult(
        child_execution_id="c1",
        agent_id="systems-deep-dive",
        summary="Investigated Raft storage.",
        evidence=({"id": "ev1"},),
        evidence_omitted=1,
    )
    pkt = hr.as_packet()
    assert pkt["validated"] is True
    assert json.loads(hr.to_json())["child_execution_id"] == "c1"

    assert recovery.objectives_overlap("a b", "a   b") is True
    assert recovery.objectives_overlap("a b", "c d") is False
    assert recovery.objectives_overlap("Analyze Raft storage engine", "Analyze Raft storage engine") is True
    assert recovery.objectives_overlap("Analyze Raft consensus", "Study React frontend") is False
    assert (
        recovery.objectives_overlap(
            "Investigate Raft consensus storage replication",
            "Investigate Raft consensus storage replication failover timeouts",
        )
        is True
    )
    assert (
        recovery.objectives_overlap(
            "Investigate Raft consensus storage log compaction",
            "Investigate Raft consensus storage log replication",
        )
        is True
    )
    assert recovery.find_conflicting_objective("Analyze Raft storage", ["Analyze Raft storage"]) is not None
    assert recovery.find_conflicting_objective("Analyze Raft storage", ["Build UI kit"]) is None

    d_rej = Delegation(
        id="d1",
        run_id="r1",
        parent_execution_id="p1",
        child_execution_id="c1",
        parent_agent_id="company-research",
        child_agent_id="systems-deep-dive",
        delegation_task_id="t1",
        objective="Analyze Raft storage",
        reason="r",
        status="rejected",
    )
    d_act = d_rej.model_copy(update={"id": "d2", "status": "completed"})
    assert recovery.find_conflicting_helper("Analyze Raft storage", [d_rej]) is None
    assert recovery.find_conflicting_helper("Analyze Raft storage", [d_rej, d_act]) is d_act

    assert recovery.agent_has_unrecoverable_side_effects(
        SimpleNamespace(unrecoverable_side_effects=True, allowed_tools=())
    ) is True
    assert recovery.agent_has_unrecoverable_side_effects(
        SimpleNamespace(unrecoverable_side_effects=False, allowed_tools=("execute_shell",))
    ) is True
    assert recovery.agent_has_unrecoverable_side_effects(
        SimpleNamespace(unrecoverable_side_effects=False, allowed_tools=("read_source",))
    ) is False

    assert recovery._bounded_snippet(123, 10) == ""
    assert len(recovery._bounded_snippet("a" * 50, 10)) == 10

    evs = [make_ev(f"ev_{i}", exec_id="p1", snippet="x" * 200) for i in range(8)]
    parent_pkt = recovery.build_parent_evidence_packet(evs, "p1", max_items=6, max_chars=450)
    assert len(parent_pkt["evidence"]) < 6
    assert parent_pkt["evidence_omitted"] > 0

    parent_pkt_cap = recovery.build_parent_evidence_packet(evs, "p1", max_items=2, max_chars=10000)
    assert len(parent_pkt_cap["evidence"]) == 2

    extracted = recovery.extract_evidence_ids(
        {"evidence_ids": ["e1"], "nested": [{"source_ids": ["e2", 99]}]}
    )
    assert extracted == {"e1", "e2"}

    child_exec = AgentExecution(
        id="c1", run_id="r1", task_id="t1", agent_id="systems-deep-dive", status="running"
    )
    with pytest.raises(recovery.HelperOutputError, match="did not complete"):
        recovery.validate_helper_result(child_exec, {}, [])

    child_done = child_exec.model_copy(update={"status": "completed"})
    with pytest.raises(recovery.HelperOutputError, match="produced no artifact"):
        recovery.validate_helper_result(child_done, {}, [])

    child_art = child_done.model_copy(update={"artifact_ids": ["a1"]})
    with pytest.raises(recovery.HelperOutputError, match="missing evidence"):
        recovery.validate_helper_result(child_art, {"evidence_ids": ["missing"]}, [])

    other_ev = make_ev("ev_other", exec_id="someone_else")
    with pytest.raises(recovery.HelperOutputError, match="owned by another execution"):
        recovery.validate_helper_result(child_art, {"evidence_ids": ["ev_other"]}, [other_ev])

    own_evs = [make_ev(f"ev_c_{i}", exec_id="c1") for i in range(8)]
    with pytest.raises(recovery.HelperOutputError, match="empty summary"):
        recovery.validate_helper_result(child_art, {"evidence_ids": ["ev_c_0"]}, own_evs)

    valid_res = recovery.validate_helper_result(
        child_art.model_copy(update={"public_summary": "Detailed findings."}),
        {"evidence_ids": ["ev_c_0"]},
        own_evs,
    )
    assert len(valid_res.evidence) == recovery.MAX_HELPER_EVIDENCE_ITEMS
    assert valid_res.evidence_omitted == 2

    assert recovery.bound_evidence_inputs({}) == {}
    bounded = recovery.bound_evidence_inputs(
        {
            "prior_evidence_ids": [f"p{i}" for i in range(30)],
            "citation_ids": [f"c{i}" for i in range(30)],
            "evidence_ids": [f"e{i}" for i in range(30)],
            "evidence_citations": [{"snippet": "s" * 600} for _ in range(15)] + ["raw_str"],
        }
    )
    assert bounded["prior_evidence_ids_omitted"] == 6
    assert bounded["citation_ids_omitted"] == 6
    assert bounded["evidence_citations_omitted"] == 4
    assert len(bounded["evidence_citations"][0]["snippet"]) == recovery.MAX_BOUND_EVIDENCE_SNIPPET_CHARS

    bounded_non_dict = recovery.bound_evidence_inputs({"evidence_citations": ["plain_cite"]})
    assert bounded_non_dict["evidence_citations"] == ["plain_cite"]

    class Unserializable:
        def __str__(self):
            return "unserializable"

    rec_ctx = runtime_support.AgentRecoveryContext(
        attempt=1, previous_error="prev err", alternative_strategy="alt"
    )
    meas = recovery.measure_injected_context(
        "sys",
        "obj",
        {"huge": "x" * 50000, "odd": Unserializable()},
        recovery_context=rec_ctx,
    )
    assert meas.exceeds_scope_threshold is True
    assert meas.as_event_payload()["recommended_action"] == "scoped_retrieval_or_chunking"


def test_schemas_validators_and_constraints():
    skills = [
        schemas.SkillNodeItem(
            name=f"Skill {i}", slug=f"skill-{i}", category="Systems"
        )
        for i in range(12)
    ]
    good_rels = [
        schemas.SkillEdgeItem(source=skills[i].name, target=skills[i + 1].name)
        for i in range(10)
    ]
    bad_rels = good_rels + [schemas.SkillEdgeItem(source="Skill 0", target="Ghost Skill")]
    with pytest.raises(ValueError, match="unknown references"):
        schemas._validate_skill_relation_names(skills, bad_rels)

    with pytest.raises(ValidationError):
        schemas.CurriculumGraphOutput(skills=skills, relations=bad_rels, summary="s")

    units = [
        schemas.LearningUnitItem(
            skill=f"Skill {i}",
            title=f"Unit {i}",
            summary="Sum",
            deep_dive_markdown="D" * 450,
            evidence_ids=["ev1"],
        )
        for i in range(6)
    ]
    curr_ok = schemas.CurriculumOutput(skills=skills, relations=good_rels, learning_units=units, summary="s")
    assert len(curr_ok.skills) == 12
    with pytest.raises(ValidationError):
        schemas.CurriculumOutput(skills=skills, relations=bad_rels, learning_units=units, summary="s")

    schemas.validate_question_skill_names(["Skill 0"], frozenset({"Skill 0"}))
    with pytest.raises(ValueError, match="knowledge_graph_skills"):
        schemas.validate_question_skill_names(["Unknown"], frozenset({"Skill 0"}))

    sk_tok = schemas.current_knowledge_graph_skill_names_var.set(frozenset({"Skill 0"}))
    try:
        with pytest.raises(ValidationError):
            schemas.InterviewQuestionItem(
                question="How does Raft work?",
                category="system_design",
                difficulty="hard",
                rationale="Core",
                skills_tested=["Unknown Skill"],
                interviewer_intent="Check depth",
                expected_signals=["s1", "s2"],
                answer_outline=["a1", "a2", "a3"],
                pitfalls=["p1", "p2"],
                follow_ups=["f1", "f2"],
                evidence_ids=["ev1"],
            )
    finally:
        schemas.current_knowledge_graph_skill_names_var.reset(sk_tok)

    ev_tok = schemas.current_saved_evidence_ids_var.set({"e1", "e2", "e3", "e4"})
    exec_ev_tok = schemas.current_execution_saved_evidence_ids_var.set({"e1", "e2"})
    try:
        with pytest.raises(ValidationError):
            schemas.SystemsDeepDiveOutput(
                summary="s", subsystem="net", evidence_ids=["e1", "e3"], findings=["f1", "f2"]
            )
        with pytest.raises(ValidationError):
            schemas.SystemsDeepDiveOutput(
                summary="s", subsystem="net", evidence_ids=["e1", "e1"], findings=["f1", "f2"]
            )
        assert (
            schemas.SystemsDeepDiveOutput(
                summary="s", subsystem="net", evidence_ids=["e1", "e2"], findings=["f1", "f2"]
            ).subsystem
            == "net"
        )

        claims_8 = [
            schemas.CompanyClaim(
                statement=f"Claim {i}", category="architecture", confidence=0.9, evidence_ids=["e1"]
            )
            for i in range(8)
        ]
        with pytest.raises(ValidationError):
            schemas.CompanyResearchOutput(
                overview="o",
                business_model="b",
                engineering_culture=["c"],
                tech_stack=[schemas.CompanyTechStackItem(name="Rust", category="Lang", evidence_ids=["e2"])],
                architecture_notes=["a"],
                interview_process_notes=["i"],
                claims=claims_8,
                summary="s",
            )
        with pytest.raises(ValidationError):
            schemas.CompanyResearchOutput(
                overview="o",
                business_model="b",
                engineering_culture=["c"],
                tech_stack=[schemas.CompanyTechStackItem(name="Rust", category="Lang", evidence_ids=["unsaved"])],
                architecture_notes=["a"],
                interview_process_notes=["i"],
                claims=claims_8,
                summary="s",
            )

        with pytest.raises(ValidationError):
            schemas.JobAnalysisOutput(
                role_summary="r",
                requirements=[],
                responsibilities=[],
                seniority_signals=[],
                evidence_ids=["unsaved"],
                summary="s",
            )

        with pytest.raises(ValidationError):
            schemas.TechnicalResearchOutput(
                topics=[
                    schemas.TechnicalTopicItem(
                        name="Raft",
                        why_it_matters="w",
                        key_concepts=["k"],
                        pitfalls=["p"],
                        evidence_ids=["e1"],
                    )
                ],
                summary="s",
            )

        strengths = [schemas.CandidateStrengthItem(skill=f"S{i}", evidence_quote="q") for i in range(3)]
        gaps = [
            schemas.CandidateGapItem(skill=f"G{i}", requirement_quote="q", recommended_focus="f")
            for i in range(3)
        ]
        with pytest.raises(ValidationError):
            schemas.EvidenceEvaluatorOutput(
                overall_match_ratio=0.8,
                strengths=strengths,
                gaps=gaps,
                claim_verdicts=[
                    schemas.ClaimVerdict(
                        claim_statement="c",
                        verified=True,
                        verdict_explanation="ok",
                        evidence_ids=["unsaved"],
                    )
                ],
                summary="s",
            )
    finally:
        schemas.current_saved_evidence_ids_var.reset(ev_tok)
        schemas.current_execution_saved_evidence_ids_var.reset(exec_ev_tok)

    assert schemas.AdvisorReview(verdict="approve", issue="none", reason="Good").verdict == "approve"
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(verdict="approve", issue="none", reason="   ")
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(
            verdict="revise",
            issue="incomplete",
            target_stage="questions",
            reason="Short",
            recovery_strategy="   ",
        )
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(verdict="approve", issue="incomplete", reason="Bad")
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(verdict="revise", issue="none", target_stage="job", reason="Bad", recovery_strategy="Fix")
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(verdict="revise", issue="incomplete", reason="Missing target")
    with pytest.raises(ValidationError):
        schemas.AdvisorReview(
            verdict="block", issue="unsafe_method", target_stage="job", reason="Blocked"
        )


@pytest.mark.asyncio
async def test_runtime_support_helpers_and_middleware(monkeypatch):
    with runtime_support.llm_config_scope({"model_routing": {"research": "gpt-4o"}}):
        assert runtime_support.current_llm_config_var.get() is not None
    assert runtime_support.current_llm_config_var.get() is None

    assert runtime_support.has_explicit_llm_config(None, "research") is False
    assert (
        runtime_support.has_explicit_llm_config(
            {"model_routing": {"research": {"model": "m"}}}, "research"
        )
        is True
    )
    assert (
        runtime_support.has_explicit_llm_config(
            {"user_providers": {"openai": {"api_key": "sk-1"}}}, "research"
        )
        is True
    )
    assert runtime_support.has_explicit_llm_config({"user_providers": {}}, "research") is False

    with pytest.raises(ValueError, match="Unsupported recovery mode"):
        runtime_support.AgentRecoveryContext(attempt=1, previous_error="e", alternative_strategy="a", mode="invalid")

    assert (
        runtime_support.token_budget_exhausted(
            ExecutionBudgets(tokens_in=5000, tokens_out=2000),
            ExecutionBudgetsUsed(tokens_in=1500, tokens_out=0),
        )
        is True
    )

    with pytest.raises(ValueError, match="positive"):
        runtime_support.build_agent_recovery_context("planner", "err", 0)
    adv_ok = runtime_support.AdvisorReviewError(
        "revise", "incomplete", "need more", target_stage="research", recovery_strategy="Search official docs"
    )
    ctx_adv = runtime_support.build_agent_recovery_context("company-research", adv_ok, 1)
    assert ctx_adv.alternative_strategy == "Search official docs"

    adv_block = runtime_support.AdvisorReviewError("block", "unsafe_method", "denied")
    with pytest.raises(runtime_support.AdvisorReviewError):
        runtime_support.build_agent_recovery_context("company-research", adv_block, 1)

    with pytest.raises(ValueError, match="positive"):
        runtime_support.build_terminal_reflection_context("planner", "err", 0, None)
    refl = runtime_support.build_terminal_reflection_context(
        "company-research", "err", 2, registry.get("company-research")
    )
    assert refl.mode == "reflection"
    assert "Role-specific hint" in refl.alternative_strategy

    req = httpx.Request("POST", "https://api.openai.com/v1/chat")
    resp_429 = httpx.Response(429, request=req, headers={"retry-after": "7"})
    resp_500 = httpx.Response(500, request=req, headers={"retry-after": "bad"})
    resp_400 = httpx.Response(400, request=req)

    assert runtime_support.classify_failure(TimeoutError("t")) == runtime_support.FAILURE_TIMEOUT
    assert runtime_support.classify_failure(PermissionError("p")) == runtime_support.FAILURE_PERMISSION
    assert runtime_support.classify_failure(openai.APITimeoutError(request=req)) == runtime_support.FAILURE_TIMEOUT
    assert (
        runtime_support.classify_failure(openai.RateLimitError("rl", response=resp_429, body=None))
        == runtime_support.FAILURE_PROVIDER
    )
    assert runtime_support.classify_failure(openai.APIConnectionError(request=req)) == runtime_support.FAILURE_PROVIDER
    assert (
        runtime_support.classify_failure(openai.APIStatusError("s", response=resp_500, body=None))
        == runtime_support.FAILURE_PROVIDER
    )
    assert runtime_support.classify_failure("tool not allowed for agent") == runtime_support.FAILURE_PERMISSION
    assert runtime_support.classify_failure("lease lost during run") == runtime_support.FAILURE_CANCELLED
    assert runtime_support.classify_failure("wall time deadline exceeded") == runtime_support.FAILURE_TIMEOUT
    assert runtime_support.classify_failure("status 503 overloaded") == runtime_support.FAILURE_PROVIDER
    assert runtime_support.classify_failure("unsupported claim citation") == runtime_support.FAILURE_EVIDENCE
    assert runtime_support.classify_failure("schema validation failed") == runtime_support.FAILURE_CONTRACT
    assert runtime_support.classify_failure(ValueError("bad arg")) == runtime_support.FAILURE_INPUT
    assert runtime_support.classify_failure("missing required field") == runtime_support.FAILURE_INPUT
    assert runtime_support.classify_failure("mystery crash") == runtime_support.FAILURE_UNKNOWN

    assert runtime_support.failure_category_is_blocking(runtime_support.FAILURE_PERMISSION) is True
    assert runtime_support.failure_category_is_blocking(runtime_support.FAILURE_TIMEOUT) is False
    desc = runtime_support.describe_blocked_outcome(
        "planner", "schema mismatch", attempts=2, definition=registry.get("planner")
    )
    assert desc["category"] == runtime_support.FAILURE_CONTRACT

    assert runtime_support.best_matching_excerpt("", "abc") == ""
    excerpt = runtime_support.best_matching_excerpt(
        "Intro paragraph. " + ("filler " * 40) + "Distributed Raft consensus logs are replicated safely.",
        "Raft consensus logs replicated",
        width=80,
    )
    assert "Raft" in excerpt

    assert runtime_support.is_retryable_llm_error(TimeoutError("t")) is True
    assert runtime_support.is_retryable_llm_error(openai.RateLimitError("rl", response=resp_429, body=None)) is True
    assert runtime_support.is_retryable_llm_error(openai.APIStatusError("500", response=resp_500, body=None)) is True
    assert runtime_support.is_retryable_llm_error(openai.APIStatusError("400", response=resp_400, body=None)) is False
    assert runtime_support.is_retryable_llm_error(ValueError("nope")) is False

    assert runtime_support.llm_retry_delay(openai.RateLimitError("rl", response=resp_429, body=None), 5.0) == 7.0
    assert runtime_support.llm_retry_delay(openai.APIStatusError("500", response=resp_500, body=None), 5.0) == 5.0

    async def no_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(runtime_support.asyncio, "sleep", no_sleep)
    retry_mw = runtime_support.build_llm_retry_middleware("test-mw")
    calls = [0]

    async def flaky_handler(request):
        calls[0] += 1
        if calls[0] == 1:
            raise TimeoutError("transient")
        return "ok"

    assert await retry_mw.awrap_model_call("req", flaky_handler) == "ok"
    assert calls[0] == 2

    async def fatal_handler(request):
        raise ValueError("non-retryable")

    with pytest.raises(ValueError, match="non-retryable"):
        await retry_mw.awrap_model_call("req", fatal_handler)

    clock = runtime_support.ExecutionBudgetClock("test-clock", 30.0)
    assert clock.active_elapsed_s() == 0.0
    async with asyncio.timeout(30.0) as cm:
        clock.start(cm)
        tok = runtime_support.current_budget_clock_var.set(clock)
        try:
            with runtime_support.budget_pause("outer"):
                with runtime_support.budget_pause("inner"):
                    assert clock.remaining_s() > 0
        finally:
            runtime_support.current_budget_clock_var.reset(tok)
    assert "outer" in clock.excluded_by_reason

    slot_mw = runtime_support.build_provider_slot_middleware("openai")
    assert await slot_mw.awrap_model_call("req", lambda r: _async_val("slotted")) == "slotted"


@pytest.mark.asyncio
async def test_agent_tools_full_suite(monkeypatch):
    assert agent_tools.normalize_tool_args("t", {"bogus": 1}, {"url": ("url",)})[1] is not None
    assert agent_tools.normalize_tool_args("t", {}, {"url": ("url",)})[1] is not None
    assert agent_tools.normalize_tool_args("t", {"link": "https://a.test"}, {"url": ("url", "link")}) == (
        {"url": "https://a.test"},
        None,
    )
    assert isinstance(agent_tools.parse_confidence(True, "t"), str)
    assert isinstance(agent_tools.parse_confidence("nan", "t"), str)
    assert isinstance(agent_tools.parse_confidence(1.5, "t"), str)
    assert isinstance(agent_tools.parse_confidence("abc", "t"), str)
    assert agent_tools.parse_confidence("0.85", "t") == 0.85

    ledger = InMemoryAgentLedger()
    ledger.runs["run_agents_1"] = make_run()
    rt = runtime_module.AutonomousAgentRuntime(ledger=ledger)
    exec_rec = AgentExecution(
        id="exec_parent",
        run_id="run_agents_1",
        task_id="task_1",
        agent_id="technical-research",
        objective="Research Acme engineering culture and business model",
        status="running",
    )
    callbacks: list[tuple[str, str]] = []

    async def tool_cb(name, status, args, summary, dur):
        callbacks.append((name, status))

    tools = rt.create_tools_for_execution(
        execution=exec_rec,
        run_id="run_agents_1",
        depth=0,
        ancestors=["planner"],
        tool_call_callback=tool_cb,
    )
    by_name = {t.name: t for t in tools}

    class FakeSearch:
        def __init__(self):
            self.mode = "ok"
            self.last_search_blocked = False

        async def search_web(self, query: str, limit: int = 8):
            if self.mode == "error":
                raise RuntimeError("search down")
            if self.mode == "empty":
                return []
            if self.mode == "blocked":
                self.last_search_blocked = True
                return []
            return [
                SimpleNamespace(title="Good", url="https://acme.test/blog", snippet="Rust stack", provider="fake"),
                SimpleNamespace(title="Bad", url="http://127.0.0.1/secret", snippet="ssrf", provider="fake"),
            ]

    search_engine = FakeSearch()
    rt.set_search_engine(search_engine)
    monkeypatch.setattr(agent_tools, "reject_placeholder_domain", lambda u: None)

    async def fake_validate_ssrf(u: str) -> None:
        if "127.0.0.1" in u:
            raise ValueError("ssrf")

    monkeypatch.setattr(agent_tools, "validate_url_for_ssrf", fake_validate_ssrf)

    ag_tok = runtime_support.current_agent_id_var.set("advisor")
    try:
        denied = await by_name["web_search"].ainvoke({"query": "acme"})
        assert "not allowed" in denied
    finally:
        runtime_support.current_agent_id_var.reset(ag_tok)

    ag_tok = runtime_support.current_agent_id_var.set("company-research")
    saved_set: set[str] = set()
    exec_saved_set: set[str] = set()
    ev_tok = schemas.current_saved_evidence_ids_var.set(saved_set)
    ex_ev_tok = schemas.current_execution_saved_evidence_ids_var.set(exec_saved_set)
    try:
        assert "non-empty query" in await by_name["web_search"].ainvoke({"query": "   "})
        ok_search = await by_name["web_search"].ainvoke({"query": "Acme Rust"})
        assert "https://acme.test/blog" in ok_search
        assert "127.0.0.1" not in ok_search

        search_engine.mode = "error"
        assert "web search failed" in await by_name["web_search"].ainvoke({"query": "q2"})
        search_engine.mode = "empty"
        assert "No results" in await by_name["web_search"].ainvoke({"query": "q3"})
        search_engine.mode = "blocked"
        assert "Search providers unavailable" in await by_name["web_search"].ainvoke({"query": "q4"})
        search_engine.mode = "ok"
        await by_name["web_search"].ainvoke({"query": "q5"})
        await by_name["web_search"].ainvoke({"query": "q6"})
        quota_msg = await by_name["web_search"].ainvoke({"query": "q7"})
        assert "Search quota reached" in quota_msg

        fetch_mode = {"mode": "ok"}

        class FakeReader:
            async def fetch_clean_text(self, url: str):
                if fetch_mode["mode"] == "404":
                    req = httpx.Request("GET", url)
                    raise httpx.HTTPStatusError("nf", request=req, response=httpx.Response(404, request=req))
                if fetch_mode["mode"] == "500":
                    req = httpx.Request("GET", url)
                    raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(500, request=req))
                if fetch_mode["mode"] == "exc":
                    raise RuntimeError("socket reset")
                return "Acme Engineering Blog", "Acme runs distributed Rust services on Kubernetes."

        monkeypatch.setattr(agent_tools, "SafeResearchFetcher", FakeReader)

        assert "missing 'url'" in await by_name["read_source"].ainvoke({})
        monkeypatch.setattr(
            agent_tools,
            "reject_placeholder_domain",
            lambda u: (_ for _ in ()).throw(agent_tools.PlaceholderDomainError("placeholder"))
            if "example.invalid" in u
            else None,
        )
        assert "refused to read" in await by_name["read_source"].ainvoke({"url": "https://example.invalid/x"})
        page = await by_name["read_source"].ainvoke({"link": "https://acme.test/blog"})
        assert "Acme Engineering Blog" in page

        fetch_mode["mode"] = "500"
        assert "HTTP 500" in await by_name["read_source"].ainvoke({"url": "https://acme.test/500"})
        fetch_mode["mode"] = "exc"
        assert "socket reset" in await by_name["read_source"].ainvoke({"url": "https://acme.test/exc"})

        fetch_mode["mode"] = "404"
        for _ in range(3):
            assert "404 Not Found" in await by_name["read_source"].ainvoke({"url": "https://acme.test/404"})
        assert "Stop guessing URLs" in await by_name["read_source"].ainvoke({"url": "https://acme.test/404b"})

        assert "never fetched" in await by_name["save_evidence"].ainvoke(
            {"url": "https://unfetched.test", "title": "T", "snippet": "x", "confidence": 0.9}
        )
        assert "between 0.0 and 1.0" in await by_name["save_evidence"].ainvoke(
            {"url": "https://acme.test/blog", "snippet": "Acme runs", "confidence": 2.0}
        )
        assert "does not match text" in await by_name["save_evidence"].ainvoke(
            {"url": "https://acme.test/blog", "snippet": "totally fabricated quote", "confidence": 0.9}
        )
        ev_res = await by_name["save_evidence"].ainvoke(
            {"url": "https://acme.test/blog", "snippet": "Acme runs distributed Rust services", "confidence": 0.9}
        )
        assert "Evidence saved with ID:" in ev_res
        saved_id = ev_res.split("ID: ")[1].strip()
        assert saved_id in saved_set and saved_id in exec_saved_set

        assert "missing 'category'" in await by_name["save_finding"].ainvoke({"claim": "c", "confidence": 0.8})
        assert "between 0.0 and 1.0" in await by_name["save_finding"].ainvoke(
            {"category": "arch", "claim": "c", "confidence": -1}
        )
        assert "do not exist in this run" in await by_name["save_finding"].ainvoke(
            {"category": "arch", "claim": "c", "confidence": 0.8, "evidence_ids": ["ghost"]}
        )
        find_res_str = await by_name["save_finding"].ainvoke(
            {"category": "arch", "claim": "Uses Rust string id", "confidence": 0.9, "evidence_ids": [saved_id]}
        )
        assert "Finding saved:" in find_res_str
        find_res = await by_name["save_finding"].ainvoke(
            {"category": "arch", "claim": "Uses Rust", "confidence": 0.9, "evidence_ids": [saved_id]}
        )
        assert "Finding saved:" in find_res
        assert ("save_finding", "completed") in callbacks

        assert await by_name["update_notes"].ainvoke({"note_text": "Checked blog"}) == "Note recorded."
        assert len(exec_rec.notes) == 1

        tools_deep = rt.create_tools_for_execution(
            execution=exec_rec, run_id="run_agents_1", depth=1, ancestors=["planner"]
        )
        del_deep = {t.name: t for t in tools_deep}["delegate_task"]
        assert "maximum delegation depth" in await del_deep.ainvoke(
            {"target_agent_id": "systems-deep-dive", "objective": "Obj", "reason": "R"}
        )

        del_tool = by_name["delegate_task"]
        assert "cycle detected" in await del_tool.ainvoke(
            {"target_agent_id": "planner", "objective": "Obj", "reason": "R"}
        )
        assert "does not have delegation permission" in await del_tool.ainvoke(
            {"target_agent_id": "curriculum", "objective": "Obj", "reason": "R"}
        )
        assert "overlaps the parent's own unit" in await del_tool.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Research Acme engineering culture and business model",
                "reason": "R",
            }
        )

        tight_clock = runtime_support.ExecutionBudgetClock("tight", 10.0)
        c_tok = runtime_support.current_budget_clock_var.set(tight_clock)
        try:
            assert "Not enough budget left" in await del_tool.ainvoke(
                {
                    "target_agent_id": "systems-deep-dive",
                    "objective": "Investigate Kubernetes networking packet routing latency",
                    "reason": "Deep dive",
                }
            )
        finally:
            runtime_support.current_budget_clock_var.reset(c_tok)

        async def fake_child_loop(**kwargs):
            child_id = kwargs["execution_id"]
            ev_c = make_ev("ev_child_1", run_id="run_agents_1", exec_id=child_id)
            await ledger.save_artifact(ev_c)
            done_child = AgentExecution(
                id=child_id,
                run_id="run_agents_1",
                task_id=kwargs["task_id"],
                agent_id=kwargs["agent_id"],
                status="completed",
                artifact_ids=[ev_c.id],
                public_summary="Networking deep dive complete.",
            )
            await ledger.save_agent_execution(done_child)
            return done_child, {"summary": "Networking deep dive complete.", "evidence_ids": [ev_c.id]}

        monkeypatch.setattr(rt, "execute_agent_loop", fake_child_loop)
        del_ok = await del_tool.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Investigate Kubernetes networking packet routing latency",
                "reason": "Deep dive",
            }
        )
        assert json.loads(del_ok)["validated"] is True
        assert "ev_child_1" in saved_set

        assert "already has its single helper" in await del_tool.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Investigate Kubernetes networking packet routing latency",
                "reason": "Duplicate",
            }
        )

        async def fail_child_loop(**kwargs):
            raise RuntimeError("child exploded")

        monkeypatch.setattr(rt, "execute_agent_loop", fail_child_loop)
        del_fail = await del_tool.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Investigate PostgreSQL MVCC vacuum performance degradation",
                "reason": "Storage dive",
            }
        )
        assert "Delegation failed:" in del_fail

        assert "maximum children count" in await del_tool.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Investigate Kafka partition rebalance protocol",
                "reason": "Queue dive",
            }
        )

        exec_cancel = AgentExecution(
            id="exec_parent_cancel",
            run_id="run_agents_1",
            task_id="task_cancel",
            agent_id="technical-research",
            objective="Parent research objective",
            status="running",
        )
        cancel_tools = {
            t.name: t
            for t in rt.create_tools_for_execution(
                execution=exec_cancel, run_id="run_agents_1", depth=0, ancestors=[]
            )
        }

        async def slow_child(**kwargs):
            await asyncio.sleep(10)

        monkeypatch.setattr(rt, "execute_agent_loop", slow_child)
        del_coro = asyncio.create_task(
            cancel_tools["delegate_task"].ainvoke(
                {
                    "target_agent_id": "systems-deep-dive",
                    "objective": "Investigate Redis cluster failover timing mechanics",
                    "reason": "Deep dive",
                }
            )
        )
        await asyncio.sleep(0.01)
        del_coro.cancel()
        with pytest.raises(asyncio.CancelledError):
            await del_coro

        orig_get = registry.get

        def fake_get_unrecoverable(agent_id: str):
            defn = orig_get(agent_id)
            if agent_id == "systems-deep-dive":
                return defn.model_copy(update={"unrecoverable_side_effects": True})
            return defn

        monkeypatch.setattr(registry, "get", fake_get_unrecoverable)
        exec_unrec = AgentExecution(
            id="exec_unrec",
            run_id="run_agents_1",
            task_id="task_unrec",
            agent_id="technical-research",
            objective="Parent research",
            status="running",
        )
        unrec_tools = {
            t.name: t
            for t in rt.create_tools_for_execution(
                execution=exec_unrec, run_id="run_agents_1", depth=0, ancestors=[]
            )
        }
        assert "unrecoverable" in await unrec_tools["delegate_task"].ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "Investigate BGP route propagation delays",
                "reason": "Deep dive",
            }
        )
        monkeypatch.setattr(registry, "get", orig_get)
    finally:
        runtime_support.current_agent_id_var.reset(ag_tok)
        schemas.current_saved_evidence_ids_var.reset(ev_tok)
        schemas.current_execution_saved_evidence_ids_var.reset(ex_ev_tok)


@pytest.mark.asyncio
async def test_runtime_loop_advisor_and_final_review(monkeypatch):
    wrapped = runtime_module.contain_untrusted_model_inputs(
        {"job_description": "Build APIs", "nested": [{"resume_text": "My CV"}], "count": 3}
    )
    assert "UNTRUSTED_JOB_DESCRIPTION" in wrapped["job_description"]
    assert "UNTRUSTED_RESUME" in wrapped["nested"][0]["resume_text"]
    assert wrapped["count"] == 3

    ledger = InMemoryAgentLedger()
    ledger.runs["run_agents_1"] = make_run()
    ev1 = make_ev("ev_1", exec_id="exec_1")
    await ledger.save_artifact(ev1)

    rt = runtime_module.AutonomousAgentRuntime(ledger=ledger)
    assert rt.ledger is ledger
    assert rt.get_search_engine() is not None

    monkeypatch.setenv("LLM_OPENAI_BASE_URL", "https://llm.test/v1")
    monkeypatch.setenv("LLM_OPENAI_API_KEY", "sk-test")
    chat_m = rt.get_chat_model(role="research")
    assert chat_m is not None

    dummy_model = GenericFakeChatModel(messages=iter([AIMessage(content="ok")]))
    rt.set_model_factory(lambda: dummy_model)
    try:
        assert rt.get_chat_model() is dummy_model
    finally:
        rt.set_model_factory(None)

    child_task = asyncio.create_task(asyncio.sleep(10))
    orphan_child = AgentExecution(
        id="exec_orphan", run_id="run_agents_1", task_id="t1", agent_id="systems-deep-dive", status="running"
    )
    orphan_del = Delegation(
        id="del_orphan",
        run_id="run_agents_1",
        parent_execution_id="exec_p",
        child_execution_id="exec_orphan",
        parent_agent_id="company-research",
        child_agent_id="systems-deep-dive",
        delegation_task_id="t1",
        objective="Obj",
        reason="R",
        status="running",
    )
    parent_exec = AgentExecution(id="exec_p", run_id="run_agents_1", task_id="t1", agent_id="company-research")
    await rt._close_orphaned_child(child_task, orphan_child, orphan_del, parent_exec, "run_agents_1", "parent died")
    assert (await ledger.get_agent_execution("run_agents_1", "exec_orphan")).status == "cancelled"

    ledger.fail_save_delegation = True
    await rt._close_orphaned_child(None, orphan_child, orphan_del.model_copy(update={"status": "running"}), parent_exec, "run_agents_1", "err")
    ledger.fail_save_delegation = False

    cached_adv = AgentExecution(
        id="exec_adv_cached", run_id="run_agents_1", task_id="t1", agent_id="advisor", status="completed"
    )
    await ledger.save_agent_execution(cached_adv)
    with pytest.raises(RuntimeError, match="no persisted review"):
        await rt.execute_agent_loop(
            agent_id="advisor",
            objective="Review",
            task_id="t1",
            run_id="run_agents_1",
            input_data={},
            execution_id="exec_adv_cached",
        )
    await ledger.save_artifact(
        Artifact(
            id="art_adv_cached",
            run_id="run_agents_1",
            task_id="t1",
            agent_execution_id="exec_adv_cached",
            type="validation_result",
            title="Workflow Advisor Deliverable",
            content={"verdict": "approve", "issue": "none", "reason": "Cached ok"},
        )
    )
    c_rec, c_data = await rt.execute_agent_loop(
        agent_id="advisor",
        objective="Review",
        task_id="t1",
        run_id="run_agents_1",
        input_data={},
        execution_id="exec_adv_cached",
    )
    assert c_rec.id == "exec_adv_cached" and c_data["verdict"] == "approve"

    advisor_verdict_queue: list[Any] = [
        {"verdict": "approve", "issue": "none", "reason": "Looks solid"},
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "job",
            "reason": "Need more quotes",
            "recovery_strategy": "Re-read JD",
        },
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "research",
            "reason": "Wrong stage",
            "recovery_strategy": "Do research",
        },
        {"verdict": "block", "issue": "unsafe_method", "reason": "Blocked"},
        RuntimeError("advisor llm crashed"),
    ]

    async def fake_run_loop(
        agent_id,
        objective,
        task_id,
        run_id,
        input_data,
        model_override,
        depth,
        ancestors,
        execution_id,
        parent_execution_id,
        recovery_context=None,
        messages_out=None,
        tools_override=None,
    ):
        rec = AgentExecution(
            id=execution_id,
            run_id=run_id,
            task_id=task_id,
            agent_id=agent_id,
            status="running",
            artifact_ids=[ev1.id] if agent_id != "advisor" else [],
            public_summary="Summary",
        )
        await ledger.save_agent_execution(rec)
        if agent_id == "advisor":
            nxt = advisor_verdict_queue.pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            return rec, nxt
        return rec, {"summary": "Job done", "evidence_ids": ["ev_1"], "nested": [{"source_ids": ["ev_1"]}]}

    monkeypatch.setattr(rt, "_run_agent_loop", fake_run_loop)

    ok_exec, ok_out = await rt.execute_agent_loop(
        agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={"count": 5}
    )
    assert ok_exec.status == "completed" and ok_out["summary"] == "Job done"

    with pytest.raises(runtime_support.AdvisorReviewError) as exc_rev:
        await rt.execute_agent_loop(
            agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={}
        )
    assert exc_rev.value.verdict == "revise"

    with pytest.raises(runtime_support.AdvisorReviewError) as exc_wrong_stage:
        await rt.execute_agent_loop(
            agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={}
        )
    assert exc_wrong_stage.value.verdict == "block"

    with pytest.raises(runtime_support.AdvisorReviewError) as exc_blk:
        await rt.execute_agent_loop(
            agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={}
        )
    assert exc_blk.value.verdict == "block"

    with pytest.raises(RuntimeError, match="Advisor review failed"):
        await rt.execute_agent_loop(
            agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={}
        )

    lost_ev = asyncio.Event()
    lost_ev.set()
    advisor_verdict_queue.append({"verdict": "approve", "issue": "none", "reason": "ok"})
    l_tok = runtime_support.current_lost_lease_var.set(lost_ev)
    try:
        with pytest.raises(RuntimeError, match="lease loss before advisor approval"):
            await rt.execute_agent_loop(
                agent_id="job-analysis", objective="Analyze JD", task_id="t1", run_id="run_agents_1", input_data={}
            )
    finally:
        runtime_support.current_lost_lease_var.reset(l_tok)

    with pytest.raises(ValueError, match="revisions 0 and 1"):
        await rt.review_final_output(
            run_id="run_agents_1", mode="static", objective="Obj", candidate={}, final_revision=2
        )

    ledger.runs["run_agents_1"] = make_run(status="cancelled")
    with pytest.raises(RuntimeError, match="lease loss before final advisor review"):
        await rt.review_final_output(
            run_id="run_agents_1", mode="static", objective="Obj", candidate={}, final_revision=0
        )
    ledger.runs["run_agents_1"] = make_run(status="running")
    await ledger.save_task(
        WorkflowTask(
            id="task_qgen_run_agen",
            run_id="run_agents_1",
            task_type="generation",
            name="Generate Questions",
            assigned_agent="interview-generation",
            status="completed",
        )
    )

    advisor_verdict_queue.append({"verdict": "approve", "issue": "none", "reason": "All good"})
    rev_ok = await rt.review_final_output(
        run_id="run_agents_1", mode="static", objective="Obj", candidate={"k": 1}, final_revision=0
    )
    assert rev_ok.verdict == "approve"

    with pytest.raises(RuntimeError, match="input changed within the same revision"):
        await rt.review_final_output(
            run_id="run_agents_1", mode="static", objective="Obj", candidate={"k": 2}, final_revision=0
        )

    ledger2 = InMemoryAgentLedger()
    ledger2.runs["run_fin_2"] = make_run("run_fin_2", status="running")
    await ledger2.save_task(
        WorkflowTask(
            id="task_qgen_run_fin_",
            run_id="run_fin_2",
            task_type="generation",
            name="Generate Questions",
            assigned_agent="interview-generation",
            status="completed",
        )
    )
    rt2 = runtime_module.AutonomousAgentRuntime(ledger=ledger2)

    async def fake_adv_exec(
        agent_id, objective, task_id, run_id, input_data, execution_id=None, **kwargs
    ):
        nxt = final_verdicts.pop(0)
        rec = AgentExecution(
            id=execution_id or "e_adv",
            run_id=run_id,
            task_id=task_id,
            agent_id="advisor",
            status=nxt.get("_status", "completed"),
        )
        return rec, {k: v for k, v in nxt.items() if not k.startswith("_")}

    monkeypatch.setattr(rt2, "execute_agent_loop", fake_adv_exec)
    final_verdicts = [
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "questions",
            "reason": "Need more variety",
            "recovery_strategy": "Broaden topics",
        }
    ]
    rev_q = await rt2.review_final_output(
        run_id="run_fin_2", mode="dynamic", objective="Obj", candidate={"v": 1}, final_revision=0
    )
    assert rev_q.verdict == "revise" and rev_q.target_stage == "questions"

    final_verdicts = [{"verdict": "approve", "issue": "none", "reason": "Ok"}]
    with pytest.raises(RuntimeError, match="Final deterministic output validation failed"):
        await rt2.review_final_output(
            run_id="run_fin_2",
            mode="dynamic",
            objective="Obj",
            candidate={"v": 2},
            deterministic_validation_failures=[{"metric": "m", "reason": "bad"}],
            final_revision=1,
        )

    ledger3 = InMemoryAgentLedger()
    ledger3.runs["run_fin_3"] = make_run("run_fin_3", status="running")
    rt3 = runtime_module.AutonomousAgentRuntime(ledger=ledger3)
    monkeypatch.setattr(rt3, "execute_agent_loop", fake_adv_exec)
    final_verdicts = [{"verdict": "block", "issue": "unsafe_method", "reason": "Blocked"}]
    with pytest.raises(runtime_support.AdvisorReviewError):
        await rt3.review_final_output(
            run_id="run_fin_3", mode="static", objective="Obj", candidate={"v": 1}, final_revision=0
        )

    ledger4 = InMemoryAgentLedger()
    ledger4.runs["run_fin_4"] = make_run("run_fin_4", status="running")
    rt4 = runtime_module.AutonomousAgentRuntime(ledger=ledger4)
    monkeypatch.setattr(rt4, "execute_agent_loop", fake_adv_exec)
    final_verdicts = [
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "plan",
            "reason": "Invalid for static",
            "recovery_strategy": "Replan",
        }
    ]
    with pytest.raises(runtime_support.AdvisorReviewError, match="invalid or unavailable revision target"):
        await rt4.review_final_output(
            run_id="run_fin_4", mode="static", objective="Obj", candidate={"v": 1}, final_revision=0
        )

    ledger5 = InMemoryAgentLedger()
    ledger5.runs["run_fin_5"] = make_run("run_fin_5", status="running")
    await ledger5.save_task(
        WorkflowTask(
            id="task_qgen_run_fin_",
            run_id="run_fin_5",
            task_type="generation",
            name="Generate Questions",
            assigned_agent="interview-generation",
            status="completed",
        )
    )
    import hashlib

    exec_id_5 = f"exec_final_review_{hashlib.sha256(b'run_fin_5:0').hexdigest()[:16]}"
    await ledger5.save_artifact(
        Artifact(
            id="art_prior_5",
            run_id="run_fin_5",
            task_id="task_final_review_run_fin__r0",
            agent_execution_id=exec_id_5,
            type="validation_result",
            title="Workflow Advisor Deliverable",
            content={
                "verdict": "revise",
                "issue": "incomplete",
                "target_stage": "questions",
                "reason": "Prior revise",
                "recovery_strategy": "Fix questions",
            },
            review_status="approved",
        )
    )
    rt5 = runtime_module.AutonomousAgentRuntime(ledger=ledger5)
    prior_rev = await rt5.review_final_output(
        run_id="run_fin_5", mode="static", objective="Obj", candidate={"v": 1}, final_revision=0
    )
    assert prior_rev.verdict == "revise"

    ledger5.reserve_conflict = True
    with pytest.raises(runtime_support.AdvisorReviewError, match="invalid or unavailable revision target"):
        await rt5.review_final_output(
            run_id="run_fin_5", mode="static", objective="Obj", candidate={"v": 1}, final_revision=0
        )


@pytest.mark.asyncio
async def test_run_agent_loop_middlewares_and_error_paths(monkeypatch):
    ledger = InMemoryAgentLedger()
    ledger.runs["run_mw_1"] = make_run("run_mw_1")
    rt = runtime_module.AutonomousAgentRuntime(ledger=ledger)
    dummy_model = GenericFakeChatModel(messages=iter([AIMessage(content="ok")]))

    captured_mw: list[Any] = []

    class FakeCompiledAgent:
        mode = "ok"

        async def ainvoke(self, inp):
            if FakeCompiledAgent.mode == "timeout":
                raise asyncio.TimeoutError()
            if FakeCompiledAgent.mode == "missing_structured":
                return {"messages": [AIMessage(content="no structured")]}
            if FakeCompiledAgent.mode == "dict_structured":
                return {
                    "structured_response": {"summary": "Dict summary", "verdict": "approve", "issue": "none", "reason": "ok"},
                    "messages": [
                        AIMessage(
                            content="done",
                            usage_metadata={"input_tokens": 12, "output_tokens": 8, "total_tokens": 20},
                        )
                    ],
                }
            activity_mw = captured_mw[2]
            intercept_mw = captured_mw[3]
            budget_mw = captured_mw[4]
            nudge_mw = captured_mw[5]

            await activity_mw.abefore_model({"messages": []})
            await activity_mw.aafter_model(
                {
                    "messages": [
                        AIMessage(
                            content="thinking",
                            tool_calls=[{"name": "read_source", "args": {"url": "https://a.test"}, "id": "tc1"}],
                            usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                        )
                    ]
                }
            )
            await activity_mw.aafter_model({"messages": [AIMessage(content="Reasoning text")]})
            await activity_mw.aafter_model({"messages": [AIMessage(content='{"ok": true}')]})

            disallowed_req = SimpleNamespace(tool_call={"name": "delegate_task", "args": {"target_agent_id": "x"}, "id": "tc_bad"})
            disallowed_res = await intercept_mw.awrap_tool_call(disallowed_req, lambda r: _async_val("nope"))
            assert isinstance(disallowed_res, ToolMessage) and disallowed_res.status == "error"

            lost_lease = asyncio.Event()
            lost_lease.set()
            l_tok = runtime_support.current_lost_lease_var.set(lost_lease)
            try:
                with pytest.raises(RuntimeError, match="Lease lost"):
                    await intercept_mw.awrap_tool_call(disallowed_req, lambda r: _async_val("nope"))
            finally:
                runtime_support.current_lost_lease_var.reset(l_tok)

            allowed_req = SimpleNamespace(tool_call={"name": "update_notes", "args": {"note_text": "hi"}, "id": "tc_ok"})
            allowed_res = await intercept_mw.awrap_tool_call(
                allowed_req, lambda r: _async_val(SimpleNamespace(content="Note recorded."))
            )
            assert allowed_res.content == "Note recorded."

            with pytest.raises(RuntimeError, match="tool boom"):
                await intercept_mw.awrap_tool_call(
                    allowed_req, lambda r: _raise_async(RuntimeError("tool boom"))
                )

            class FakeModelReq:
                def __init__(self, messages, tools):
                    self.messages = messages
                    self.tools = tools

                def override(self, **kwargs):
                    return FakeModelReq(
                        kwargs.get("messages", self.messages),
                        kwargs.get("tools", self.tools),
                    )

            mreq = FakeModelReq(
                [HumanMessage(content="go")],
                [SimpleNamespace(name="web_search"), SimpleNamespace(name="read_source")],
            )
            await budget_mw.awrap_model_call(mreq, lambda r: _async_val("normal"))

            active_clock = runtime_support.current_budget_clock_var.get()
            assert active_clock is not None
            orig_budget_s = active_clock.budget_s
            active_clock.budget_s = 1.0
            await budget_mw.awrap_model_call(mreq, lambda r: _async_val("finalize"))
            active_clock.budget_s = orig_budget_s

            nudge_calls = [0]

            async def nudge_handler(req):
                nudge_calls[0] += 1
                if nudge_calls[0] == 1:
                    return SimpleNamespace(result=[AIMessage(content="plain text no tool")])
                return SimpleNamespace(
                    result=[AIMessage(content="", tool_calls=[{"name": "JobAnalysisOutput", "args": {}, "id": "tc2"}])]
                )

            await nudge_mw.awrap_model_call(mreq, nudge_handler)
            assert nudge_calls[0] == 2

            class DoneModel(BaseModel):
                summary: str = "Structured ok"

            return {
                "structured_response": DoneModel(),
                "messages": [
                    AIMessage(
                        content="ok",
                        usage_metadata={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
                    )
                ],
            }

    def fake_create_agent(**kwargs):
        captured_mw.clear()
        captured_mw.extend(kwargs["middleware"])
        return FakeCompiledAgent()

    monkeypatch.setattr("src.agents.runtime.loop.create_agent", fake_create_agent)

    rec, out = await rt._run_agent_loop(
        agent_id="job-analysis",
        objective="Analyze JD",
        task_id="task_1",
        run_id="run_mw_1",
        input_data={"huge": "x" * 50000},
        model_override=dummy_model,
        depth=0,
        ancestors=None,
        execution_id="exec_mw_1",
        parent_execution_id=None,
        recovery_context=runtime_support.AgentRecoveryContext(
            attempt=1, previous_error="prev", alternative_strategy="try again", mode="recovery"
        ),
    )
    assert out["summary"] == "Structured ok"
    assert rec.budgets_used.tokens_in == 100

    FakeCompiledAgent.mode = "dict_structured"
    rec2, out2 = await rt._run_agent_loop(
        agent_id="advisor",
        objective="Review",
        task_id="task_final_review_run_mw_1_r0",
        run_id="run_mw_1",
        input_data={},
        model_override=dummy_model,
        depth=0,
        ancestors=None,
        execution_id="exec_mw_2",
        parent_execution_id=None,
        recovery_context=runtime_support.AgentRecoveryContext(
            attempt=2,
            previous_error="prev2",
            alternative_strategy="reflect",
            mode="reflection",
            permission_note="Only granted tools.",
        ),
    )
    assert out2["summary"] == "Dict summary"

    rec3, _ = await rt._run_agent_loop(
        agent_id="curriculum",
        objective="Graph",
        task_id="task_curr",
        run_id="run_mw_1",
        input_data={"curriculum_stage": "graph"},
        model_override=dummy_model,
        depth=0,
        ancestors=None,
        execution_id="exec_mw_3",
        parent_execution_id=None,
    )
    assert rec3.id == "exec_mw_3"

    rec4, _ = await rt._run_agent_loop(
        agent_id="interview-generation",
        objective="Questions",
        task_id="task_q",
        run_id="run_mw_1",
        input_data={"target_category": "debugging"},
        model_override=dummy_model,
        depth=0,
        ancestors=None,
        execution_id="exec_mw_4",
        parent_execution_id=None,
    )
    assert rec4.id == "exec_mw_4"

    FakeCompiledAgent.mode = "missing_structured"
    with pytest.raises(ValueError, match="failed to produce valid structured output"):
        await rt._run_agent_loop(
            agent_id="job-analysis",
            objective="Analyze",
            task_id="task_1",
            run_id="run_mw_1",
            input_data={},
            model_override=dummy_model,
            depth=0,
            ancestors=None,
            execution_id="exec_mw_5",
            parent_execution_id=None,
        )

    FakeCompiledAgent.mode = "timeout"
    with pytest.raises(runtime_support.AgentExecutionError, match="wall-time budget exceeded"):
        await rt._run_agent_loop(
            agent_id="job-analysis",
            objective="Analyze",
            task_id="task_1",
            run_id="run_mw_1",
            input_data={},
            model_override=dummy_model,
            depth=0,
            ancestors=None,
            execution_id="exec_mw_6",
            parent_execution_id=None,
        )


async def _async_val(val: Any):
    return val


async def _raise_async(exc: Exception):
    raise exc
