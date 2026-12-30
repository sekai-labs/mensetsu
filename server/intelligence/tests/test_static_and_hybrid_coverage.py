from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Send
from pydantic import BaseModel

import grpc
from src.agents import runtime as runtime_module
from src.contracts.v1 import (
    AgentExecution,
    Artifact,
    EvidenceProvenance,
    SourceLink,
    WorkflowProgress,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration import (
    dynamic_planning,
    hybrid_curriculum,
    hybrid_outputs,
    hybrid_planning,
    hybrid_questions,
    hybrid_revision,
    static_curriculum,
    static_input,
    static_outputs,
    static_questions,
    static_research,
    static_support,
    static_synthesis,
    static_workflow,
)
from src.orchestration.common import evidence as common_evidence
from src.orchestration.common import merges as common_merges
from src.orchestration.common import persistence as common_persistence
from src.orchestration.common import task_runner as common_task_runner
from src.orchestration.dynamic_state import DynamicWorkflowState
from src.orchestration.hybrid_support import HybridWorkflowState
from src.orchestration.static_support import QUESTION_CATEGORIES, StaticWorkflowState


@pytest.fixture(autouse=True)
def instant_task_runner_sleep(monkeypatch):
    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(common_task_runner.asyncio, "sleep", no_sleep)


class FakeDB:
    def __init__(self) -> None:
        self.tables: dict[str, dict[str, dict[str, Any]]] = {}
        self.queries: list[tuple[str, dict[str, Any] | None]] = []
        self.fail_on_table: str | None = None
        self.fail_on_record_prefix: str | None = None

    async def execute_query(self, query: str, vars: dict[str, Any] | None = None):
        self.queries.append((query, vars))
        upsert_match = re.search(r"UPSERT\s+type::record\('([^']+)',\s*\$rec_id\)", query)
        if upsert_match:
            table = upsert_match.group(1)
            rec_id = str((vars or {}).get("rec_id", ""))
            if self.fail_on_table == table:
                raise RuntimeError(f"db write failure on {table}")
            if self.fail_on_record_prefix and rec_id.startswith(self.fail_on_record_prefix):
                raise RuntimeError(f"db write failure on {rec_id}")
            self.tables.setdefault(table, {})[rec_id] = dict(vars or {})
            return [{"status": "OK", "result": [dict(vars or {})]}]
        select_match = re.search(r"SELECT\s+\*\s+FROM\s+([a-zA-Z0-9_]+)", query)
        if select_match:
            table = select_match.group(1)
            rows = list(self.tables.get(table, {}).values())
            return [{"status": "OK", "result": rows}]
        return [{"status": "OK", "result": []}]


class FakeLedger:
    def __init__(self, db: FakeDB | None = None) -> None:
        self.db = db or FakeDB()
        self.tasks: dict[tuple[str, str], WorkflowTask] = {}
        self.artifacts: dict[str, list[Artifact]] = {}
        self.runs: dict[str, WorkflowRun] = {}
        self.events: list[dict[str, Any]] = []
        self.logs: list[dict[str, Any]] = []
        self.attempts: dict[tuple[str, str], int] = {}
        self.transition_result: bool = True
        self.swept_runs: list[tuple[str, str]] = []
        self.fail_update_run: bool = False

    async def get_task(self, run_id: str, task_id: str) -> WorkflowTask | None:
        return self.tasks.get((run_id, task_id))

    async def save_task(self, task: WorkflowTask) -> None:
        self.tasks[(task.run_id, task.id)] = task.model_copy(deep=True)

    async def list_tasks_for_run(self, run_id: str) -> list[WorkflowTask]:
        return [
            t.model_copy(deep=True)
            for (rid, _tid), t in self.tasks.items()
            if rid == run_id
        ]

    async def next_task_attempt(self, run_id: str, task_id: str) -> int:
        key = (run_id, task_id)
        self.attempts[key] = self.attempts.get(key, 0) + 1
        return self.attempts[key]

    async def save_artifact(self, artifact: Artifact) -> None:
        items = self.artifacts.setdefault(artifact.run_id, [])
        items = [a for a in items if a.id != artifact.id]
        items.append(artifact.model_copy(deep=True))
        self.artifacts[artifact.run_id] = items

    async def list_artifacts_for_run(self, run_id: str) -> list[Artifact]:
        return [a.model_copy(deep=True) for a in self.artifacts.get(run_id, [])]

    async def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        run = self.runs.get(run_id)
        return run.model_copy(deep=True) if run else None

    async def update_workflow_run(self, run_id: str, updates: dict[str, Any]) -> None:
        if self.fail_update_run:
            raise RuntimeError("update_workflow_run failed")
        run = self.runs.get(run_id)
        if run is not None:
            self.runs[run_id] = run.model_copy(update=updates)

    async def transition_workflow_run_status(
        self,
        run_id: str,
        to_status: str,
        from_statuses: tuple[str, ...] = ("pending", "running"),
        updates: dict[str, Any] | None = None,
    ) -> bool:
        if not self.transition_result:
            return False
        run = self.runs.get(run_id)
        if run is not None:
            if run.status not in from_statuses:
                return False
            merged = {"status": to_status, **(updates or {})}
            self.runs[run_id] = run.model_copy(update=merged)
        return True

    async def refresh_run_progress(self, run_id: str) -> WorkflowProgress:
        tasks = await self.list_tasks_for_run(run_id)
        completed = sum(1 for t in tasks if t.status == "completed")
        total = max(len(tasks), 1)
        return WorkflowProgress(
            total_tasks=total,
            completed=completed,
            percentage=int(completed * 100 / total),
        )

    async def sweep_run_to_terminal(self, run_id: str, reason: str = "") -> None:
        self.swept_runs.append((run_id, reason))

    async def append_event_transactional(self, **kwargs: Any) -> dict[str, Any]:
        self.events.append(kwargs)
        return kwargs

    async def append_execution_log(self, **kwargs: Any) -> None:
        self.logs.append(kwargs)


def make_run(run_id: str = "run12345678", status: str = "running", plan_revision: int = 1) -> WorkflowRun:
    return WorkflowRun(
        id=run_id,
        workflow_id="wf_static",
        workflow_name="Static",
        workspace_id="ws12345678",
        user_id="user_1",
        type="static",
        status=status,
        plan_revision=plan_revision,
        started_at=datetime.now(timezone.utc) - timedelta(seconds=5),
    )


def make_execution(agent_id: str, run_id: str = "run12345678", task_id: str = "task_1") -> AgentExecution:
    return AgentExecution(
        id=f"exec_{agent_id}_{task_id}",
        run_id=run_id,
        task_id=task_id,
        agent_id=agent_id,
        status="completed",
        public_summary=f"{agent_id} completed",
    )


def make_evidence_artifact(
    artifact_id: str = "ev_1",
    run_id: str = "run12345678",
    task_id: str = "task_company_run12345",
    title: str = "Engineering Blog",
    url: str = "https://acme.example.com/eng",
    snippet: str = "Acme runs distributed Rust and Python services on Kubernetes.",
    with_evidence: bool = True,
    evidence_title: str | None = None,
) -> Artifact:
    ev = (
        EvidenceProvenance(
            source_url=url,
            title=title if evidence_title is None else evidence_title,
            retrieved_at=datetime.now(timezone.utc),
            snippet=snippet,
            confidence=0.95,
        )
        if with_evidence
        else None
    )
    return Artifact(
        id=artifact_id,
        run_id=run_id,
        task_id=task_id,
        agent_execution_id="exec_1",
        type="evidence",
        title=title,
        source_links=[SourceLink(title=title, url=url)],
        evidence=ev,
        content={"snippet": snippet},
        review_status="approved",
    )


def make_valid_skills(count: int = 12) -> list[dict[str, Any]]:
    categories = ["backend", "systems", "architecture", "data"]
    return [
        {
            "name": f"Skill {i}",
            "slug": f"skill-{i}",
            "category": categories[i % len(categories)],
            "candidate_status": "missing" if i < 6 else "verified",
            "importance": "high" if i < 6 else "medium",
        }
        for i in range(1, count + 1)
    ]


def make_valid_relations(skills: list[dict[str, Any]], count: int = 11) -> list[dict[str, Any]]:
    return [
        {
            "source": skills[i]["name"],
            "target": skills[i + 1]["name"],
            "relation_type": "prerequisite",
        }
        for i in range(count)
    ]


def make_valid_units(skills: list[dict[str, Any]], count: int = 6) -> list[dict[str, Any]]:
    return [
        {
            "skill": skills[i]["name"],
            "title": f"Mastering {skills[i]['name']}",
            "prerequisites": [skills[i - 1]["name"]] if i > 0 else [],
            "estimated_minutes": 45,
            "summary": f"Deep dive into {skills[i]['name']}",
            "deep_dive_markdown": f"## {skills[i]['name']}\nDetailed engineering study guide.",
            "sessions": [
                {
                    "session_id": f"s_{i}_1",
                    "title": "Fundamentals",
                    "estimated_minutes": 20,
                    "focus_area": "Core design",
                    "content_markdown": "Session notes",
                }
            ],
        }
        for i in range(count)
    ]


def make_valid_questions(
    skills: list[dict[str, Any]],
    per_category: int = 15,
    categories: tuple[str, ...] = QUESTION_CATEGORIES,
    raw_format: bool = False,
) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    difficulties = ["easy", "medium", "hard"]
    idx = 0
    for cat in categories:
        for i in range(per_category):
            idx += 1
            skill_name = skills[(idx - 1) % len(skills)]["name"]
            if raw_format:
                questions.append(
                    {
                        "question": f"Design and evaluate {cat} scenario number {idx} for production?",
                        "difficulty": difficulties[i % 3],
                        "skills_tested": [skill_name],
                        "interviewer_intent": f"Assess {cat} mastery.",
                        "answer_outline": ["Clarify requirements", "Discuss tradeoffs"],
                        "expected_signals": ["Mentions failure modes", "Quantifies latency"],
                        "pitfalls": ["Ignores backpressure"],
                        "follow_ups": ["How would you observe regressions?"],
                    }
                )
            else:
                questions.append(
                    {
                        "id": f"q_ws12345678_{idx}",
                        "category": cat,
                        "question": f"Design and evaluate {cat} scenario number {idx} for production?",
                        "difficulty": difficulties[i % 3],
                        "skills_tested": [skill_name],
                        "interviewer_intent": f"Assess {cat} mastery.",
                        "answer_outline": ["Clarify requirements", "Discuss tradeoffs"],
                        "strong_answer_rubric": ["Mentions failure modes", "Quantifies latency"],
                        "common_weaknesses": ["Ignores backpressure"],
                        "follow_up_questions": ["How would you observe regressions?"],
                    }
                )
    return questions


def make_valid_company(evidence_ids: list[str]) -> dict[str, Any]:
    return {
        "summary": "Acme builds distributed cloud infrastructure.",
        "engineering_culture": ["Blameless postmortems", "RFC-driven design"],
        "tech_stack": [
            {"name": "Rust", "category": "language", "evidence_ids": evidence_ids[:1]},
            {"name": "SurrealDB", "category": "database", "evidence_ids": evidence_ids[:1]},
        ],
        "claims": [
            {
                "statement": "Acme runs distributed Rust services.",
                "category": "architecture",
                "confidence": 0.9,
                "evidence_ids": evidence_ids[:1],
            },
            {
                "statement": "Unlinked claim skipped when provenance missing.",
                "category": "culture",
                "confidence": 0.8,
                "evidence_ids": evidence_ids[1:2] if len(evidence_ids) > 1 else evidence_ids[:1],
            },
        ],
        "sources": ["https://acme.example.com/eng"],
    }


def make_static_state(
    run_id: str = "run12345678",
    workspace_id: str = "ws12345678",
    **overrides: Any,
) -> StaticWorkflowState:
    base: dict[str, Any] = {
        "run_id": run_id,
        "workspace_id": workspace_id,
        "user_id": "user_1",
        "company_name": "Acme Corp",
        "role_title": "Staff Backend Engineer",
        "company_urls": ["https://acme.example.com"],
        "resume_text": "Experienced Rust and Python distributed systems engineer.",
        "job_description": "Build low-latency backend services in Rust and Python.",
    }
    base.update(overrides)
    return StaticWorkflowState(**base)


def make_hybrid_state(
    run_id: str = "run12345678",
    workspace_id: str = "ws12345678",
    **overrides: Any,
) -> HybridWorkflowState:
    base: dict[str, Any] = {
        "run_id": run_id,
        "workspace_id": workspace_id,
        "user_id": "user_1",
        "company_name": "Acme Corp",
        "role_title": "Staff Backend Engineer",
        "company_urls": ["https://acme.example.com"],
        "resume_text": "Experienced Rust and Python distributed systems engineer.",
        "job_description": "Build low-latency backend services in Rust and Python.",
        "user_prompt": "Focus on distributed consensus and latency.",
    }
    base.update(overrides)
    return HybridWorkflowState(**base)


class SamplePydanticPayload(BaseModel):
    statement: str
    category: str
    confidence: float


def test_common_persistence_record_builders():
    assert common_persistence.to_mapping({"a": 1}) == {"a": 1}
    model = SamplePydanticPayload(statement="s", category="c", confidence=0.8)
    assert common_persistence.to_mapping(model)["statement"] == "s"
    with pytest.raises(TypeError, match="Expected a mapping"):
        common_persistence.to_mapping(123)

    res = common_persistence.resume_record(
        "ws1",
        "raw cv",
        {
            "candidate_name": "Ada",
            "summary": "Systems eng",
            "extracted_skills": [{"name": "Rust"}, {"name": "Go"}],
            "experience_highlights": ["Built RPC layer"],
        },
    )
    assert res["parsed_skills"] == ["Rust", "Go"]
    assert common_persistence.resume_record("ws1", "raw", None)["parsed_skills"] == []

    jd = common_persistence.job_description_record(
        "ws1",
        "Staff Eng",
        "jd text",
        {
            "role_summary": "Lead platform",
            "requirements": [{"skill": "Rust", "level": "expert"}],
            "responsibilities": ["Architect APIs"],
        },
        strict_role_summary=True,
    )
    assert jd["technical_skills"] == ["Rust"]
    assert jd["role_summary"] == "Lead platform"

    with pytest.raises(KeyError):
        common_persistence.job_description_record("ws1", "Staff", "jd", {}, strict_role_summary=True)
    jd_non_strict = common_persistence.job_description_record("ws1", "Staff", "jd", None)
    assert jd_non_strict["role_summary"] == ""

    ev_art = make_evidence_artifact("ev_42", evidence_title="")
    src_id, src_fields = common_persistence.source_record("ws1", ev_art)
    assert src_id == "src_ev_42"
    assert src_fields["title"] == "Engineering Blog"
    assert src_fields["domain"] == "acme.example.com"

    comp = common_persistence.company_research_record(
        "ws1",
        "Acme",
        {"summary": "Cloud", "claims": [{"statement": "x"}], "sources": ["u"]},
    )
    assert "claims" not in comp["dossier"]
    assert "sources" not in comp["dossier"]

    clm_id, clm_fields = common_persistence.claim_record(
        "ws1", "run12345678", 0, model, ("src_ev_42", "https://acme.example.com", "snip")
    )
    assert clm_id == "clm_run12345_1"
    assert clm_fields["claim_type"] == "c"

    match = common_persistence.match_analysis_record(
        "ws1",
        {
            "overall_match_ratio": 0.85,
            "strengths": [{"skill": "Rust"}],
            "gaps": [{"skill": "K8s"}],
            "risks": ["Scale"],
            "wording_improvements": [
                {"original_bullet": "Did X", "improved_bullet": "Delivered X", "rationale": "Impact"}
            ],
        },
    )
    assert match["wording_improvements"][0]["original_text"] == "Did X"
    assert match["wording_improvements"][0]["suggested_revision"] == "Delivered X"

    sk_id, sk_fields = common_persistence.skill_record(
        "ws12345678",
        {
            "name": "Rust",
            "slug": "rust",
            "category": "lang",
            "candidate_status": "verified",
            "importance": "high",
        },
    )
    assert sk_id == "skill_rust_ws123456"
    assert sk_fields["slug"] == "rust"

    rel_id, rel_fields = common_persistence.skill_relation_record(
        "ws12345678", {"source": "Async Rust", "target": "Tokio Runtime", "relation_type": "prereq"}
    )
    assert rel_id == "rel_async-rust_tokio-runtime_ws123456"
    assert rel_fields["workspace_id"] == "ws12345678"

    lu_id, lu_fields = common_persistence.learning_unit_record(
        "ws1",
        0,
        {
            "skill": "Rust",
            "title": "Rust Unit",
            "summary": "Sum",
            "deep_dive_markdown": "MD",
            "sessions": [{"title": "S1", "content": "C1", "summary": "Sum1"}],
        },
    )
    assert lu_id == "lu_ws1_1"
    assert lu_fields["chapters"][0]["id"] == "ses_1"
    assert lu_fields["chapters"][0]["content"] == "C1"

    _, lu_no_sessions = common_persistence.learning_unit_record(
        "ws1", 1, {"skill": "Go", "title": "Go Unit", "summary": "Sum", "deep_dive_markdown": "MD"}
    )
    assert lu_no_sessions["chapters"] is None

    iq_id, iq_fields = common_persistence.interview_question_record(
        "ws1",
        0,
        {
            "id": "custom_q",
            "category": "debugging",
            "question": "Debug latency?",
            "difficulty": "hard",
            "expected_signals": ["p99"],
            "pitfalls": ["guessing"],
            "follow_ups": ["next?"],
        },
        include_id_field=True,
    )
    assert iq_id == "custom_q"
    assert iq_fields["id"] == "custom_q"
    assert iq_fields["strong_answer_rubric"] == ["p99"]


def test_common_evidence_and_merges():
    non_ev = Artifact(
        id="a0", run_id="r1", type="finding", title="Finding", content={"x": 1}
    )
    ev1 = make_evidence_artifact("ev1", title="Art Title 1", evidence_title="Ev Title 1")
    ev2 = make_evidence_artifact("ev2", title="Art Title 2", evidence_title="")
    ev3 = make_evidence_artifact("ev3", title="Art Title 3", with_evidence=False)
    ev4 = Artifact(
        id="ev4",
        run_id="r1",
        type="evidence",
        title="Plain String Content",
        source_links=[],
        evidence=None,
        content="raw snippet text",
    )

    cites_all = common_evidence.build_evidence_citations(
        [non_ev, ev1, ev2, ev3, ev4], prefer_evidence_title=True
    )
    assert [c["id"] for c in cites_all] == ["ev1", "ev2", "ev3", "ev4"]
    assert cites_all[0]["title"] == "Ev Title 1"
    assert cites_all[1]["title"] == "Art Title 2"
    assert cites_all[2]["url"] == "https://acme.example.com/eng"
    assert cites_all[3]["snippet"] == "raw snippet text"
    assert cites_all[3]["url"] == ""

    cites_req = common_evidence.build_evidence_citations(
        [non_ev, ev1, ev2, ev3, ev4], require_evidence=True, limit=1
    )
    assert len(cites_req) == 1
    assert cites_req[0]["id"] == "ev1"

    assert common_merges.merge_completed(["a", "b"], ["b", "c"]) == ["a", "b", "c"]
    assert common_merges.merge_completed(None, ["x"]) == ["x"]
    assert common_merges.merge_results({"a": 1, "b": 2}, {"b": None, "c": 3}) == {"a": 1, "c": 3}
    assert common_merges.merge_dict(
        {"a": {"x": 1, "y": 2}, "b": 10}, {"a": {"y": 3, "z": 4}, "b": None, "c": 5}
    ) == {"a": {"x": 1, "y": 3, "z": 4}, "c": 5}


@pytest.mark.asyncio
async def test_static_support_helpers(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    support = static_support.build_support(ledger, ledger.db)
    state = make_static_state(jd_url="https://acme.example.com/jobs/1")

    support.check_lease()

    progress_calls: list[tuple[str, str, int]] = []

    async def fake_update_progress(workspace_id: str, phase: str, percent: int, db=None, **kw):
        progress_calls.append((workspace_id, phase, percent))
        if phase == "fail_ws":
            raise RuntimeError("ws progress error")

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)

    await support.set_phase(state, "researching", 30)
    assert progress_calls[-1] == ("ws12345678", "researching", 30)

    ledger.fail_update_run = True
    await support.set_phase(state, "fail_ws", 40)
    ledger.fail_update_run = False

    assert await support.completed_task_deliverable("run12345678", "t1", "finding") is None
    t_old = datetime.now(timezone.utc) - timedelta(seconds=10)
    t_new = datetime.now(timezone.utc)
    await ledger.save_artifact(
        Artifact(
            id="a_old",
            run_id="run12345678",
            task_id="t1",
            agent_execution_id="e1",
            type="finding",
            title="Old",
            content={"v": 1},
            created_at=t_old,
        )
    )
    await ledger.save_artifact(
        Artifact(
            id="a_new",
            run_id="run12345678",
            task_id="t1",
            agent_execution_id="e2",
            type="finding",
            title="New",
            content={"v": 2},
            created_at=t_new,
        )
    )
    assert await support.completed_task_deliverable("run12345678", "t1", "finding") == {"v": 2}

    norm_task = WorkflowTask(
        id="task_normalize_run12345",
        run_id="run12345678",
        task_type="normalization",
        name="Normalize",
        assigned_agent="job-analysis",
        status="completed",
        output_data={"job_description_text": "Restored JD"},
    )
    assert await support.restored_job_description_text("run12345678", norm_task) == "Restored JD"
    empty_norm = norm_task.model_copy(update={"output_data": {}})
    with pytest.raises(RuntimeError, match="not recoverable"):
        await support.restored_job_description_text("run12345678", empty_norm)

    monkeypatch.setattr("src.fetcher.ssrf_client.reject_placeholder_domain", lambda url: None)
    monkeypatch.setattr(
        "src.fetcher.ssrf_client.validate_url_for_ssrf",
        AsyncMock(return_value=None),
    )

    class FakeFetcher:
        def __init__(self, timeout_seconds: float = 15.0) -> None:
            self.timeout_seconds = timeout_seconds

        async def fetch_document(self, url: str):
            if "fail" in url:
                return SimpleNamespace(
                    markdown="",
                    access_status="blocked",
                    title="Blocked",
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                )
            return SimpleNamespace(
                markdown="Build distributed Rust services at scale.",
                access_status="success",
                title="Staff JD",
                retrieved_at=datetime.now(timezone.utc).isoformat(),
            )

    monkeypatch.setattr("src.fetcher.reader.SafeReaderFetcher", FakeFetcher)

    text, ev_id = await support.fetch_job_description(state, "task_norm")
    assert "Rust services" in text
    assert ev_id == "art_jd_run12345"
    assert any(e["event_type"] == "evidence.saved" for e in ledger.events)

    bad_state = make_static_state(jd_url="https://acme.example.com/jobs/fail")
    with pytest.raises(ValueError, match="could not be read"):
        await support.fetch_job_description(bad_state, "task_norm")


@pytest.mark.asyncio
async def test_static_input_node_branches(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    support = static_support.build_support(ledger, ledger.db)
    normalize_node = static_input.build_input_nodes(support)

    async def fake_update_progress(**kwargs):
        return None

    async def fake_parse_resume(workspace_id: str, resume_text: str, db_client=None):
        return {
            "candidate_name": "Ada",
            "summary": "Backend engineer",
            "raw_text": resume_text,
            "extracted_skills": [{"name": "Rust"}],
        }

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)
    monkeypatch.setattr("src.generation.resume.parse_resume_activity", fake_parse_resume)

    default_state = make_static_state(resume_text="   ", job_description="", jd_url="https://acme.example.com/jd")
    fetched_called = False

    async def fake_fetch_jd(s: StaticWorkflowState, tid: str) -> tuple[str, str]:
        nonlocal fetched_called
        fetched_called = True
        return "Fetched JD content", "art_jd_run12345"

    support.fetch_job_description = fake_fetch_jd
    normalize_node = static_input.build_input_nodes(support)
    res = await normalize_node(default_state)
    assert fetched_called
    assert "Candidate applying for" in res["resume_text"]
    assert res["job_description"] == "Fetched JD content"

    reused = await normalize_node(make_static_state(resume_text="", job_description=""))
    assert reused["parsed_resume"]["candidate_name"] == "Ada"
    assert reused["job_description"] == "Fetched JD content"

    norm_task = await ledger.get_task("run12345678", "task_normalize_run12345")
    assert norm_task is not None
    norm_task.output_data = {}
    await ledger.save_task(norm_task)

    async def fake_load_none(ws_id: str, db_client=None):
        return None

    monkeypatch.setattr("src.generation.resume.load_parsed_resume", fake_load_none)
    with pytest.raises(RuntimeError, match="parsed CV is not recoverable"):
        await normalize_node(make_static_state())

    ledger2 = FakeLedger()
    ledger2.runs["run22222222"] = make_run("run22222222")
    support2 = static_support.build_support(ledger2, ledger2.db)
    norm_node2 = static_input.build_input_nodes(support2)

    class FakeChannel:
        async def close(self):
            return None

    class FakeRpcError(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "storage down"

    class FakeStub:
        mode = "ok"

        def __init__(self, channel):
            self.channel = channel

        async def GetResumeDownloadUrl(self, req, metadata=None, timeout=10.0):
            if FakeStub.mode == "rpc_err":
                raise FakeRpcError()
            return SimpleNamespace(
                url="https://s3.acme.test/bucket/cv.pdf",
                filename="cv.pdf",
                size_bytes=8,
            )

    monkeypatch.setattr(grpc.aio, "insecure_channel", lambda ep: FakeChannel())
    monkeypatch.setattr(
        "src.grpc.v1.resume_storage_pb2_grpc.ResumeStorageServiceStub", FakeStub
    )
    monkeypatch.setattr("src.orchestration.auth.get_internal_token", lambda: "tok_123")
    monkeypatch.setenv("API_GRPC_ENDPOINT", "https://api.local:50052")
    monkeypatch.setenv("S3_DOWNLOAD_ALLOWED_ORIGIN", "https://s3.acme.test")

    class FakeStreamResponse:
        def __init__(self, status_code: int, chunks: list[bytes]):
            self.status_code = status_code
            self._chunks = chunks

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def aiter_bytes(self):
            for c in self._chunks:
                yield c

    stream_behavior = {"status": 200, "chunks": [b"%PDF", b"1234"]}

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, method: str, url: str):
            return FakeStreamResponse(stream_behavior["status"], stream_behavior["chunks"])

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(
        "src.generation.documents.extract_resume_pdf_bytes",
        lambda data, filename=None: f"Extracted from {filename}: {len(data)} bytes",
    )

    pdf_state = make_static_state(
        run_id="run22222222",
        resume_text="",
        resume_upload_id="up_1",
        resume_filename="my_cv.pdf",
    )
    pdf_res = await norm_node2(pdf_state)
    assert "Extracted from my_cv.pdf" in pdf_res["resume_text"]

    ledger3 = FakeLedger()
    support3 = static_support.build_support(ledger3, ledger3.db)
    norm_node3 = static_input.build_input_nodes(support3)
    FakeStub.mode = "rpc_err"
    monkeypatch.setenv("API_GRPC_ENDPOINT", "http://api.local:50052")
    with pytest.raises(RuntimeError, match="Resume storage gRPC error"):
        await norm_node3(make_static_state(run_id="run33333333", resume_upload_id="up_1"))

    FakeStub.mode = "ok"
    monkeypatch.setenv("S3_DOWNLOAD_ALLOWED_ORIGIN", "")
    with pytest.raises(ValueError, match="S3_DOWNLOAD_ALLOWED_ORIGIN is unset"):
        await norm_node3(make_static_state(run_id="run33333334", resume_upload_id="up_1"))

    monkeypatch.setenv("S3_DOWNLOAD_ALLOWED_ORIGIN", "https://other.origin")
    with pytest.raises(ValueError, match="does not strictly match"):
        await norm_node3(make_static_state(run_id="run33333335", resume_upload_id="up_1"))

    monkeypatch.setenv("S3_DOWNLOAD_ALLOWED_ORIGIN", "https://s3.acme.test")
    stream_behavior["status"] = 403
    with pytest.raises(RuntimeError, match="HTTP 403"):
        await norm_node3(make_static_state(run_id="run33333336", resume_upload_id="up_1"))

    stream_behavior["status"] = 200
    stream_behavior["chunks"] = [b"x" * (5 * 1024 * 1024 + 1)]
    with pytest.raises(ValueError, match="exceeds"):
        await norm_node3(make_static_state(run_id="run33333337", resume_upload_id="up_1"))

    stream_behavior["chunks"] = [b"short"]
    with pytest.raises(ValueError, match="does not match declared size"):
        await norm_node3(make_static_state(run_id="run33333338", resume_upload_id="up_1"))


@pytest.mark.asyncio
async def test_static_research_and_synthesis_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    await ledger.save_artifact(make_evidence_artifact("art_jd_run12345"))
    support = static_support.build_support(ledger, ledger.db)
    company_node, job_node, tech_node = static_research.build_research_nodes(support)
    synth_node = static_synthesis.build_synthesis_nodes(support)

    async def fake_update_progress(**kwargs):
        return None

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)

    call_counts: dict[str, int] = {}

    class ModelOutput(BaseModel):
        summary: str

    async def fake_execute_loop(
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        recovery_context=None,
        **kwargs,
    ):
        call_counts[agent_id] = call_counts.get(agent_id, 0) + 1
        if agent_id == "company-research" and call_counts[agent_id] == 1:
            raise ValueError("transient schema mismatch")
        if agent_id == "job-analysis":
            assert "job_description_source" in input_data
            return make_execution(agent_id, run_id, task_id), ModelOutput(summary="job model")
        if agent_id == "technical-research":
            return make_execution(agent_id, run_id, task_id), {"topics": [{"name": "Raft"}]}
        if agent_id == "evidence-evaluator":
            return make_execution(agent_id, run_id, task_id), ModelOutput(summary="match ok")
        return make_execution(agent_id, run_id, task_id), {"summary": "company ok"}

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_execute_loop)

    state = make_static_state(jd_url="https://acme.example.com/jd")
    comp_res = await company_node(state)
    assert comp_res["research_results"]["company"] == {"summary": "company ok"}
    assert call_counts["company-research"] == 2

    job_res = await job_node(state)
    assert job_res["research_results"]["job"] == {"summary": "job model"}

    tech_res = await tech_node(state)
    assert tech_res["research_results"]["tech"] == {"topics": [{"name": "Raft"}]}

    await ledger.save_artifact(
        Artifact(
            id="art_comp_deliverable",
            run_id="run12345678",
            task_id="task_company_run12345",
            agent_execution_id="exec_c",
            type="research_report",
            title="Company",
            content={"restored": "company"},
        )
    )
    await ledger.save_artifact(
        Artifact(
            id="art_job_deliverable",
            run_id="run12345678",
            task_id="task_job_run12345",
            agent_execution_id="exec_j",
            type="finding",
            title="Job",
            content={"restored": "job"},
        )
    )
    await ledger.save_artifact(
        Artifact(
            id="art_tech_deliverable",
            run_id="run12345678",
            task_id="task_tech_run12345",
            agent_execution_id="exec_t",
            type="research_report",
            title="Tech",
            content={"restored": "tech"},
        )
    )
    assert (await company_node(state))["research_results"]["company"] == {"restored": "company"}
    assert (await job_node(state))["research_results"]["job"] == {"restored": "job"}
    assert (await tech_node(state))["research_results"]["tech"] == {"restored": "tech"}

    with pytest.raises(ValueError, match="job analysis did not produce"):
        await synth_node(make_static_state(research_results={"company": {}}))
    with pytest.raises(ValueError, match="neither company research nor technical research"):
        await synth_node(make_static_state(research_results={"job": {}}))

    synth_state = make_static_state(
        research_results={"job": {"requirements": []}, "tech": {"topics": []}}
    )
    synth_res = await synth_node(synth_state)
    assert synth_res["match_analysis"] == {"summary": "match ok"}

    await ledger.save_artifact(
        Artifact(
            id="art_synth_val",
            run_id="run12345678",
            task_id="task_synth_run12345",
            agent_execution_id="exec_s",
            type="validation_result",
            title="Validation",
            content={"restored": "match"},
        )
    )
    reused_synth = await synth_node(make_static_state())
    assert reused_synth["match_analysis"] == {"restored": "match"}

    async def always_fail(**kwargs):
        raise ValueError("persistent failure")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", always_fail)
    fail_ledger = FakeLedger()
    fail_support = static_support.build_support(fail_ledger, fail_ledger.db)
    f_comp, f_job, f_tech = static_research.build_research_nodes(fail_support)
    f_synth = static_synthesis.build_synthesis_nodes(fail_support)
    fail_state = make_static_state(run_id="run99999999")
    assert "company" in (await f_comp(fail_state))["missing_research"]
    assert "tech" in (await f_tech(fail_state))["missing_research"]
    with pytest.raises(ValueError, match="persistent failure"):
        await f_job(fail_state)
    with pytest.raises(ValueError, match="persistent failure"):
        await f_synth(
            make_static_state(
                run_id="run99999999",
                research_results={"job": {"r": 1}, "company": {"c": 1}},
            )
        )


