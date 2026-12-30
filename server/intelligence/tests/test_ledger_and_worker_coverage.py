from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest
import redis.exceptions

from src.contracts.v1 import (
    AgentExecution,
    AgentExecutionsPageResponse,
    Artifact,
    ArtifactsPageResponse,
    Delegation,
    DelegationGraphResponse,
    DelegationsPageResponse,
    EventsHistoryPageResponse,
    EvidenceProvenance,
    LogsPageResponse,
    RunsPageResponse,
    SourceLink,
    TaskGraphResponse,
    ToolInvocation,
    ToolInvocationsPageResponse,
    WorkflowProgress,
    WorkflowRun,
    WorkflowTask,
)
from src.db.client import SurrealQueryError
from src.orchestration import redis_queue, redis_stream_ops, service
from src.orchestration.ledger import SurrealLedgerRepository
from src.orchestration.ledger import base as ledger_base
from src.orchestration.ledger import events as ledger_events
from src.orchestration.ledger import run_mutations as ledger_run_mutations
from src.orchestration.ledger.base import FinalRevisionConflict, IdempotencyConflict
from src.orchestration.runtime import worker as worker_module
from src.orchestration.runtime import worker_claims, worker_heartbeat, worker_run
from src.orchestration.service import commands as service_commands
from src.orchestration.service import queries as service_queries


class ScriptedDB:
    def __init__(self, handler=None) -> None:
        self.handler = handler
        self.calls: list[tuple[str, dict[str, Any] | None]] = []
        self.responses: list[Any] = []

    async def execute_query(self, query: str, vars: dict[str, Any] | None = None):
        self.calls.append((query, vars))
        if self.handler is not None:
            return await self.handler(query, vars)
        if not self.responses:
            return [{"status": "OK", "result": []}]
        nxt = self.responses.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


def make_run_row(
    run_id: str = "run_abc12345",
    status: str = "running",
    last_seq: int = 2,
    plan_revision: int = 1,
    run_type: str = "static",
    current_phase: str = "running",
    final_revisions_used: int = 0,
    final_revision_target: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": f"workflow_run:{run_id}",
        "workflow_id": "interview-preparation-static",
        "workflow_name": "Static Prep",
        "workspace_id": "workspace:ws_12345",
        "user_id": "user_1",
        "type": run_type,
        "status": status,
        "current_phase": current_phase,
        "plan_revision": plan_revision,
        "final_revision_target": final_revision_target,
        "final_revisions_used": final_revisions_used,
        "progress": WorkflowProgress(phase_count=4).model_dump(),
        "last_seq": last_seq,
        "started_at": now,
        "created_at": now,
        "updated_at": now,
    }


def make_run_model(
    run_id: str = "run_abc12345",
    status: str = "pending",
    run_type: str = "static",
    started_at: datetime | None = None,
    plan_revision: int = 1,
) -> WorkflowRun:
    return WorkflowRun(
        id=run_id,
        workflow_id="interview-preparation-static",
        workflow_name="Static Prep",
        workspace_id="ws_12345",
        user_id="user_1",
        type=run_type,
        status=status,
        started_at=started_at,
        plan_revision=plan_revision,
    )