@pytest.mark.asyncio
async def test_static_curriculum_and_questions_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    await ledger.save_artifact(make_evidence_artifact("ev_1"))
    support = static_support.build_support(ledger, ledger.db)
    curr_node = static_curriculum.build_curriculum_nodes(support)
    qgen_node, qval_node, qval_cond = static_questions.build_question_nodes(support)

    async def fake_update_progress(**kwargs):
        return None

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)

    skills = make_valid_skills(12)
    for s in skills:
        s["candidate_status"] = "verified"
    skills[0]["candidate_status"] = "missing"
    relations = make_valid_relations(skills, 11)

    async def fake_exec_curr(
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        recovery_context=None,
        **kwargs,
    ):
        if agent_id == "curriculum" and input_data.get("curriculum_stage") == "graph":
            return make_execution(agent_id, run_id, task_id), {
                "skills": skills,
                "relations": relations,
                "summary": "Graph built.",
            }
        if agent_id == "curriculum":
            batch_units = [
                {
                    "skill": s["name"],
                    "title": f"Unit {s['name']}",
                    "summary": "Summary",
                    "deep_dive_markdown": "Content",
                }
                for s in input_data["target_skills"]
            ]
            return make_execution(agent_id, run_id, task_id), {"learning_units": batch_units}
        cat = input_data["target_category"]
        part = input_data["batch_part"]
        count = input_data["count"]
        qs = [
            {
                "question": f"Explain {cat} part {part} question {i} architecture in detail?",
                "difficulty": "medium",
                "skills_tested": [skills[0]["name"]],
                "interviewer_intent": "Assess depth",
                "answer_outline": ["Step 1"],
                "expected_signals": ["Signal 1"],
                "pitfalls": ["Pitfall 1"],
                "follow_ups": ["Follow up 1"],
            }
            for i in range(count)
        ]
        return make_execution(agent_id, run_id, task_id), {"questions": qs}

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_exec_curr)

    state = make_static_state(
        match_analysis={"gaps": [{"skill": "Skill 1"}]},
        research_results={
            "job": {"requirements": [{"skill": "Skill 1"}]},
            "tech": {"topics": [{"name": "Distributed Systems"}]},
            "company": {"engineering_culture": ["Ownership"]},
        },
    )
    curr_res = await curr_node(state)
    assert len(curr_res["curriculum"]["learning_units"]) == 6

    await ledger.save_artifact(
        Artifact(
            id="art_curr_saved",
            run_id="run12345678",
            task_id="task_curriculum_run12345",
            agent_execution_id="exec_c",
            type="research_report",
            title="Curriculum Report",
            content={"skills": skills, "relations": relations, "learning_units": []},
        )
    )
    reused_curr = await curr_node(make_static_state())
    assert len(reused_curr["curriculum"]["skills"]) == 12

    state_with_curr = state.model_copy(update={"curriculum": curr_res["curriculum"]})
    qgen_res = await qgen_node(state_with_curr)
    assert len(qgen_res["questions"]) == 105
    assert qgen_res["validation_loop_count"] == 1

    reused_qgen = await qgen_node(state_with_curr.model_copy(update={"questions": []}))
    assert len(reused_qgen["questions"]) == 105

    val_res = await qval_node(state_with_curr.model_copy(update={"questions": qgen_res["questions"]}))
    assert len(val_res["questions"]) == 105
    reused_val = await qval_node(state_with_curr.model_copy(update={"questions": []}))
    assert len(reused_val["questions"]) == 105

    assert qval_cond(make_static_state(questions=[], validation_loop_count=1)) == "generate_questions"
    assert qval_cond(make_static_state(questions=[], validation_loop_count=4)) == "final_review"
    assert qval_cond(make_static_state(questions=qgen_res["questions"], validation_loop_count=1)) == "final_review"

    async def short_questions(**kwargs):
        return make_execution("interview-generation"), {"questions": []}

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", short_questions)
    short_ledger = FakeLedger()
    short_support = static_support.build_support(short_ledger, short_ledger.db)
    short_qgen, _, _ = static_questions.build_question_nodes(short_support)
    with pytest.raises(ValueError, match="under-delivered"):
        await short_qgen(state_with_curr.model_copy(update={"run_id": "run88888888"}))

    async def fail_curr(**kwargs):
        raise ValueError("curriculum broken")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fail_curr)
    fail_curr_node = static_curriculum.build_curriculum_nodes(short_support)
    with pytest.raises(RuntimeError, match="Curriculum"):
        await fail_curr_node(make_static_state(run_id="run77777777"))

    async def fail_q_batch(**kwargs):
        raise PermissionError("auth denied")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fail_q_batch)
    with pytest.raises(PermissionError, match="auth denied"):
        await short_qgen(state_with_curr.model_copy(update={"run_id": "run77777778"}))


@pytest.mark.asyncio
async def test_static_outputs_and_persistence_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    ev = make_evidence_artifact("ev_1")
    ev_no_prov = make_evidence_artifact("ev_2", with_evidence=True)
    await ledger.save_artifact(ev)
    await ledger.save_artifact(ev_no_prov)

    skills = make_valid_skills(12)
    relations = make_valid_relations(skills, 11)
    units = make_valid_units(skills, 6)
    questions = make_valid_questions(skills, per_category=15)
    company = make_valid_company(["ev_1", "ev_2"])

    async def fake_update_progress(**kwargs):
        return None

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)

    support = static_support.build_support(ledger, ledger.db)

    bad_comp_state = make_static_state(research_results={"company": "not-a-dict"})
    with pytest.raises(ValueError, match="not a structured dossier"):
        await static_outputs.resolve_final_aggregate(support, bad_comp_state)

    await ledger.save_artifact(
        Artifact(
            id="art_curr_1",
            run_id="run12345678",
            task_id="task_curriculum_run12345",
            agent_execution_id="exec_c",
            type="research_report",
            title="Curriculum",
            content={"skills": skills, "relations": relations, "learning_units": units},
        )
    )
    full_state = make_static_state(
        parsed_resume={
            "candidate_name": "Ada",
            "summary": "Backend",
            "extracted_skills": [{"name": "Skill 1"}],
            "experience_highlights": ["Built systems"],
        },
        research_results={
            "company": company,
            "job": {
                "role_summary": "Build reliable services",
                "requirements": [{"skill": "Skill 1"}],
                "responsibilities": ["Lead design"],
            },
        },
        match_analysis={"overall_match_ratio": 0.8, "strengths": [], "gaps": []},
        curriculum={},
        questions=questions,
    )
    agg = await static_outputs.resolve_final_aggregate(support, full_state)
    assert len(agg.skills) == 12
    assert agg.validation.passed

    review_decisions: list[SimpleNamespace] = [
        SimpleNamespace(verdict="approve", target_stage=None, recovery_strategy=None),
        SimpleNamespace(verdict="revise", target_stage="research", recovery_strategy="Search deeper"),
        SimpleNamespace(verdict="revise", target_stage="job", recovery_strategy="Re-read JD"),
        SimpleNamespace(verdict="revise", target_stage="synthesis", recovery_strategy="Re-score"),
        SimpleNamespace(verdict="revise", target_stage="questions", recovery_strategy="Diversify"),
        SimpleNamespace(verdict="revise", target_stage="plan", recovery_strategy="Replan"),
    ]
    decision_iter = iter(review_decisions)

    async def fake_review_final(**kwargs):
        return next(decision_iter)

    monkeypatch.setattr(runtime_module.agent_runtime, "review_final_output", fake_review_final)

    review_full = static_outputs.build_final_review_node(support, mode="full")
    approved = await review_full(full_state)
    assert approved["revision_target"] is None

    rev_research = await review_full(full_state)
    assert rev_research["revision_target"] == "research"
    assert rev_research["research_results"] == {"company": None, "tech": None}

    rev_job = await review_full(full_state)
    assert rev_job["revision_target"] == "job"
    assert rev_job["research_results"] == {"job": None}

    rev_synth = await review_full(full_state)
    assert rev_synth["revision_target"] == "synthesis"
    assert rev_synth["curriculum"] == {}

    rev_q = await review_full(full_state)
    assert rev_q["revision_target"] == "questions"
    assert rev_q["questions"] == []

    with pytest.raises(RuntimeError, match="without a runnable planner"):
        await review_full(full_state)

    review_outer = static_outputs.build_final_review_node(support, mode="outputs_only")
    monkeypatch.setattr(
        runtime_module.agent_runtime,
        "review_final_output",
        lambda **kw: _async_return(
            SimpleNamespace(verdict="revise", target_stage="research", recovery_strategy="Outer")
        ),
    )
    outer_res = await review_outer(full_state.model_copy(update={"final_revision": 1}))
    assert outer_res["revision_returned_to_outer"] is True

    topup_called = False

    async def fake_qgen_topup(st: StaticWorkflowState):
        nonlocal topup_called
        topup_called = True
        return {"questions": questions}

    persist_node = static_outputs.build_output_nodes(support, fake_qgen_topup)
    short_q_state = full_state.model_copy(update={"questions": questions[:10]})
    await persist_node(short_q_state)
    assert topup_called
    assert ledger.runs["run12345678"].status == "completed"
    assert any(e["event_type"] == "workflow.completed" for e in ledger.events)

    ledger.runs["run12345678"] = make_run(status="cancelled")
    await persist_node(full_state)
    assert ledger.runs["run12345678"].status == "cancelled"

    ledger.runs["run12345678"] = make_run(status="running")
    ledger.transition_result = False
    await persist_node(full_state)
    ledger.transition_result = True

    async def fail_progress(**kwargs):
        raise RuntimeError("progress endpoint down")

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fail_progress)
    ledger.runs["run12345678"] = make_run(status="running")
    await persist_node(full_state)
    assert ledger.runs["run12345678"].status == "completed"

    err_db = FakeDB()
    err_db.fail_on_record_prefix = "q_"
    err_ledger = FakeLedger(err_db)
    err_ledger.runs["run12345678"] = make_run()
    await err_ledger.save_artifact(ev)
    await err_ledger.save_artifact(ev_no_prov)
    err_support = static_support.build_support(err_ledger, err_db)
    err_persist = static_outputs.build_output_nodes(err_support, fake_qgen_topup)
    with pytest.raises(RuntimeError, match="db write failure"):
        await err_persist(
            full_state.model_copy(
                update={"curriculum": {"skills": skills, "relations": relations, "learning_units": units}}
            )
        )
    failed_persist_task = await err_ledger.get_task("run12345678", "task_persist_run12345")
    assert failed_persist_task is not None and failed_persist_task.status == "failed"

    for table_to_truncate, expected_msg in [
        ("skill", "expected >= 12 skills"),
        ("skill_relation", "expected >= 10 relations"),
        ("learning_unit", "expected >= 6 learning units"),
        ("interview_question", "expected >= 15 questions"),
    ]:
        chk_db = FakeDB()
        chk_ledger = FakeLedger(chk_db)
        chk_ledger.runs["run12345678"] = make_run()
        await chk_ledger.save_task(
            WorkflowTask(
                id="task_persist_run12345",
                run_id="run12345678",
                task_type="persistence",
                name="Persist",
                assigned_agent="curriculum",
                status="completed",
            )
        )
        chk_db.tables["skill"] = {f"s{i}": {} for i in range(12)}
        chk_db.tables["skill_relation"] = {f"r{i}": {} for i in range(10)}
        chk_db.tables["learning_unit"] = {f"u{i}": {} for i in range(6)}
        chk_db.tables["interview_question"] = {f"q{i}": {} for i in range(15)}
        chk_db.tables[table_to_truncate] = {}
        chk_support = static_support.build_support(chk_ledger, chk_db)
        chk_persist = static_outputs.build_output_nodes(chk_support, fake_qgen_topup)
        with pytest.raises(ValueError, match=expected_msg):
            await chk_persist(full_state)