def make_event_row(
    run_id: str = "run_abc12345",
    seq: int = 1,
    event_type: str = "task.started",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    default_payloads: dict[str, dict[str, Any]] = {
        "task.started": {"task_id": "t1", "attempt": 1, "assigned_agent": "planner"},
        "task.completed": {"task_id": "t1", "duration_ms": 5.0, "output_summary": "done"},
        "evidence.saved": {"source_id": "s1", "url": "https://a.test", "title": "t", "chunk_count": 1},
    }
    return {
        "id": f"execution_event:{run_id}_{seq}",
        "schema_version": "1.0",
        "event_id": f"evt_{seq}",
        "run_id": f"workflow_run:{run_id}",
        "seq": seq,
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "payload": payload if payload is not None else default_payloads[event_type],
    }


@pytest.mark.asyncio
async def test_ledger_events_mixin(monkeypatch):
    assert ledger_events._event_severity("task.failed") == "error"
    assert ledger_events._event_severity("task.retrying") == "warn"
    assert ledger_events._event_severity("workflow.cancelled") == "warn"
    assert ledger_events._event_severity("agent.activity") == "debug"
    assert ledger_events._event_severity("task.completed") == "info"

    assert (
        ledger_events._describe_event("tool.completed", {"tool_name": "web_search", "summary": "ok"})
        == "tool.completed | web_search | ok"
    )
    assert ledger_events._describe_event("workflow.created", {}) == "workflow.created"

    published: list[tuple[str, str]] = []

    async def ok_pub(run_id: str, payload: str) -> None:
        published.append((run_id, payload))

    async def bad_pub(run_id: str, payload: str) -> None:
        raise RuntimeError("pub down")

    try:
        ledger_events.set_event_publisher(None)
        db = ScriptedDB()
        repo = SurrealLedgerRepository(db_client=db)

        db.responses = [
            [{"status": "OK", "result": [make_event_row(seq=1, event_type="task.started")]}],
            RuntimeError("log insert failed"),
        ]
        evt = await repo.append_event_transactional(
            run_id="run_abc12345",
            event_type="task.started",
            payload={"task_id": "t1", "attempt": 1, "agent_id": "planner", "duration_ms": 12.5},
            task_id="t1",
            execution_id="e1",
            parent_execution_id="p1",
            tool_invocation_id="tool1",
            correlation_id="corr1",
            trace_id="trace1",
        )
        assert evt.seq == 1
        assert published == []

        ledger_events.set_event_publisher(ok_pub)
        db.responses = [
            [{"status": "OK", "result": [make_event_row(seq=2, event_type="task.completed")]}],
            [{"status": "OK", "result": []}],
        ]
        evt2 = await repo.append_event_transactional(
            run_id="run_abc12345",
            event_type="task.completed",
            payload={"task_id": "t1", "duration_ms": 5.0, "summary": "done"},
        )
        assert evt2.seq == 2
        assert len(published) == 1

        ledger_events.set_event_publisher(bad_pub)
        db.responses = [
            [{"status": "OK", "result": [make_event_row(seq=3, event_type="evidence.saved")]}]
        ]
        evt3 = await repo.append_event_transactional(
            run_id="run_abc12345",
            event_type="evidence.saved",
            payload={"source_id": "s1", "url": "https://a.test", "title": "t", "chunk_count": 1},
        )
        assert evt3.seq == 3

        db.responses = [[{"status": "OK", "result": []}]]
        with pytest.raises(RuntimeError, match="without returning the event row"):
            await repo.append_event_transactional(
                run_id="run_abc12345",
                event_type="task.started",
                payload={"task_id": "t1", "attempt": 1, "agent_id": "planner"},
            )

        db.responses = [
            RuntimeError("duplicate key"),
            [{"status": "OK", "result": [make_event_row(seq=4, event_type="task.started")]}],
        ]
        dup_evt = await repo.append_event_transactional(
            run_id="run_abc12345",
            event_type="task.started",
            payload={"task_id": "t1", "attempt": 1, "agent_id": "planner"},
            event_id="evt_4",
        )
        assert dup_evt.seq == 4

        db.responses = [
            RuntimeError("duplicate key"),
            [{"status": "OK", "result": []}],
        ]
        with pytest.raises(RuntimeError, match="duplicate key"):
            await repo.append_event_transactional(
                run_id="run_abc12345",
                event_type="task.started",
                payload={"task_id": "t1", "attempt": 1, "agent_id": "planner"},
                event_id="evt_missing",
            )

        db.responses = [
            [{"status": "OK", "result": [make_event_row(seq=1), make_event_row(seq=2)]}],
            [{"status": "OK", "result": [make_run_row(last_seq=5)]}],
        ]
        hist = await repo.get_events_history("run_abc12345", after_seq=0, limit=2)
        assert len(hist.events) == 2
        assert hist.next_after_seq == 2
        assert hist.last_seq == 5

        db.responses = [[{"status": "OK", "result": []}]]
        await repo.append_execution_log(
            run_id="run_abc12345",
            message="hello",
            severity="invalid_level",
            component="worker",
            task_id="t1",
            execution_id="e1",
            tool_invocation_id="tool1",
            duration_ms=4.2,
            error_category="network",
            attributes={"k": "v"},
            seq=7,
        )
        last_q, last_vars = db.calls[-1]
        assert last_vars["severity"] == "info"
        assert last_vars["error_category"] == "network"
        assert "seq = $seq" in last_q

        now_iso = datetime.now(timezone.utc).isoformat()
        db.responses = [
            [
                {
                    "status": "OK",
                    "result": [
                        {
                            "id": "execution_log:101",
                            "run_id": "workflow_run:run_abc12345",
                            "ts": now_iso,
                            "severity": "error",
                            "component": "task",
                            "message": "m1",
                        },
                        {
                            "id": 102,
                            "run_id": "workflow_run:run_abc12345",
                            "ts": now_iso,
                            "severity": "error",
                            "component": "task",
                            "message": "m2",
                        },
                    ],
                }
            ]
        ]
        logs_page = await repo.get_logs_page(
            run_id="run_abc12345",
            cursor="100",
            limit=1,
            severity="error",
            task_id="t1",
            execution_id="e1",
        )
        assert len(logs_page.items) == 1
        assert logs_page.next_cursor == "101"
    finally:
        ledger_events.set_event_publisher(None)


@pytest.mark.asyncio
async def test_ledger_runs_mixin(monkeypatch):
    async def no_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(ledger_run_mutations.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(ledger_base.asyncio, "sleep", no_sleep)

    db = ScriptedDB()
    repo = SurrealLedgerRepository(db_client=db)
    run = make_run_model(status="pending")

    db.responses = [
        [{"status": "OK", "result": []}],
        RuntimeError("log mirror failed"),
    ]
    created_run, created = await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")
    assert created is True
    assert created_run.last_seq == 1

    db.responses = [
        RuntimeError("already exists"),
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": [{"request_hash": "hash_1", "run_id": {"id": "run_abc12345"}}]}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": [make_run_row()]}],
    ]
    existing_run, created2 = await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")
    assert created2 is False
    assert existing_run.id == "run_abc12345"

    db.responses = [
        RuntimeError("already exists"),
        [{"status": "OK", "result": [{"request_hash": "other_hash", "run_id": "workflow_run:run_abc12345"}]}],
    ]
    with pytest.raises(IdempotencyConflict):
        await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")

    db.responses = [
        RuntimeError("already exists"),
        [{"status": "OK", "result": [{"request_hash": "hash_1", "run_id": 999}]}],
    ]
    with pytest.raises(RuntimeError, match="invalid run reference"):
        await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")

    db.responses = [
        RuntimeError("already exists"),
        [{"status": "OK", "result": [{"request_hash": "hash_1", "run_id": "workflow_run:run_abc12345"}]}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
    ]
    with pytest.raises(RuntimeError, match="no persisted workflow run"):
        await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")

    db.responses = [
        RuntimeError("db offline"),
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
    ]
    with pytest.raises(RuntimeError, match="db offline"):
        await repo.create_idempotent_workflow_run(run, "idem_1", "hash_1")

    db.responses = [[{"status": "OK", "result": []}]]
    err_run = run.model_copy(update={"error_message": "boom"})
    await repo.create_workflow_run(err_run)
    assert "error_message" in db.calls[-1][1]

    db.responses = [[{"status": "OK", "result": []}]]
    assert await repo.get_workflow_run("run_abc12345") is None

    now = datetime.now(timezone.utc)
    assigns, v_payload = repo._build_update_assignments(
        {
            "started_at": now,
            "completed_at": now,
            "progress": WorkflowProgress(total_tasks=2),
            "unknown_field": "ignored",
            "error_message": None,
        }
    )
    assert any("started_at ??" in a for a in assigns)
    assert any("completed_at = type::datetime" in a for a in assigns)
    assert "unknown_field" not in v_payload

    db.responses = [[{"status": "OK", "result": [{"id": "workflow_run:run_abc12345"}]}]]
    assert await repo.update_workflow_run("run_abc12345", {"id": "ignored", "status": "running"})

    with pytest.raises(ValueError, match="Unknown workflow run status"):
        await repo.transition_workflow_run_status("run_abc12345", "bogus")
    with pytest.raises(ValueError, match="Unknown source workflow run status"):
        await repo.transition_workflow_run_status("run_abc12345", "running", from_statuses=("bogus",))
    assert (
        await repo.transition_workflow_run_status("run_abc12345", "running", from_statuses=())
        is False
    )
    db.responses = [[{"status": "OK", "result": [{"id": "workflow_run:run_abc12345"}]}]]
    assert await repo.transition_workflow_run_status("run_abc12345", "running")

    db.responses = [
        SurrealQueryError("transaction conflict: can be retried"),
        [{"status": "OK", "result": [{"status": "completed", "n": 2}, {"status": "running", "n": 1}]}],
        [{"status": "OK", "result": [make_run_row(run_type="dynamic", current_phase="planning")]}],
        [{"status": "OK", "result": [{"id": "workflow_run:run_abc12345"}]}],
    ]
    prog = await repo.refresh_run_progress("run_abc12345")
    assert prog.percentage is None
    assert prog.estimate is True

    db.responses = [
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": []}],
    ]
    prog_zero = await repo.refresh_run_progress("run_abc12345")
    assert prog_zero.percentage == 0

    with pytest.raises(ValueError, match="target stage is required"):
        await repo.reserve_final_revision("run_abc12345", target_stage="", task_ids=["t1"])

    marker_task = WorkflowTask(
        id="task_final_revision_run_abc1",
        run_id="run_abc12345",
        task_type="validation",
        name="Marker",
        assigned_agent="advisor",
        status="completed",
        output_data={"target_stage": "questions", "plan_revision": 2},
    )
    monkeypatch.setattr(repo, "get_task", lambda rid, tid: _async_val(marker_task))
    assert await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"]) == 2
    with pytest.raises(FinalRevisionConflict):
        await repo.reserve_final_revision("run_abc12345", target_stage="curriculum", task_ids=["t1"])

    marker_no_rev = marker_task.model_copy(update={"output_data": {"target_stage": "questions"}})
    monkeypatch.setattr(repo, "get_task", lambda rid, tid: _async_val(marker_no_rev))
    db.responses = [[{"status": "OK", "result": [make_run_row(plan_revision=3)]}]]
    assert await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"]) == 3

    monkeypatch.setattr(repo, "get_task", lambda rid, tid: _async_val(None))
    saved_tasks: list[WorkflowTask] = []
    monkeypatch.setattr(repo, "save_task", lambda t: _async_append(saved_tasks, t))

    db.responses = [[{"status": "OK", "result": [make_run_row(status="completed")]}]]
    with pytest.raises(RuntimeError, match="is not running"):
        await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"])

    db.responses = [
        [{"status": "OK", "result": [make_run_row(final_revisions_used=1, final_revision_target="research")]}]
    ]
    with pytest.raises(FinalRevisionConflict):
        await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"])

    db.responses = [
        [{"status": "OK", "result": [make_run_row()]}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": [make_run_row(final_revisions_used=0)]}],
    ]
    with pytest.raises(RuntimeError, match="did not commit"):
        await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"])

    db.responses = [
        [{"status": "OK", "result": [make_run_row()]}],
        [{"status": "OK", "result": []}],
        [{"status": "OK", "result": [make_run_row(final_revisions_used=1, final_revision_target="job")]}],
    ]
    with pytest.raises(FinalRevisionConflict):
        await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"])

    db.responses = [
        [{"status": "OK", "result": [make_run_row()]}],
        [{"status": "OK", "result": []}],
        [
            {
                "status": "OK",
                "result": [make_run_row(plan_revision=2, final_revisions_used=1, final_revision_target="questions")],
            }
        ],
    ]
    rev_num = await repo.reserve_final_revision("run_abc12345", target_stage="questions", task_ids=["t1"])
    assert rev_num == 2
    assert saved_tasks[-1].id == "task_final_revision_run_abc1"

    db.responses = [
        [{"status": "OK", "result": {"id": "workflow_run:run_9", "created_at": now}}],
        [
            {"status": "OK", "result": None},
            {
                "status": "OK",
                "result": [
                    make_run_row("run_1"),
                    make_run_row("run_2"),
                    make_run_row("run_3"),
                ],
            },
        ],
    ]
    page = await repo.list_workflow_runs(
        workspace_id="ws_12345", status="running", run_type="static", limit=2, cursor="run_9"
    )
    assert len(page.items) == 2
    assert page.next_cursor == "run_2"
    assert db.calls[-2][0].startswith("SELECT id, created_at FROM ONLY")
    assert "created_at < $cur.created_at" in db.calls[-1][0]
    assert "ORDER BY created_at DESC, id DESC" in db.calls[-1][0]

    db.responses = [[{"status": "OK", "result": None}]]
    with pytest.raises(ValueError, match="Invalid run cursor"):
        await repo.list_workflow_runs(limit=2, cursor="run_missing")


@pytest.mark.asyncio
async def test_ledger_artifacts_mixin(monkeypatch):
    db = ScriptedDB()
    repo = SurrealLedgerRepository(db_client=db)

    art = Artifact(
        id="art_1",
        run_id="run_abc12345",
        task_id="t1",
        agent_execution_id="e1",
        type="evidence",
        title="Doc",
        surreal_record_id="source:s1",
        source_links=[SourceLink(title="Doc", url="https://a.test")],
        evidence=EvidenceProvenance(
            source_url="https://a.test",
            title="Doc",
            snippet="Text",
            confidence=0.9,
        ),
        content="plain text",
    )
    db.responses = [[{"status": "OK", "result": []}]]
    await repo.save_artifact(art)
    assert "surreal_record_id" in db.calls[-1][1]
    assert "evidence" in db.calls[-1][1]
    assert db.calls[-1][1]["content"] == {"text": "plain text"}

    with pytest.raises(ValueError, match="Invalid artifact review status"):
        await repo.set_artifact_review_status("art_1", "bogus")
    db.responses = [[{"status": "OK", "result": []}]]
    await repo.set_artifact_review_status("art_1", "superseded")

    art_row = {
        "id": "artifact:art_1",
        "run_id": "workflow_run:run_abc12345",
        "type": "finding",
        "title": "F",
        "content": {"ok": True},
        "review_status": "approved",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.responses = [[{"status": "OK", "result": [art_row]}]]
    listed = await repo.list_artifacts_for_run("run_abc12345", approved_only=False)
    assert len(listed) == 1 and listed[0].id == "art_1"

    with pytest.raises(ValueError, match="between 1 and 100"):
        await repo.list_artifacts_page("run_abc12345", None, 0)

    db.responses = [[{"status": "OK", "result": None}]]
    with pytest.raises(ValueError, match="Invalid artifact cursor"):
        await repo.list_artifacts_page("run_abc12345", "art_bad", 10)

    art_row2 = {**art_row, "id": "artifact:art_2"}
    db.responses = [
        [{"status": "OK", "result": {"id": "artifact:art_0"}}],
        [{"status": "OK", "result": [art_row, art_row2]}],
    ]
    art_page = await repo.list_artifacts_page("run_abc12345", "art_0", 1)
    assert len(art_page.items) == 1
    assert art_page.next_cursor == "art_1"

    tasks = [
        WorkflowTask(
            id="t1",
            run_id="run_abc12345",
            task_type="research",
            name="T1",
            assigned_agent="company-research",
            status="completed",
        ),
        WorkflowTask(
            id="t2",
            run_id="run_abc12345",
            task_type="synthesis",
            name="T2",
            assigned_agent="evidence-evaluator",
            dependencies=["t1"],
            status="running",
        ),
    ]
    monkeypatch.setattr(repo, "list_tasks_for_run", lambda rid: _async_val(tasks))
    tg = await repo.get_task_graph("run_abc12345")
    assert len(tg.nodes) == 2
    assert len(tg.edges) == 1 and tg.edges[0].source == "t1"

    dels = [
        Delegation(
            id="d1",
            run_id="run_abc12345",
            parent_execution_id="e_parent",
            child_execution_id="e_child1",
            parent_agent_id="company-research",
            child_agent_id="systems-deep-dive",
            delegation_task_id="t1",
            objective="Obj 1",
            reason="Need depth",
            status="rejected",
        ),
        Delegation(
            id="d2",
            run_id="run_abc12345",
            parent_execution_id="e_parent",
            child_execution_id="e_child2",
            parent_agent_id="company-research",
            child_agent_id="systems-deep-dive",
            delegation_task_id="t1",
            objective="Obj 2",
            reason="Need depth 2",
            status="running",
        ),
    ]
    monkeypatch.setattr(repo, "list_delegations_for_run", lambda rid: _async_val(dels))
    dg = await repo.get_delegation_graph("run_abc12345")
    assert len(dg.nodes) == 3
    assert len(dg.edges) == 2


class FakeQueue:
    def __init__(self) -> None:
        self.acked: list[str] = []
        self.rescheduled: list[dict[str, Any]] = []
        self.acquire_result: bool = True
        self.refresh_results: list[Any] = [True]
        self.release_raises: bool = False
        self.cancel_flag: bool = False
        self.cancel_raises: bool = False
        self.claim_results: list[Any] = []
        self.reset_idle_calls: list[tuple[str, str]] = []
        self.stream_key: str = "mensetsu:jobs:stream"
        self.closed: bool = False

    async def acquire_lease(self, run_id: str, token: str, ttl_ms: int = 30000) -> bool:
        return self.acquire_result

    async def refresh_lease(self, run_id: str, token: str, ttl_ms: int = 30000) -> bool:
        if not self.refresh_results:
            return True
        nxt = self.refresh_results.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt

    async def release_lease(self, run_id: str, token: str) -> None:
        if self.release_raises:
            raise RuntimeError("release error")

    async def reset_stream_idle(self, worker_id: str, msg_id: str) -> None:
        self.reset_idle_calls.append((worker_id, msg_id))

    async def ack_job(self, msg_id: str) -> None:
        self.acked.append(msg_id)

    async def reschedule_job(self, **kwargs: Any) -> str:
        self.rescheduled.append(kwargs)
        return "delayed:1"

    async def is_cancel_requested(self, run_id: str) -> bool:
        if self.cancel_raises:
            raise RuntimeError("redis error")
        return self.cancel_flag

    async def claim_job(self, worker_id: str, block_ms: int = 2000, min_idle_time: int = 30000):
        if not self.claim_results:
            return None
        nxt = self.claim_results.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt

    async def close(self) -> None:
        self.closed = True


class FakeWorkerLedger:
    def __init__(self) -> None:
        self.db = ScriptedDB()
        self.runs: dict[str, WorkflowRun] = {}
        self.tasks: dict[str, list[WorkflowTask]] = {}
        self.events: list[dict[str, Any]] = []
        self.swept: list[tuple[str, str]] = []
        self.transition_result: bool = True
        self.sweep_raises: bool = False
        self.get_run_raises: bool = False

    async def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        if self.get_run_raises:
            raise RuntimeError("db read failed")
        run = self.runs.get(run_id)
        return run.model_copy(deep=True) if run else None

    async def transition_workflow_run_status(
        self, run_id: str, to_status: str, from_statuses=(), updates=None
    ) -> bool:
        if not self.transition_result:
            return False
        run = self.runs.get(run_id)
        if run:
            self.runs[run_id] = run.model_copy(update={"status": to_status, **(updates or {})})
        return True

    async def list_tasks_for_run(self, run_id: str) -> list[WorkflowTask]:
        return list(self.tasks.get(run_id, []))

    async def append_event_transactional(self, **kwargs: Any) -> dict[str, Any]:
        self.events.append(kwargs)
        return kwargs

    async def sweep_run_to_terminal(self, run_id: str, reason: str = "") -> None:
        if self.sweep_raises:
            raise RuntimeError("sweep error")
        self.swept.append((run_id, reason))


def make_worker(queue: FakeQueue | None = None, ledger: FakeWorkerLedger | None = None):
    w = worker_module.DurableJobWorker(
        worker_id="w-test-1",
        max_concurrent_jobs=2,
        heartbeat_interval_s=0.01,
        lease_ttl_s=1.0,
        min_idle_time_ms=2000,
    )
    w.queue = queue or FakeQueue()
    w.ledger = ledger or FakeWorkerLedger()
    w.running = True
    return w


@pytest.mark.asyncio
async def test_worker_heartbeat_and_cancellation(monkeypatch):
    async def fast_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(worker_heartbeat.asyncio, "sleep", fast_sleep)

    q = FakeQueue()
    q.refresh_results = [False, True, False, False]
    w = make_worker(queue=q)
    lost = asyncio.Event()
    await w._heartbeat_loop("r1", "1-0", "tok", 5000, lost)
    assert lost.is_set()
    assert q.reset_idle_calls == [("w-test-1", "1-0")]

    q2 = FakeQueue()
    q2.refresh_results = [RuntimeError("e1"), RuntimeError("e2"), RuntimeError("e3")]
    w2 = make_worker(queue=q2)
    lost2 = asyncio.Event()
    await w2._heartbeat_loop("r1", "1-0", "tok", 5000, lost2)
    assert lost2.is_set()

    clock = [100.0]
    monkeypatch.setattr(worker_heartbeat.time, "monotonic", lambda: clock[0])
    q3 = FakeQueue()

    async def advance_sleep(_s: float) -> None:
        clock[0] += 10.0

    monkeypatch.setattr(worker_heartbeat.asyncio, "sleep", advance_sleep)
    w3 = make_worker(queue=q3)
    lost3 = asyncio.Event()
    await w3._heartbeat_loop("r1", "1-0", "tok", 5000, lost3)
    assert lost3.is_set()

    clock[0] = 100.0
    q4 = FakeQueue()
    q4.refresh_results = [RuntimeError("boom")]

    async def slow_step(_s: float) -> None:
        clock[0] += 3.0

    async def refresh_and_expire(run_id: str, token: str, ttl_ms: int = 30000):
        clock[0] += 10.0
        raise RuntimeError("boom after ttl")

    monkeypatch.setattr(worker_heartbeat.asyncio, "sleep", slow_step)
    q4.refresh_lease = refresh_and_expire
    w4 = make_worker(queue=q4)
    lost4 = asyncio.Event()
    await w4._heartbeat_loop("r1", "1-0", "tok", 5000, lost4)
    assert lost4.is_set()

    monkeypatch.setattr(worker_heartbeat.asyncio, "sleep", fast_sleep)
    w5 = make_worker()
    lost5 = asyncio.Event()
    lost5.set()
    assert await w5._watch_cancellation("r1", lost5) == "lease_lost"

    q6 = FakeQueue()
    q6.cancel_flag = True
    l6 = FakeWorkerLedger()
    l6.runs["r1"] = make_run_model("r1", status="cancelled")
    w6 = make_worker(q6, l6)
    assert await w6._watch_cancellation("r1", asyncio.Event()) == "cancelled"

    q7 = FakeQueue()
    q7.cancel_raises = True
    l7 = FakeWorkerLedger()
    l7.get_run_raises = True
    w7 = make_worker(q7, l7)
    poll_count = [0]

    async def poll_sleep(_s: float) -> None:
        poll_count[0] += 1
        clock[0] += 2.0
        if poll_count[0] >= 2:
            l7.get_run_raises = False
            l7.runs["r1"] = make_run_model("r1", status="cancelled")

    monkeypatch.setattr(worker_heartbeat.asyncio, "sleep", poll_sleep)
    assert await w7._watch_cancellation("r1", asyncio.Event()) == "cancelled"

    q8 = FakeQueue()
    l8 = FakeWorkerLedger()
    w8 = make_worker(q8, l8)
    lost8 = asyncio.Event()
    lost8.set()
    await w8._close_cancelled_job("r1", "m1", lost8)
    assert q8.acked == []

    lost8.clear()
    l8.sweep_raises = True
    await w8._close_cancelled_job("r1", "m1", lost8)
    assert q8.acked == ["m1"]

    lost9 = asyncio.Event()

    async def lose_during_sweep(rid: str, reason: str = ""):
        lost9.set()

    l8.sweep_run_to_terminal = lose_during_sweep
    await w8._close_cancelled_job("r1", "m2", lost9)
    assert q8.acked == ["m1"]


@pytest.mark.asyncio
async def test_worker_claims_and_cli(monkeypatch):
    async def no_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(worker_claims.asyncio, "sleep", no_sleep)

    q = FakeQueue()
    q.acquire_result = False
    w = make_worker(q)
    assert await w._acquire_job_lease("r1") is None

    q.acquire_result = True
    lease = await w._acquire_job_lease("r1")
    assert lease is not None
    q.release_raises = True
    await w._release_job_lease("r1", lease[0])

    executed: list[dict[str, Any]] = []

    async def fake_exec(job_data: dict[str, Any]) -> None:
        executed.append(job_data)

    w.execute_job = fake_exec
    q.claim_results = [
        {"run_id": "r1", "msg_id": "1-0", "payload": {}},
        None,
        redis.exceptions.ConnectionError("transient 1"),
        redis.exceptions.ConnectionError("transient 2"),
        redis.exceptions.ConnectionError("transient 3"),
        RuntimeError("unexpected"),
    ]
    orig_claim = q.claim_job

    async def stop_after_empty(worker_id: str, block_ms: int = 2000, min_idle_time: int = 30000):
        if not q.claim_results:
            w.running = False
            return None
        return await orig_claim(worker_id, block_ms=block_ms, min_idle_time=min_idle_time)

    q.claim_job = stop_after_empty
    await w._claim_loop()
    if w._in_flight_tasks:
        await asyncio.gather(*w._in_flight_tasks)
    assert len(executed) == 1

    monkeypatch.delenv("LLM_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="LLM_OPENAI_BASE_URL"):
        worker_module._require_llm_env()

    monkeypatch.setenv("LLM_OPENAI_BASE_URL", "https://llm.test/v1")
    monkeypatch.setenv("LLM_OPENAI_API_KEY", "sk-test")
    worker_module._require_llm_env()

    started = [False]

    class FakeWorkerCli:
        async def start(self):
            started[0] = True

        async def stop(self):
            return None

    monkeypatch.setattr(worker_module, "DurableJobWorker", FakeWorkerCli)
    loop = asyncio.get_running_loop()
    monkeypatch.setattr(loop, "add_signal_handler", lambda *a, **kw: (_ for _ in ()).throw(NotImplementedError()))
    await worker_module.run_worker_cli()
    assert started[0] is True


@pytest.mark.asyncio
async def test_worker_run_mixin_all_paths(monkeypatch):
    monkeypatch.setattr(
        "src.generation.progress.update_workspace_progress",
        lambda **kw: _async_val(None),
    )

    q = FakeQueue()
    wl = FakeWorkerLedger()
    w = make_worker(q, wl)

    async def noop_hb(*args, **kwargs):
        await asyncio.sleep(10)

    async def noop_watch(*args, **kwargs):
        await asyncio.sleep(10)
        return "cancelled"

    w._heartbeat_loop = noop_hb
    w._watch_cancellation = noop_watch

    q.acquire_result = False
    await w.execute_job({"run_id": "r0", "msg_id": "m0", "payload": {}})
    assert q.acked == []
    q.acquire_result = True

    wl.runs["r_canc"] = make_run_model("r_canc", status="cancelled")
    await w.execute_job({"run_id": "r_canc", "msg_id": "m_canc", "payload": {}})
    assert "m_canc" in q.acked

    wl.runs["r_term"] = make_run_model("r_term", status="completed")
    await w.execute_job({"run_id": "r_term", "msg_id": "m_term", "payload": {}})
    assert "m_term" in q.acked

    wl.runs["r_race"] = make_run_model("r_race", status="pending")
    wl.transition_result = False

    async def get_cancelled_on_second(rid: str):
        if rid == "r_race":
            if wl.runs["r_race"].status == "pending":
                wl.runs["r_race"] = wl.runs["r_race"].model_copy(update={"status": "cancelled"})
                return make_run_model("r_race", status="pending")
            return wl.runs["r_race"]
        return wl.runs.get(rid)

    orig_get_run = wl.get_workflow_run
    wl.get_workflow_run = get_cancelled_on_second
    assert await w._prepare_run("r_race", "m_race", {}, asyncio.Event()) is False
    wl.get_workflow_run = orig_get_run
    wl.transition_result = True

    class FakeSaver:
        def __init__(self, tup):
            self.tup = tup

        async def aget_tuple(self, cfg):
            return self.tup

    class FakeGraph:
        def __init__(self, behavior):
            self.behavior = behavior

        async def ainvoke(self, inp, config=None):
            await self.behavior(inp, config)

    payload_base = {
        "workflow_id": "interview-preparation-static",
        "workspace_id": "ws_1",
        "company_name": "Acme",
        "role_title": "Staff Eng",
    }

    w._saver = FakeSaver(SimpleNamespace(metadata={"step": 3}))
    wl.runs["r_ok"] = make_run_model("r_ok", status="pending")
    wl.tasks["r_ok"] = [
        WorkflowTask(
            id="t1", run_id="r_ok", task_type="research", name="T1", assigned_agent="company-research", status="pending"
        )
    ]

    async def complete_run(inp, cfg):
        wl.runs["r_ok"] = wl.runs["r_ok"].model_copy(update={"status": "completed"})

    w._build_workflow = lambda rid, pl, cp: (FakeGraph(complete_run), None)
    await w.execute_job({"run_id": "r_ok", "msg_id": "m_ok", "payload": payload_base, "reclaimed": True})
    assert "m_ok" in q.acked
    assert any(e["event_type"] == "execution.resumed" for e in wl.events)
    assert any(e["event_type"] == "worker.recovered" for e in wl.events)

    wl.runs["r_w_lease"] = make_run_model("r_w_lease", status="running")
    w._saver = None
    w._watch_cancellation = lambda rid, ev: _async_val("lease_lost")
    w._build_workflow = lambda rid, pl, cp: (FakeGraph(lambda i, c: asyncio.sleep(10)), {})
    await w.execute_job({"run_id": "r_w_lease", "msg_id": "m_wl", "payload": payload_base})
    assert "m_wl" not in q.acked

    wl.runs["r_w_canc"] = make_run_model("r_w_canc", status="running")
    w._watch_cancellation = lambda rid, ev: _async_val("cancelled")
    await w.execute_job({"run_id": "r_w_canc", "msg_id": "m_wc", "payload": payload_base})
    assert "m_wc" in q.acked

    w._watch_cancellation = noop_watch
    wl.runs["r_post_canc"] = make_run_model("r_post_canc", status="running")

    async def mark_cancelled(inp, cfg):
        wl.runs["r_post_canc"] = wl.runs["r_post_canc"].model_copy(update={"status": "cancelled"})

    w._build_workflow = lambda rid, pl, cp: (FakeGraph(mark_cancelled), {})
    await w.execute_job({"run_id": "r_post_canc", "msg_id": "m_pc", "payload": payload_base})
    assert "m_pc" in q.acked

    wl.runs["r_incomp"] = make_run_model("r_incomp", status="running", started_at=datetime.now(timezone.utc))

    async def noop_graph(inp, cfg):
        return None

    w._build_workflow = lambda rid, pl, cp: (FakeGraph(noop_graph), {})
    await w.execute_job({"run_id": "r_incomp", "msg_id": "m_inc", "payload": payload_base})
    assert wl.runs["r_incomp"].status == "failed"
    assert "m_inc" in q.acked

    wl.runs["r_lost_ack"] = make_run_model("r_lost_ack", status="running")

    async def complete_and_lose(inp, cfg):
        wl.runs["r_lost_ack"] = wl.runs["r_lost_ack"].model_copy(update={"status": "completed"})
        from src.agents.runtime import current_lost_lease_var

        ev = current_lost_lease_var.get()
        assert ev is not None
        ev.set()

    w._build_workflow = lambda rid, pl, cp: (FakeGraph(complete_and_lose), {})
    await w.execute_job({"run_id": "r_lost_ack", "msg_id": "m_la", "payload": payload_base})
    assert "m_la" not in q.acked

    wl.runs["r_retry"] = make_run_model("r_retry", status="running")
    await w._handle_job_failure(
        "r_retry", "m_ret", {"attempt_count": 1, "workspace_id": "ws_1"}, TimeoutError("net timeout"), asyncio.Event()
    )
    assert len(q.rescheduled) == 1
    assert any(e["event_type"] == "workflow.retrying" for e in wl.events)

    lost_ev = asyncio.Event()
    lost_ev.set()
    await w._handle_job_failure("r_retry", "m_lost", {}, RuntimeError("err"), lost_ev)

    wl.runs["r_fcanc"] = make_run_model("r_fcanc", status="cancelled")
    await w._handle_job_failure("r_fcanc", "m_fc", {}, RuntimeError("err"), asyncio.Event())
    assert "m_fc" in q.acked

    wl.runs["r_fterm"] = make_run_model("r_fterm", status="running")
    wl.transition_result = False
    await w._handle_job_failure("r_fterm", "m_ft", {}, RuntimeError("err"), asyncio.Event())
    assert "m_ft" in q.acked
    wl.transition_result = True

    wl.runs["r_sweep_err"] = make_run_model("r_sweep_err", status="running", started_at=datetime.now(timezone.utc))
    wl.sweep_raises = True
    monkeypatch.setattr(
        "src.generation.progress.update_workspace_progress",
        lambda **kw: _raise_async(RuntimeError("ws prog fail")),
    )
    await w._handle_job_failure(
        "r_sweep_err", "m_se", {"workspace_id": "ws_1"}, ValueError("bad"), asyncio.Event()
    )
    assert "m_se" in q.acked
    wl.sweep_raises = False

    await w._set_workspace_progress({}, "failed", 0)

    w_build = make_worker(q, wl)
    monkeypatch.setattr(worker_module, "build_static_workflow", lambda **kw: "static_graph")
    monkeypatch.setattr(
        "src.orchestration.hybrid_workflow.build_hybrid_workflow", lambda **kw: "hybrid_graph"
    )
    monkeypatch.setattr(worker_run, "build_dynamic_workflow", lambda **kw: "dynamic_graph")
    g1, s1 = w_build._build_workflow("r1", {**payload_base, "workflow_id": "interview-preparation-static"}, None)
    assert g1 == "static_graph" and s1 is not None
    g2, s2 = w_build._build_workflow("r1", {**payload_base, "workflow_id": "interview-preparation-hybrid"}, None)
    assert g2 == "hybrid_graph" and s2 is not None
    g3, s3 = w_build._build_workflow("r1", {**payload_base, "workflow_id": "interview-preparation-dynamic"}, object())
    assert g3 == "dynamic_graph" and s3 is None

    await w._semaphore.acquire()
    w.execute_job = lambda jd: _async_val(None)
    await w._wrapped_execute({"run_id": "r1"})


@pytest.mark.asyncio
async def test_workflow_service_all_methods(monkeypatch):
    class ServiceFakeLedger:
        def __init__(self):
            self.runs: dict[str, WorkflowRun] = {}
            self.events: list[dict[str, Any]] = []
            self.transition_ok: bool = True
            self.sweep_raises: bool = False
            self.tool_inv: ToolInvocation | None = None

        async def create_idempotent_workflow_run(self, run, rec_id, req_hash):
            self.runs[run.id] = run
            return run, True

        async def create_workflow_run(self, run):
            self.runs[run.id] = run
            return run

        async def get_workflow_run(self, run_id: str):
            return self.runs.get(run_id)

        async def update_workflow_run(self, run_id: str, updates: dict[str, Any]):
            if run_id in self.runs:
                self.runs[run_id] = self.runs[run_id].model_copy(update=updates)

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)
            return kwargs

        async def list_workflow_runs(self, **kwargs):
            return RunsPageResponse(items=list(self.runs.values()), next_cursor=None)

        async def transition_workflow_run_status(self, run_id, to_status, from_statuses=(), updates=None):
            if not self.transition_ok:
                return False
            self.runs[run_id] = self.runs[run_id].model_copy(update={"status": to_status, **(updates or {})})
            return True

        async def sweep_run_to_terminal(self, run_id: str, reason: str = ""):
            if self.sweep_raises:
                raise RuntimeError("sweep fail")

        async def get_task(self, run_id: str, task_id: str):
            return WorkflowTask(
                id=task_id, run_id=run_id, task_type="research", name="T", assigned_agent="planner"
            )

        async def list_agent_executions_page(self, run_id, cursor, limit):
            return AgentExecutionsPageResponse(items=[], next_cursor=None)

        async def get_agent_execution(self, run_id, exec_id):
            return AgentExecution(id=exec_id, run_id=run_id, task_id="t1", agent_id="planner")

        async def list_tools_for_execution(self, execution_id, cursor, limit):
            return ToolInvocationsPageResponse(items=[], next_cursor=None)

        async def get_tool_invocation(self, run_id, tool_invocation_id):
            return self.tool_inv

        async def list_delegations_page(self, run_id, cursor, limit):
            return DelegationsPageResponse(items=[], next_cursor=None)

        async def list_artifacts_page(self, run_id, cursor, limit):
            return ArtifactsPageResponse(items=[], next_cursor=None)

        async def get_logs_page(self, **kwargs):
            return LogsPageResponse(items=[], next_cursor=None)

        async def get_task_graph(self, run_id):
            return TaskGraphResponse(nodes=[], edges=[])

        async def get_delegation_graph(self, run_id):
            return DelegationGraphResponse(nodes=[], edges=[])

        async def get_events_history(self, run_id, after_seq, limit):
            return EventsHistoryPageResponse(events=[], next_after_seq=None, last_seq=0)

    class ServiceFakeQueue:
        def __init__(self):
            self.enqueued: list[dict[str, Any]] = []
            self.cancel_raises: bool = False

        async def enqueue_job(self, **kwargs):
            self.enqueued.append(kwargs)
            return "1-0"

        async def cancel_run(self, run_id: str):
            if self.cancel_raises:
                raise RuntimeError("redis cancel err")

    fl = ServiceFakeLedger()
    fq = ServiceFakeQueue()
    monkeypatch.setattr(service, "get_ledger", lambda: fl)
    monkeypatch.setattr(service, "job_queue", fq)
    monkeypatch.setattr(service_commands, "get_ledger", lambda: fl)
    monkeypatch.setattr(service_commands, "job_queue", fq)
    monkeypatch.setattr(service_queries, "get_ledger", lambda: fl)

    defs = await service.WorkflowService.list_definitions()
    assert len(defs) >= 1

    with pytest.raises(ValueError, match="Unknown workflow_id"):
        await service.WorkflowService.create_run("ws1", "u1", workflow_id="nope")

    r1 = await service.WorkflowService.create_run("ws1", "u1", workflow_id=defs[0].id)
    assert r1.last_seq == 1
    r2 = await service.WorkflowService.create_run(
        "ws1", "u1", workflow_id=defs[0].id, idempotency_key="k1"
    )
    assert r2.id in fl.runs

    with pytest.raises(KeyError):
        await service.WorkflowService.resume_plan("missing", "more depth")
    resumed = await service.WorkflowService.resume_plan(r1.id, "focus on consensus")
    assert resumed["plan_revision"] == 2

    with pytest.raises(ValueError, match="Maximum 100"):
        await service.WorkflowService.list_runs(run_ids=[f"r{i}" for i in range(101)])
    by_ids = await service.WorkflowService.list_runs(run_ids=[r1.id, "missing"])
    assert len(by_ids.items) == 1
    all_runs = await service.WorkflowService.list_runs(workspace_id="ws1")
    assert len(all_runs.items) == 2

    assert (await service.WorkflowService.get_run(r1.id)).id == r1.id

    with pytest.raises(KeyError):
        await service.WorkflowService.cancel_run("missing")

    fl.runs["r_done"] = make_run_model("r_done", status="completed")
    assert (await service.WorkflowService.cancel_run("r_done")).status == "completed"

    fq.cancel_raises = True
    fl.transition_ok = False
    assert (await service.WorkflowService.cancel_run(r1.id)).status == "pending"
    fl.transition_ok = True
    fl.sweep_raises = True
    cancelled = await service.WorkflowService.cancel_run(r1.id)
    assert cancelled.status == "cancelled"

    assert (await service.WorkflowService.get_task(r1.id, "t1")).id == "t1"
    assert (await service.WorkflowService.list_agents(r1.id)).items == []
    assert (await service.WorkflowService.get_agent(r1.id, "e1")).id == "e1"
    assert (await service.WorkflowService.list_agent_tools(r1.id, "e1")).items == []

    assert await service.WorkflowService.get_tool_output(r1.id, "tool1") is None
    fl.tool_inv = ToolInvocation(
        id="tool1",
        execution_id="e1",
        tool_name="read_source",
        output_summary="A面接B",
    )
    out = await service.WorkflowService.get_tool_output(r1.id, "tool1", offset=2, limit=2)
    assert out is not None
    assert out.offset == 4
    assert out.has_more is True

    out_start = await service.WorkflowService.get_tool_output(r1.id, "tool1", offset=-5, limit=2)
    assert out_start is not None and out_start.offset == 0 and out_start.content == "A面"

    assert (await service.WorkflowService.list_delegations(r1.id)).items == []
    assert (await service.WorkflowService.list_artifacts(r1.id)).items == []
    assert (await service.WorkflowService.get_logs(r1.id)).items == []
    assert (await service.WorkflowService.get_task_graph(r1.id)).nodes == []
    assert (await service.WorkflowService.get_delegation_graph(r1.id)).nodes == []
    assert (await service.WorkflowService.get_events_history(r1.id)).events == []


@pytest.mark.asyncio
async def test_list_workflow_runs_paginates_on_created_at_and_id():
    db = ScriptedDB()
    repo = SurrealLedgerRepository(db_client=db)
    now = datetime.now(timezone.utc).isoformat()
    db.responses = [
        [{"status": "OK", "result": {"id": "workflow_run:run_5", "created_at": now}}],
        [
            {"status": "OK", "result": None},
            {
                "status": "OK",
                "result": [
                    make_run_row("run_a"),
                    make_run_row("run_b"),
                    make_run_row("run_c"),
                ],
            },
        ],
    ]
    page = await repo.list_workflow_runs(limit=2, cursor="run_5")
    assert [item.id for item in page.items] == ["run_a", "run_b"]
    assert page.next_cursor == "run_b"
    assert db.calls[0][0].startswith("SELECT id, created_at FROM ONLY")
    page_query, page_vars = db.calls[1]
    assert "created_at < $cur.created_at" in page_query
    assert "id < $cur.id" in page_query
    assert "ORDER BY created_at DESC, id DESC" in page_query
    assert page_vars["cursor"] == "run_5"
    assert page_vars["limit"] == 3

    db.responses = [
        [
            {"status": "OK", "result": None},
            {"status": "OK", "result": [make_run_row("run_a"), make_run_row("run_b")]},
        ],
    ]
    page = await repo.list_workflow_runs(limit=2)
    assert page.next_cursor is None

    db.responses = [[{"status": "OK", "result": None}]]
    with pytest.raises(ValueError, match="Invalid run cursor"):
        await repo.list_workflow_runs(limit=2, cursor="run_missing")


@pytest.mark.asyncio
async def test_resume_plan_rejects_terminal_and_reuses_real_inputs(monkeypatch):
    class FakeLedger:
        def __init__(self):
            self.runs: dict[str, WorkflowRun] = {}
            self.db: Any = None

        async def get_workflow_run(self, run_id: str):
            return self.runs.get(run_id)

        async def update_workflow_run(self, run_id: str, updates: dict[str, Any]):
            self.runs[run_id] = self.runs[run_id].model_copy(update=updates)

        async def append_event_transactional(self, **kwargs):
            return kwargs

    class FakeRedis:
        def __init__(self):
            self.kv: dict[str, Any] = {}

        async def set(self, key: str, value: Any, ex=None, nx: bool = False):
            if nx and key in self.kv:
                return False
            self.kv[key] = value
            return True

        async def get(self, key: str):
            return self.kv.get(key)

        async def delete(self, key: str):
            self.kv.pop(key, None)

    class FakeQueue:
        def __init__(self):
            self.enqueued: list[dict[str, Any]] = []
            self.redis = FakeRedis()

        async def get_client(self):
            return self.redis

        async def enqueue_job(self, **kwargs):
            self.enqueued.append(kwargs)

    class FakeDb:
        async def execute_query(self, query: str, vars: dict[str, Any] | None = None):
            if "workspace" in query:
                return [
                    {
                        "status": "OK",
                        "result": [
                            {
                                "company_name": "DB Company",
                                "role_title": "DB Role",
                                "seniority": "senior",
                            }
                        ],
                    }
                ]
            if "resume" in query:
                return [{"status": "OK", "result": {"raw_text": "db resume"}}]
            if "job_description" in query:
                return [{"status": "OK", "result": {"raw_text": "db jd"}}]
            return [{"status": "OK", "result": None}]

    ledger = FakeLedger()
    queue = FakeQueue()
    live = make_run_model("run_live", status="running", plan_revision=2)
    terminal = make_run_model("run_done", status="completed")
    stored = make_run_model("run_stored", status="running")
    ledger.runs = {run.id: run for run in (live, terminal, stored)}
    queue.redis.kv[f"mensetsu:create_payload:{stored.id}"] = json.dumps(
        {
            "company_name": "Stored Company",
            "role_title": "Stored Role",
            "company_urls": ["https://stored.example"],
            "resume_text": "stored resume",
            "job_description": "stored jd",
            "llm_config": {"model": "gpt-x"},
        }
    )
    monkeypatch.setattr(service_commands, "get_ledger", lambda: ledger)
    monkeypatch.setattr(service_commands, "job_queue", queue)

    with pytest.raises(ValueError, match="cannot resume planning"):
        await service.WorkflowService.resume_plan(terminal.id, "again")

    result = await service.WorkflowService.resume_plan(stored.id, "new focus")
    assert result["plan_revision"] == 2
    stored_payload = queue.enqueued[-1]["payload"]
    assert stored_payload["company_name"] == "Stored Company"
    assert stored_payload["role_title"] == "Stored Role"
    assert stored_payload["company_urls"] == ["https://stored.example"]
    assert stored_payload["resume_text"] == "stored resume"
    assert stored_payload["job_description"] == "stored jd"
    assert stored_payload["llm_config"] == {"model": "gpt-x"}
    assert stored_payload["user_prompt"] == "new focus"
    assert stored_payload["plan_revision"] == 2
    assert stored_payload["resume_plan"] is True

    ledger.db = FakeDb()
    result = await service.WorkflowService.resume_plan(live.id, "from db")
    assert result["plan_revision"] == 3
    db_payload = queue.enqueued[-1]["payload"]
    assert db_payload["company_name"] == "DB Company"
    assert db_payload["role_title"] == "DB Role"
    assert db_payload["resume_text"] == "db resume"
    assert db_payload["job_description"] == "db jd"
    assert db_payload["seniority"] == "senior"
    assert "Target Company" not in json.dumps(db_payload)
    assert "Target Role" not in json.dumps(db_payload)


@pytest.mark.asyncio
async def test_redis_queue_operations(monkeypatch):
    class FakePubSub:
        def __init__(self, messages: list[Any]):
            self.messages = list(messages)
            self.unsubscribed = False
            self.closed = False

        async def subscribe(self, channel: str):
            return None

        async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 1.0):
            return self.messages.pop(0) if self.messages else None

        async def unsubscribe(self, channel: str):
            self.unsubscribed = True

        async def close(self):
            self.closed = True

    class FakeRedisClient:
        def __init__(self):
            self.kv: dict[str, Any] = {}
            self.zsets: dict[str, dict[str, float]] = {}
            self.xgroup_error: Exception | None = None
            self.autoclaim_result: Any = ("0-0", [])
            self.autoclaim_raises: bool = False
            self.xreadgroup_result: Any = []
            self.xclaim_raises: bool = False
            self.eval_results: list[Any] = []
            self.published: list[tuple[str, str]] = []
            self.acked: list[str] = []
            self.closed: bool = False
            self.pubsub_obj: FakePubSub = FakePubSub(
                [{"type": "subscribe", "data": 1}, {"type": "message", "data": '{"seq":1}'}]
            )

        async def xgroup_create(self, **kwargs):
            if self.xgroup_error:
                raise self.xgroup_error

        async def zadd(self, key: str, mapping: dict[str, float]):
            self.zsets.setdefault(key, {}).update(mapping)

        async def xadd(self, **kwargs):
            return "100-0"

        async def eval(self, script: str, numkeys: int, *args):
            if self.eval_results:
                return self.eval_results.pop(0)
            return "eval-1"

        async def xautoclaim(self, **kwargs):
            if self.autoclaim_raises:
                raise RuntimeError("autoclaim error")
            return self.autoclaim_result

        async def xreadgroup(self, **kwargs):
            return self.xreadgroup_result

        async def xack(self, stream, group, msg_id):
            self.acked.append(msg_id)

        async def set(self, key: str, value: Any, px=None, ex=None, nx=False):
            if nx and key in self.kv:
                return False
            self.kv[key] = value
            return True

        async def get(self, key: str):
            return self.kv.get(key)

        async def delete(self, key: str):
            self.kv.pop(key, None)

        async def xclaim(self, **kwargs):
            if self.xclaim_raises:
                raise RuntimeError("xclaim error")

        async def publish(self, channel: str, payload: str):
            self.published.append((channel, payload))

        def pubsub(self):
            return self.pubsub_obj

        async def aclose(self):
            self.closed = True

    fake_redis = FakeRedisClient()
    fake_redis.xgroup_error = RuntimeError("some non-busygroup warning")
    monkeypatch.setattr(redis_stream_ops.aioredis, "from_url", lambda *a, **kw: fake_redis)

    q = redis_queue.RedisStreamJobQueue(redis_url="redis://fake", stream_key="s", group_name="g")
    assert await q.get_client() is fake_redis

    delayed_id = await q.enqueue_job("r1", {"a": 1}, delay_ms=500)
    assert delayed_id.startswith("delayed:")
    dedup_id = await q.enqueue_job("r1", {"a": 1}, deduplicate_by_run_id=True)
    assert dedup_id == "eval-1"
    immediate_id = await q.enqueue_job("r1", {"a": 1})
    assert immediate_id == "100-0"

    with pytest.raises(ValueError, match="delay_ms"):
        await q.reschedule_job("r1", {}, "1-0", delay_ms=-1)
    with pytest.raises(ValueError, match="delay_ms"):
        await q.reschedule_job("r1", {}, "1-0", delay_ms=True)
    with pytest.raises(ValueError, match="msg_id is required"):
        await q.reschedule_job("r1", {}, "", delay_ms=0)
    assert await q.reschedule_job("r1", {"a": 1}, "1-0", delay_ms=100) == "eval-1"

    with pytest.raises(ValueError, match="integer"):
        await q.claim_job("w1", min_idle_time=True)
    with pytest.raises(ValueError, match="greater than or equal to zero"):
        await q.claim_job("w1", min_idle_time=-5)

    fake_redis.autoclaim_result = (
        "0-0",
        [("2-0", {"run_id": "r1", "payload": json.dumps({"x": 1})})],
    )
    reclaimed = await q.claim_job("w1")
    assert reclaimed is not None and reclaimed["reclaimed"] is True

    fake_redis.autoclaim_raises = True
    fake_redis.xreadgroup_result = [
        ("s", [("3-0", {"run_id": "r2", "payload": json.dumps({"y": 2})})])
    ]
    fresh = await q.claim_job("w1")
    assert fresh is not None and fresh["reclaimed"] is False

    fake_redis.xreadgroup_result = []
    assert await q.claim_job("w1") is None

    await q.ack_job("3-0")
    assert fake_redis.acked == ["3-0"]

    assert await q.acquire_lease("r1", "tok1", ttl_ms=1000) is True
    assert await q.acquire_lease("r1", "tok2", ttl_ms=1000) is False
    fake_redis.eval_results = [1, 0]
    assert await q.refresh_lease("r1", "tok1") is True
    assert await q.refresh_lease("r1", "tok2") is False
    await q.release_lease("r1", "tok1")

    await q.reset_stream_idle("w1", "3-0")
    fake_redis.xclaim_raises = True
    await q.reset_stream_idle("w1", "3-0")

    await q.set_lease_heartbeat("r2", "tok_hb", ttl_seconds=10)
    assert await q.verify_lease_token("r2", "tok_hb") is True
    assert await q.verify_lease_token("r2", "other") is False

    await q.cancel_run("r2")
    assert await q.is_cancel_requested("r2") is True
    await q.clear_cancel_request("r2")
    assert await q.is_cancel_requested("r2") is False

    await q.publish_event("r2", '{"seq":1}')
    assert fake_redis.published == [("mensetsu:events:r2", '{"seq":1}')]

    gen = q.subscribe_events("r2")
    received = await anext(gen)
    assert received == '{"seq":1}'
    await gen.aclose()
    assert fake_redis.pubsub_obj.unsubscribed and fake_redis.pubsub_obj.closed

    await q.close()
    assert fake_redis.closed is True
    assert q.client is None


async def _async_val(val: Any):
    return val


async def _async_append(lst: list[Any], item: Any):
    lst.append(item)


async def _raise_async(exc: Exception):
    raise exc