async def _async_return(val: Any):
    return val


@pytest.mark.asyncio
async def test_static_workflow_compilation_and_revision_paths(monkeypatch):
    ledger = FakeLedger()
    with pytest.raises(ValueError, match="Unknown static workflow mode"):
        static_workflow.build_static_workflow(InMemorySaver(), ledger=ledger, mode="invalid")
    with pytest.raises(ValueError, match="Checkpointer is required"):
        static_workflow.build_static_workflow(None, ledger=ledger, mode="full")

    norm_app = static_workflow.build_static_workflow(None, ledger=ledger, mode="normalize_only")
    assert norm_app is not None

    outputs_app = static_workflow.build_static_workflow(
        InMemorySaver(), ledger=ledger, mode="outputs_only"
    )
    assert outputs_app is not None

    monkeypatch.setattr(
        "src.generation.progress.update_workspace_progress",
        lambda **kw: _async_return(None),
    )

    skills = make_valid_skills(12)
    relations = make_valid_relations(skills, 11)
    units = make_valid_units(skills, 6)
    questions = make_valid_questions(skills, per_category=15)
    ev = make_evidence_artifact("ev_1")
    company = make_valid_company(["ev_1"])

    rev_ledger = FakeLedger()
    rev_ledger.runs["run12345678"] = make_run()
    await rev_ledger.save_artifact(ev)

    review_calls = 0

    async def fake_review(**kwargs):
        nonlocal review_calls
        review_calls += 1
        return SimpleNamespace(verdict="revise", target_stage="research", recovery_strategy="Retry research")

    async def fake_exec_revise(**kwargs):
        agent_id = kwargs["agent_id"]
        if agent_id == "evidence-evaluator":
            return make_execution(agent_id), {"overall_match_ratio": 0.9, "strengths": [], "gaps": []}
        if agent_id == "curriculum":
            if kwargs["input_data"].get("curriculum_stage") == "graph":
                return make_execution(agent_id), {"skills": skills, "relations": relations, "summary": "ok"}
            return make_execution(agent_id), {
                "learning_units": [
                    {
                        "skill": s["name"],
                        "title": f"Unit {s['name']}",
                        "summary": "Sum",
                        "deep_dive_markdown": "MD",
                    }
                    for s in kwargs["input_data"]["target_skills"]
                ]
            }
        if agent_id == "interview-generation":
            cat = kwargs["input_data"]["target_category"]
            part = kwargs["input_data"]["batch_part"]
            count = kwargs["input_data"]["count"]
            return make_execution(agent_id), {
                "questions": [
                    {
                        "question": f"Full workflow {cat} part {part} num {i} question?",
                        "difficulty": "medium",
                        "skills_tested": [skills[0]["name"]],
                        "interviewer_intent": "Test",
                        "answer_outline": ["Outline"],
                        "expected_signals": ["Signal"],
                        "pitfalls": ["Pitfall"],
                        "follow_ups": ["Follow"],
                    }
                    for i in range(count)
                ]
            }
        if agent_id == "company-research":
            raise ValueError("company research unavailable in revision")
        return make_execution(agent_id), {"topics": [{"name": "RPC"}]}

    monkeypatch.setattr(runtime_module.agent_runtime, "review_final_output", fake_review)
    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_exec_revise)
    monkeypatch.setattr(
        "src.generation.resume.parse_resume_activity",
        lambda **kw: _async_return(
            {"candidate_name": "Ada", "raw_text": "CV", "extracted_skills": [{"name": "Skill 1"}]}
        ),
    )

    out_app = static_workflow.build_static_workflow(
        InMemorySaver(), ledger=rev_ledger, mode="outputs_only"
    )
    out_res = await out_app.ainvoke(
        make_static_state(
            research_results={"company": company, "job": {"role_summary": "x", "requirements": []}},
            curriculum={"skills": skills, "relations": relations, "learning_units": units},
            questions=questions,
        ),
        config={"configurable": {"thread_id": "t_out_1"}},
    )
    assert out_res["revision_returned_to_outer"] is True

    full_ledger = FakeLedger()
    full_ledger.runs["run12345678"] = make_run()
    await full_ledger.save_artifact(ev)
    full_app = static_workflow.build_static_workflow(
        InMemorySaver(), ledger=full_ledger, mode="full"
    )
    await full_ledger.save_task(
        WorkflowTask(
            id="task_normalize_run12345",
            run_id="run12345678",
            task_type="normalization",
            name="Normalize",
            assigned_agent="job-analysis",
            status="completed",
            output_data={
                "parsed_resume": {"candidate_name": "Ada", "raw_text": "CV"},
                "job_description_text": "JD",
            },
        )
    )
    await full_ledger.save_task(
        WorkflowTask(
            id="task_company_run12345",
            run_id="run12345678",
            task_type="research",
            name="Company",
            assigned_agent="company-research",
            status="completed",
        )
    )
    await full_ledger.save_task(
        WorkflowTask(
            id="task_job_run12345",
            run_id="run12345678",
            task_type="research",
            name="Job",
            assigned_agent="job-analysis",
            status="completed",
        )
    )
    await full_ledger.save_task(
        WorkflowTask(
            id="task_tech_run12345",
            run_id="run12345678",
            task_type="research",
            name="Tech",
            assigned_agent="technical-research",
            status="completed",
        )
    )
    with pytest.raises(RuntimeError, match="Final revision research rerun failed"):
        await full_app.ainvoke(
            make_static_state(
                research_results={"company": company, "job": {"role_summary": "x", "requirements": []}, "tech": {"topics": []}},
            ),
            config={"configurable": {"thread_id": "t_full_rev"}},
        )


@pytest.mark.asyncio
async def test_hybrid_planning_and_revision_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    phases: list[tuple[str, str, int]] = []

    async def set_phase(run_id: str, phase: str, pct: int):
        phases.append((run_id, phase, pct))

    class FakeRouting(BaseModel):
        extracted_company: str | None = "Routed Corp"
        extracted_role: str | None = "Principal Engineer"
        mode: str = "hybrid"

    async def fake_route(**kwargs):
        return FakeRouting()

    monkeypatch.setattr(hybrid_planning, "route_workflow_request", fake_route)
    monkeypatch.setattr(
        "src.generation.progress.update_workspace_progress",
        lambda **kw: _async_return(None),
    )
    monkeypatch.setattr(
        "src.generation.resume.parse_resume_activity",
        lambda **kw: _async_return(
            {"candidate_name": "Ada", "raw_text": "CV", "extracted_skills": [{"name": "Rust"}]}
        ),
    )

    nodes = hybrid_planning.build_hybrid_planning_nodes(InMemorySaver(), ledger, set_phase)
    h_state = make_hybrid_state(company_name="Acme", role_title="SWE")
    routed = await nodes["route_and_normalize_node"](h_state)
    assert routed["company_name"] == "Routed Corp"
    assert routed["role_title"] == "Principal Engineer"
    assert any(e["event_type"] == "plan.created" for e in ledger.events)

    planned = await nodes["planner_node"](
        h_state.model_copy(
            update={"completed_task_ids": ["task_job_run12345"]}
        )
    )
    assert len(planned["tasks"]) == 2
    assert all(t["id"] != "task_job_run12345" for t in planned["tasks"])

    rev_nodes = hybrid_revision.build_hybrid_revision_nodes(ledger)
    prep = rev_nodes["prepare_final_revision_node"]
    route_after = rev_nodes["route_after_final_revision"]

    with pytest.raises(RuntimeError, match="unavailable final revision target"):
        await prep(make_hybrid_state(revision_target="plan", final_revision=1))

    base_tasks = [
        {"id": "task_company_run12345", "name": "Company", "assigned_agent": "company-research", "dependencies": []},
        {"id": "task_tech_run12345", "name": "Tech", "assigned_agent": "technical-research", "dependencies": ["task_company_run12345"]},
        {"id": "task_job_run12345", "name": "Job", "assigned_agent": "job-analysis", "dependencies": []},
    ]
    res_research = await prep(
        make_hybrid_state(
            revision_target="research",
            final_revision=1,
            tasks=base_tasks,
        )
    )
    assert res_research["missing_research"] == {"company": None, "tech": None}
    assert len(res_research["tasks"]) == 5

    with pytest.raises(RuntimeError, match="has no planned tasks"):
        await prep(
            make_hybrid_state(
                revision_target="research",
                final_revision=1,
                tasks=[
                    {
                        "id": "task_company_run12345",
                        "name": "Company",
                        "assigned_agent": "company-research",
                        "dependencies": [],
                    },
                    {
                        "id": "task_company_run12345_final_r1",
                        "name": "Company R1",
                        "assigned_agent": "other",
                        "dependencies": [],
                    },
                ],
            )
        )

    res_job = await prep(
        make_hybrid_state(revision_target="job", final_revision=1, tasks=base_tasks)
    )
    assert res_job["missing_research"] == {"job": None}

    res_synth = await prep(make_hybrid_state(revision_target="synthesis", final_revision=1))
    assert res_synth["match_analysis"] == {}
    res_curr = await prep(make_hybrid_state(revision_target="curriculum", final_revision=1))
    assert res_curr["curriculum"] == {}
    res_q = await prep(make_hybrid_state(revision_target="questions", final_revision=1))
    assert res_q["questions"] == []

    sends = route_after(
        make_hybrid_state(
            revision_target="research",
            tasks=[
                {"id": "t1", "name": "T1", "assigned_agent": "company-research", "dependencies": []}
            ],
        )
    )
    assert isinstance(sends, list) and isinstance(sends[0], Send)
    assert route_after(make_hybrid_state(revision_target="synthesis", tasks=[])) == "synthesize"
    assert route_after(make_hybrid_state(revision_target="curriculum", tasks=[])) == "curriculum"
    assert route_after(make_hybrid_state(revision_target="questions", tasks=[])) == "interview"


@pytest.mark.asyncio
async def test_hybrid_curriculum_and_questions_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    await ledger.save_artifact(make_evidence_artifact("ev_1"))
    phases: list[tuple[str, str, int]] = []

    async def set_phase(run_id: str, phase: str, pct: int):
        phases.append((run_id, phase, pct))

    skills = make_valid_skills(12)
    for s in skills:
        s["candidate_status"] = "verified"
    skills[0]["candidate_status"] = "missing"
    relations = make_valid_relations(skills, 11)

    async def fake_exec_hybrid_curr(
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        recovery_context=None,
        **kwargs,
    ):
        if input_data.get("curriculum_stage") == "graph":
            return make_execution(agent_id, run_id, task_id), {
                "skills": skills,
                "relations": relations,
                "summary": "Hybrid graph ready.",
            }
        target_skill = input_data["target_skills"][0]["name"]
        return make_execution(agent_id, run_id, task_id), {
            "learning_units": [
                {
                    "skill": target_skill,
                    "title": f"Lesson {target_skill}",
                    "summary": "Summary",
                    "deep_dive_markdown": "MD",
                }
            ]
        }

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_exec_hybrid_curr)

    h_state = make_hybrid_state(
        final_revision=1,
        revision_recovery_strategy="Improve depth",
        match_analysis={"gaps": [{"skill": "Skill 1"}]},
        research_results={
            "job": {"requirements": [{"skill": "Skill 1"}]},
            "tech": {"topics": [{"name": "Raft"}]},
            "company": {"tech_stack": [{"name": "Rust"}], "engineering_culture": ["Docs"]},
        },
        parsed_resume={
            "summary": "Eng",
            "extracted_skills": [{"name": "Rust"}],
            "experience_highlights": ["Built DB"],
        },
    )
    q_nodes = hybrid_questions.build_hybrid_question_nodes(ledger, set_phase)
    curr_res = await q_nodes["curriculum_node"](h_state)
    assert len(curr_res["curriculum"]["learning_units"]) == 6
    assert curr_res["completed_task_ids"]

    async def fail_graph(**kwargs):
        raise ValueError("graph error")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fail_graph)
    fail_g_res = await hybrid_curriculum.execute_curriculum_node(
        make_hybrid_state(run_id="run22222222"), ledger, set_phase
    )
    assert "knowledge graph" in fail_g_res["missing_outputs"]

    async def wrong_unit_count(
        agent_id: str, objective: str, task_id: str, run_id: str, input_data: dict[str, Any], recovery_context=None
    ):
        if input_data.get("curriculum_stage") == "graph":
            return make_execution(agent_id, run_id, task_id), {
                "skills": skills,
                "relations": relations,
                "summary": "Graph ok",
            }
        target_skill = input_data["target_skills"][0]["name"]
        if target_skill == skills[0]["name"]:
            return make_execution(agent_id, run_id, task_id), {"learning_units": []}
        return make_execution(agent_id, run_id, task_id), {
            "learning_units": [{"skill": "Wrong Skill Name", "title": "X", "summary": "S", "deep_dive_markdown": "M"}]
        }

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", wrong_unit_count)
    fail_u_res = await hybrid_curriculum.execute_curriculum_node(
        make_hybrid_state(run_id="run33333333"), ledger, set_phase
    )
    assert "learning plan" in fail_u_res["missing_outputs"]

    async def blocked_unit(
        agent_id: str, objective: str, task_id: str, run_id: str, input_data: dict[str, Any], recovery_context=None
    ):
        if input_data.get("curriculum_stage") == "graph":
            return make_execution(agent_id, run_id, task_id), {
                "skills": skills,
                "relations": relations,
                "summary": "Graph ok",
            }
        raise PermissionError("blocked quota")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", blocked_unit)
    blocked_res = await hybrid_curriculum.execute_curriculum_node(
        make_hybrid_state(run_id="run44444444"), ledger, set_phase
    )
    assert "learning plan" in blocked_res["missing_outputs"]
    blocked_task = await ledger.get_task("run44444444", "task_curriculum_run44444")
    assert blocked_task is not None and blocked_task.status == "blocked"

    async def fake_exec_hybrid_q(
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        recovery_context=None,
        **kwargs,
    ):
        cat = input_data["target_category"]
        part = input_data["batch_part"]
        count = input_data["count"]
        return make_execution(agent_id, run_id, task_id), {
            "questions": [
                {
                    "question": f"Hybrid {cat} batch {part} item {i} architectural tradeoff?",
                    "difficulty": "medium",
                    "skills_tested": [skills[0]["name"]],
                    "interviewer_intent": "Probe tradeoffs",
                    "answer_outline": ["Step 1"],
                    "expected_signals": ["Signal 1"],
                    "pitfalls": ["Pitfall 1"],
                    "follow_ups": ["Follow 1"],
                }
                for i in range(count)
            ]
        }

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_exec_hybrid_q)
    q_state = h_state.model_copy(update={"curriculum": curr_res["curriculum"]})
    iq_res = await q_nodes["interview_node"](q_state)
    assert len(iq_res["questions"]) == 105
    assert iq_res["completed_task_ids"]

    async def dup_and_short_q(
        agent_id: str, objective: str, task_id: str, run_id: str, input_data: dict[str, Any], recovery_context=None
    ):
        count = input_data["count"]
        return make_execution(agent_id, run_id, task_id), {
            "questions": [
                {
                    "question": "Exactly the same duplicate question text?",
                    "difficulty": "medium",
                    "skills_tested": [skills[0]["name"]],
                    "interviewer_intent": "Probe",
                    "answer_outline": ["A"],
                    "expected_signals": ["S"],
                    "pitfalls": ["P"],
                    "follow_ups": ["F"],
                }
                for _ in range(count)
            ]
        }

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", dup_and_short_q)
    dup_res = await q_nodes["interview_node"](q_state.model_copy(update={"run_id": "run55555555"}))
    assert "interview question bank" in dup_res["missing_outputs"]

    async def bad_count_q(**kwargs):
        return make_execution("interview-generation"), {"questions": []}

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", bad_count_q)
    short_res = await q_nodes["interview_node"](q_state.model_copy(update={"run_id": "run66666666"}))
    assert "interview question bank" in short_res["missing_outputs"]


@pytest.mark.asyncio
async def test_hybrid_outputs_final_review_and_finalize(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    ev = make_evidence_artifact("ev_1")
    ev_no_prov = make_evidence_artifact("ev_2", with_evidence=True)
    await ledger.save_artifact(ev)
    await ledger.save_artifact(ev_no_prov)

    skills = make_valid_skills(12)
    relations = make_valid_relations(skills, 11)
    units = make_valid_units(skills, 6)
    questions = make_valid_questions(skills, per_category=15)
    company = make_valid_company(["ev_1", "ev_2"])

    async def set_phase(run_id: str, phase: str, pct: int):
        return None

    async def fake_update_progress(**kwargs):
        return None

    monkeypatch.setattr("src.generation.progress.update_workspace_progress", fake_update_progress)

    nodes = hybrid_outputs.build_hybrid_output_nodes(ledger, set_phase)
    review_node = nodes["final_review_node"]
    route_node = nodes["route_from_final_review"]
    finalize_node = nodes["finalize_node"]

    h_state = make_hybrid_state(
        parsed_resume={
            "candidate_name": "Ada",
            "summary": "Backend",
            "extracted_skills": [{"name": "Skill 1"}],
            "experience_highlights": ["Built RPC"],
        },
        research_results={
            "company": company,
            "job": {"role_summary": "Lead", "requirements": [{"skill": "Skill 1"}]},
            "tech": {"topics": [{"name": "Raft"}]},
        },
        match_analysis={"overall_match_ratio": 0.88, "strengths": [], "gaps": []},
        curriculum={"skills": skills, "relations": relations, "learning_units": units},
        questions=questions,
    )

    monkeypatch.setattr(
        runtime_module.agent_runtime,
        "review_final_output",
        lambda **kw: _async_return(
            SimpleNamespace(verdict="approve", target_stage=None, recovery_strategy=None)
        ),
    )
    rev_ok = await review_node(h_state)
    assert rev_ok == {"revision_target": None, "revision_recovery_strategy": None}
    assert route_node(h_state.model_copy(update={"revision_target": None})) == "finalize"

    monkeypatch.setattr(
        runtime_module.agent_runtime,
        "review_final_output",
        lambda **kw: _async_return(
            SimpleNamespace(verdict="revise", target_stage="questions", recovery_strategy="Improve rubrics")
        ),
    )
    rev_req = await review_node(h_state.model_copy(update={"final_revision": 1}))
    assert rev_req["revision_target"] == "questions"
    assert route_node(h_state.model_copy(update={"revision_target": "questions"})) == "prepare_final_revision"

    await ledger.save_task(
        WorkflowTask(
            id="t_done",
            run_id="run12345678",
            task_type="research",
            name="Company",
            assigned_agent="company-research",
            status="completed",
            required=True,
        )
    )
    await finalize_node(h_state)
    assert ledger.runs["run12345678"].status == "completed"
    assert any(e["event_type"] == "workflow.completed" for e in ledger.events)

    ledger.runs["run12345678"] = make_run(status="cancelled")
    assert await finalize_node(h_state) == {}

    ledger.runs["run12345678"] = make_run(status="running")
    ledger.transition_result = False
    assert await finalize_node(h_state) == {}
    ledger.transition_result = True

    monkeypatch.setattr(
        "src.generation.progress.update_workspace_progress",
        lambda **kw: _raise_async(RuntimeError("ws ready failed")),
    )
    ledger.runs["run12345678"] = make_run(status="running")
    await finalize_node(h_state)
    assert ledger.runs["run12345678"].status == "completed"

    fail_ledger = FakeLedger()
    fail_ledger.runs["run22222222"] = make_run("run22222222", status="running")
    await fail_ledger.save_task(
        WorkflowTask(
            id="t_req_fail",
            run_id="run22222222",
            task_type="research",
            name="Required Research",
            assigned_agent="job-analysis",
            status="failed",
            required=True,
        )
    )
    fail_nodes = hybrid_outputs.build_hybrid_output_nodes(fail_ledger, set_phase)
    await fail_nodes["finalize_node"](make_hybrid_state(run_id="run22222222"))
    assert fail_ledger.runs["run22222222"].status == "failed"
    assert any(e["event_type"] == "workflow.failed" for e in fail_ledger.events)

    fail_ledger.runs["run22222222"] = make_run("run22222222", status="running")
    fail_ledger.transition_result = False
    assert await fail_nodes["finalize_node"](make_hybrid_state(run_id="run22222222")) == {}


async def _raise_async(exc: Exception):
    raise exc


@pytest.mark.asyncio
async def test_dynamic_planning_nodes(monkeypatch):
    ledger = FakeLedger()
    ledger.runs["run12345678"] = make_run()
    phases: list[tuple[str, str, Any]] = []

    async def set_phase(run_id: str, phase: str, extra: Any = None):
        phases.append((run_id, phase, extra))

    planner_node, revise_node = dynamic_planning.build_planning_nodes(
        ledger=ledger, check_lease=lambda: None, set_run_phase=set_phase
    )

    plan_attempts = 0

    async def fake_exec_plan(
        agent_id: str,
        objective: str,
        task_id: str,
        run_id: str,
        input_data: dict[str, Any],
        recovery_context=None,
        **kwargs,
    ):
        nonlocal plan_attempts
        plan_attempts += 1
        if plan_attempts == 1:
            return make_execution(agent_id, run_id, task_id), {
                "tasks": [
                    {
                        "id": "bad_cyc",
                        "name": "Cycle",
                        "assigned_agent": "company-research",
                        "dependencies": ["bad_cyc"],
                        "required": True,
                    }
                ]
            }
        return make_execution(agent_id, run_id, task_id), {
            "tasks": [
                {
                    "id": "t_comp",
                    "name": "Company Research",
                    "assigned_agent": "company-research",
                    "dependencies": [],
                    "required": True,
                },
                {
                    "id": "t_job",
                    "name": "Job Analysis",
                    "assigned_agent": "job-analysis",
                    "dependencies": ["t_comp"],
                    "required": True,
                },
            ]
        }

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", fake_exec_plan)

    dyn_state = DynamicWorkflowState(
        run_id="run12345678",
        workspace_id="ws12345678",
        company_name="Acme",
        role_title="Staff Eng",
        final_revision=1,
        revision_plan_revision=2,
        revision_recovery_strategy="Focus on tech stack",
    )
    planned = await planner_node(dyn_state)
    assert plan_attempts == 2
    assert all(t["id"].endswith("_final_r1") for t in planned["tasks"])
    assert any(e["event_type"] == "plan.created" for e in ledger.events)

    restored = await planner_node(dyn_state)
    assert restored["tasks"] == planned["tasks"]

    async def always_bad_plan(**kwargs):
        raise ValueError("planner rejected")

    monkeypatch.setattr(runtime_module.agent_runtime, "execute_agent_loop", always_bad_plan)
    with pytest.raises(RuntimeError, match="Planner"):
        await planner_node(
            DynamicWorkflowState(
                run_id="run99999999",
                workspace_id="ws12345678",
                company_name="Acme",
                role_title="Staff Eng",
            )
        )

    await ledger.save_task(
        WorkflowTask(
            id="t_dup_comp",
            run_id="run12345678",
            task_type="dynamic",
            name="Duplicate Comp",
            assigned_agent="company-research",
            required=False,
            status="pending",
        )
    )
    rev_state = DynamicWorkflowState(
        run_id="run12345678",
        workspace_id="ws12345678",
        company_name="Acme",
        role_title="Staff Eng",
        plan_revision=1,
        completed_task_ids=["t_comp_1"],
        tasks=[
            {
                "id": "t_comp_1",
                "name": "Comp 1",
                "assigned_agent": "company-research",
                "dependencies": [],
                "required": True,
            },
            {
                "id": "t_dup_comp",
                "name": "Duplicate Comp",
                "assigned_agent": "company-research",
                "dependencies": [],
                "required": False,
            },
        ],
    )
    revised = await revise_node(rev_state)
    assert revised["plan_revision"] == 2
    assert revised["revision_evaluated"] is True
    assert any(e["event_type"] == "plan.revised" for e in ledger.events)
    assert any(e["event_type"] == "task.removed" for e in ledger.events)
    assert any(e["event_type"] == "task.added" for e in ledger.events)
    skipped_task = await ledger.get_task("run12345678", "t_dup_comp")
    assert skipped_task is not None and skipped_task.status == "skipped"

    noop_state = DynamicWorkflowState(
        run_id="run12345678",
        workspace_id="ws12345678",
        company_name="Acme",
        role_title="Staff Eng",
        tasks=[
            {"id": "t1", "name": "C", "assigned_agent": "company-research", "dependencies": [], "required": True},
            {"id": "t2", "name": "J", "assigned_agent": "job-analysis", "dependencies": [], "required": True},
            {"id": "t3", "name": "T", "assigned_agent": "technical-research", "dependencies": [], "required": True},
        ],
    )
    noop_res = await revise_node(noop_state)
    assert noop_res == {"revision_evaluated": True}

    invalid_rev_state = DynamicWorkflowState(
        run_id="run12345678",
        workspace_id="ws12345678",
        company_name="Acme",
        role_title="Staff Eng",
        tasks=[
            {"id": "t_cyc", "name": "C", "assigned_agent": "company-research", "dependencies": ["t_cyc"], "required": True},
        ],
    )
    inv_res = await revise_node(invalid_rev_state)
    assert inv_res == {"revision_evaluated": True}
    assert any(log["component"] == "plan" for log in ledger.logs)
