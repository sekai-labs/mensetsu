import asyncio
import json
import runpy
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import grpc
import src.contracts.export_schema as export_schema_module
import src.grpc.control_servicer as control_servicer_module
import src.grpc.health_servicer as health_servicer_module
import src.grpc.streaming_servicer as streaming_servicer_module
import src.main as main_module
import src.orchestration.runtime.worker as runtime_worker_module
import src.worker as worker_module
from src.evals import (
    EvalMetricResult,
    OutputQualityError,
    _field,
    _mapping,
    _missing_reason,
    validate_run_outputs,
)
from src.grpc.auth_interceptor import GrpcAuthInterceptor, get_internal_token, validate_token
from src.grpc.control_servicer import DataControlServicer
from src.grpc.health_servicer import HealthServicer
from src.grpc.streaming_servicer import WorkflowEventStreamServicer
from src.grpc.v1 import control_pb2, health_pb2, streaming_pb2
from src.orchestration.ledger import IdempotencyConflict


class FakeContext:
    def __init__(self):
        self.initial_metadata_sent = []
        self.aborted = []

    async def send_initial_metadata(self, metadata):
        self.initial_metadata_sent.append(metadata)

    async def abort(self, code, details):
        self.aborted.append((code, details))
        raise RuntimeError(f"aborted:{code}:{details}")


class FakeModel:
    def __init__(self, payload: dict):
        self._payload = payload

    def model_dump(self, mode=None):
        return dict(self._payload)

    def model_dump_json(self):
        return json.dumps(self._payload)


class FakeEvent:
    def __init__(self, seq: int, evt_type: str, ts=None, task_id=None, execution_id=None):
        self.seq = seq
        self.type = evt_type
        self.ts = ts if ts is not None else datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.task_id = task_id
        self.execution_id = execution_id

    def model_dump_json(self):
        return json.dumps({"seq": self.seq, "type": self.type})


@pytest.mark.asyncio
async def test_streaming_servicer_replay_live_gap_idle_ping_resub_unsub_and_errors(monkeypatch):
    monkeypatch.setattr(streaming_servicer_module, "SSE_IDLE_REPLAY_S", 0.01)
    monkeypatch.setattr(streaming_servicer_module, "SSE_PING_INTERVAL_S", 0.02)

    history_calls = []

    class FakeLedger:
        async def get_events_history(self, run_id, after_seq, limit=100):
            history_calls.append((run_id, after_seq))
            if run_id == "run-1":
                if after_seq == 0:
                    return SimpleNamespace(
                        events=[
                            FakeEvent(1, "workflow.started", task_id="t1", execution_id="e1"),
                        ],
                        next_after_seq=1,
                    )
                if after_seq == 1:
                    return SimpleNamespace(
                        events=[
                            FakeEvent(1, "workflow.started"),
                            FakeEvent(2, "task.started", ts="2026-01-01T00:00:02Z"),
                        ],
                        next_after_seq=None,
                    )
                if after_seq == 2:
                    return SimpleNamespace(
                        events=[
                            FakeEvent(3, "task.completed"),
                            FakeEvent(4, "task.completed"),
                        ],
                        next_after_seq=None,
                    )
                return SimpleNamespace(events=[], next_after_seq=None)
            if run_id == "run-terminal-replay":
                return SimpleNamespace(
                    events=[FakeEvent(1, "workflow.completed")],
                    next_after_seq=None,
                )
            if run_id == "run-ledger-boom":
                await asyncio.sleep(0)
                raise RuntimeError("ledger unavailable")
            return SimpleNamespace(events=[], next_after_seq=None)

    live_closed = []

    class FakeQueue:
        def subscribe_events(self, run_id):
            async def gen():
                try:
                    if run_id == "run-1":
                        yield json.dumps({"seq": "bad", "type": "ignored"})
                        yield json.dumps({"seq": 2, "type": "duplicate"})
                        yield json.dumps({"seq": 4, "type": "gap.trigger"})
                        await asyncio.sleep(0.03)
                        yield json.dumps(
                            {
                                "seq": 5,
                                "type": "workflow.completed",
                                "task_id": "t5",
                                "execution_id": "e5",
                                "created_at": "2026-01-01T00:00:05Z",
                            }
                        )
                    elif run_id == "run-stop":
                        return
                    else:
                        await asyncio.sleep(10.0)
                finally:
                    live_closed.append(run_id)

            return gen()

    servicer = WorkflowEventStreamServicer(ledger=FakeLedger(), queue=FakeQueue())
    context = FakeContext()

    async def client_messages():
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-1", after_seq=0)
        )
        await asyncio.sleep(0.08)
        yield streaming_pb2.EventStreamClientMessage(
            ack=streaming_pb2.AckMessage(run_id="run-1", ack_seq=5)
        )
        yield streaming_pb2.EventStreamClientMessage(
            ping=streaming_pb2.PingMessage(timestamp=12345)
        )
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-terminal-replay", after_seq=0)
        )
        await asyncio.sleep(0.02)
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-stop", after_seq=0)
        )
        await asyncio.sleep(0.02)
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-ledger-boom", after_seq=0)
        )
        await asyncio.sleep(0.02)
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-hold-1", after_seq=0)
        )
        await asyncio.sleep(0.01)
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-hold-2", after_seq=0)
        )
        await asyncio.sleep(0.01)
        yield streaming_pb2.EventStreamClientMessage(
            unsubscribe=streaming_pb2.UnsubscribeRunMessage(run_id="run-hold-2")
        )
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-hold-3", after_seq=0)
        )
        await asyncio.sleep(0.01)
        raise RuntimeError("client stream broke")

    frames = []
    async for frame in servicer.StreamWorkflowEvents(client_messages(), context):
        frames.append(frame)

    assert context.initial_metadata_sent == [()]
    run1_seqs = [f.seq for f in frames if f.run_id == "run-1" and f.event_type != "ping"]
    assert run1_seqs == [1, 2, 3, 4, 5]
    assert any(f.event_type == "ping" and "12345" in f.payload_json for f in frames)
    assert any(f.run_id == "run-terminal-replay" and f.is_terminal for f in frames)
    assert {"run-1", "run-ledger-boom", "run-stop"} <= set(live_closed)


@pytest.mark.asyncio
async def test_streaming_servicer_default_backends_and_early_disconnect(monkeypatch):
    class EmptyLedger:
        async def get_events_history(self, run_id, after_seq, limit=100):
            return SimpleNamespace(events=[], next_after_seq=None)

    class BlockingQueue:
        def subscribe_events(self, run_id):
            async def gen():
                await asyncio.sleep(10.0)
                yield "{}"

            return gen()

    monkeypatch.setattr(streaming_servicer_module, "get_ledger", lambda: EmptyLedger())
    monkeypatch.setattr(streaming_servicer_module, "job_queue", BlockingQueue())

    servicer = WorkflowEventStreamServicer()
    context = FakeContext()

    async def infinite_requests():
        yield streaming_pb2.EventStreamClientMessage(
            subscribe=streaming_pb2.SubscribeRunMessage(run_id="run-x", after_seq=0)
        )
        yield streaming_pb2.EventStreamClientMessage(
            ping=streaming_pb2.PingMessage(timestamp=99)
        )
        await asyncio.sleep(10.0)

    stream = servicer.StreamWorkflowEvents(infinite_requests(), context)
    first_frame = await anext(stream)
    assert first_frame.event_type == "ping"
    assert first_frame.run_id == "run-x"
    await stream.aclose()


@pytest.mark.asyncio
async def test_control_servicer_all_commands_and_error_mappings(monkeypatch):
    ws = control_servicer_module.WorkflowService

    async def list_definitions():
        return [FakeModel({"id": "wf-1"})]

    async def create_run(**kwargs):
        return FakeModel({"created": kwargs["workspace_id"], "llm": kwargs["llm_config"]})

    async def resume_plan(run_id, prompt, llm_config=None):
        return {"run_id": run_id, "prompt": prompt}

    async def list_runs(**kwargs):
        return FakeModel({"items": [], "limit": kwargs["limit"]})

    async def get_run(run_id):
        if run_id == "missing":
            return None
        if run_id == "conflict":
            raise IdempotencyConflict("duplicate key")
        if run_id == "keyerr":
            raise KeyError("missing key")
        if run_id == "valerr":
            raise ValueError("bad value")
        if run_id == "boom":
            raise RuntimeError("unexpected failure")
        return FakeModel({"run_id": run_id})

    async def cancel_run(run_id):
        return FakeModel({"run_id": run_id, "status": "cancelled"})

    async def get_task(run_id, task_id):
        return None if task_id == "missing" else FakeModel({"task_id": task_id})

    async def list_agents(**kwargs):
        return FakeModel({"agents": [], "limit": kwargs["limit"]})

    async def get_agent(run_id, execution_id):
        return None if execution_id == "missing" else FakeModel({"execution_id": execution_id})

    async def list_agent_tools(**kwargs):
        return FakeModel({"tools": [], "limit": kwargs["limit"]})

    async def get_tool_output(**kwargs):
        if kwargs["tool_invocation_id"] == "missing":
            return None
        return FakeModel({"output": "ok", "limit": kwargs["limit"]})

    async def list_delegations(**kwargs):
        return FakeModel({"delegations": []})

    async def list_artifacts(**kwargs):
        return FakeModel({"artifacts": []})

    async def get_logs(**kwargs):
        return FakeModel({"logs": [], "cursor": kwargs["cursor"]})

    async def get_task_graph(run_id):
        return FakeModel({"nodes": [], "run_id": run_id})

    async def get_delegation_graph(run_id):
        return FakeModel({"edges": [], "run_id": run_id})

    async def get_events_history(**kwargs):
        return FakeModel({"events": [], "after_seq": kwargs["after_seq"]})

    for name, fn in (
        ("list_definitions", list_definitions),
        ("create_run", create_run),
        ("resume_plan", resume_plan),
        ("list_runs", list_runs),
        ("get_run", get_run),
        ("cancel_run", cancel_run),
        ("get_task", get_task),
        ("list_agents", list_agents),
        ("get_agent", get_agent),
        ("list_agent_tools", list_agent_tools),
        ("get_tool_output", get_tool_output),
        ("list_delegations", list_delegations),
        ("list_artifacts", list_artifacts),
        ("get_logs", get_logs),
        ("get_task_graph", get_task_graph),
        ("get_delegation_graph", get_delegation_graph),
        ("get_events_history", get_events_history),
    ):
        monkeypatch.setattr(ws, name, staticmethod(fn))

    commands = [
        control_pb2.ControlCommand(correlation_id="ping", ping=control_pb2.PingControlCommand(timestamp=7)),
        control_pb2.ControlCommand(correlation_id="list_wf", list_workflows=control_pb2.ListWorkflowsCommand()),
        control_pb2.ControlCommand(
            correlation_id="create",
            create_run=control_pb2.CreateRunCommand(
                workspace_id="ws-1",
                user_id="u-1",
                workflow_id="wf-1",
                company_name="Acme",
                role_title="Staff",
                company_urls=["https://acme.org"],
                resume_text="CV",
                resume_upload_id="up-1",
                resume_filename="cv.pdf",
                job_description="JD",
                jd_url="https://acme.org/jd",
                seniority="staff",
                user_prompt="focus",
                workflow_mode="hybrid",
                llm_config_json='{"model":"gpt-4o"}',
                idempotency_key="idem-1",
            ),
        ),
        control_pb2.ControlCommand(
            correlation_id="resume",
            resume_plan=control_pb2.ResumePlanCommand(run_id="r1", prompt="continue"),
        ),
        control_pb2.ControlCommand(
            correlation_id="list_runs",
            list_runs=control_pb2.ListRunsCommand(
                run_ids=["r1"], workspace_id="ws-1", status="running", run_type="hybrid", limit=10, cursor="c1"
            ),
        ),
        control_pb2.ControlCommand(correlation_id="get_run_ok", get_run=control_pb2.GetRunCommand(run_id="r1")),
        control_pb2.ControlCommand(correlation_id="get_run_404", get_run=control_pb2.GetRunCommand(run_id="missing")),
        control_pb2.ControlCommand(correlation_id="cancel", cancel_run=control_pb2.CancelRunCommand(run_id="r1")),
        control_pb2.ControlCommand(
            correlation_id="task_ok", get_task=control_pb2.GetTaskCommand(run_id="r1", task_id="t1")
        ),
        control_pb2.ControlCommand(
            correlation_id="task_404", get_task=control_pb2.GetTaskCommand(run_id="r1", task_id="missing")
        ),
        control_pb2.ControlCommand(
            correlation_id="list_agents", list_agents=control_pb2.ListAgentsCommand(run_id="r1", cursor="c", limit=5)
        ),
        control_pb2.ControlCommand(
            correlation_id="agent_ok", get_agent=control_pb2.GetAgentCommand(run_id="r1", execution_id="e1")
        ),
        control_pb2.ControlCommand(
            correlation_id="agent_404", get_agent=control_pb2.GetAgentCommand(run_id="r1", execution_id="missing")
        ),
        control_pb2.ControlCommand(
            correlation_id="tools",
            list_agent_tools=control_pb2.ListAgentToolsCommand(run_id="r1", execution_id="e1", limit=10),
        ),
        control_pb2.ControlCommand(
            correlation_id="tool_out_ok",
            get_tool_output=control_pb2.GetToolOutputCommand(
                run_id="r1", tool_invocation_id="ti1", offset=0, limit=20
            ),
        ),
        control_pb2.ControlCommand(
            correlation_id="tool_out_404",
            get_tool_output=control_pb2.GetToolOutputCommand(
                run_id="r1", tool_invocation_id="missing", offset=0, limit=0
            ),
        ),
        control_pb2.ControlCommand(
            correlation_id="delegations",
            list_delegations=control_pb2.ListDelegationsCommand(run_id="r1", limit=10),
        ),
        control_pb2.ControlCommand(
            correlation_id="artifacts",
            list_artifacts=control_pb2.ListArtifactsCommand(run_id="r1", limit=10),
        ),
        control_pb2.ControlCommand(
            correlation_id="logs_bad_cursor",
            get_logs=control_pb2.GetLogsCommand(run_id="r1", cursor="abc"),
        ),
        control_pb2.ControlCommand(
            correlation_id="logs_ok",
            get_logs=control_pb2.GetLogsCommand(
                run_id="r1", cursor="42", limit=10, severity="INFO", task_id="t1", execution_id="e1"
            ),
        ),
        control_pb2.ControlCommand(
            correlation_id="task_graph", get_task_graph=control_pb2.GetTaskGraphCommand(run_id="r1")
        ),
        control_pb2.ControlCommand(
            correlation_id="del_graph", get_delegation_graph=control_pb2.GetDelegationGraphCommand(run_id="r1")
        ),
        control_pb2.ControlCommand(
            correlation_id="events",
            get_events_history=control_pb2.GetEventsHistoryCommand(run_id="r1", after_seq=3, limit=25),
        ),
        control_pb2.ControlCommand(correlation_id="unknown"),
        control_pb2.ControlCommand(correlation_id="err_409", get_run=control_pb2.GetRunCommand(run_id="conflict")),
        control_pb2.ControlCommand(correlation_id="err_404", get_run=control_pb2.GetRunCommand(run_id="keyerr")),
        control_pb2.ControlCommand(correlation_id="err_400", get_run=control_pb2.GetRunCommand(run_id="valerr")),
        control_pb2.ControlCommand(correlation_id="err_500", get_run=control_pb2.GetRunCommand(run_id="boom")),
    ]

    async def cmd_iter():
        for cmd in commands:
            yield cmd

    servicer = DataControlServicer()
    context = FakeContext()
    by_id = {}
    async for envelope in servicer.StreamControl(cmd_iter(), context):
        by_id[envelope.correlation_id] = envelope

    assert by_id["ping"].status_code == 200
    assert by_id["list_wf"].status_code == 200
    assert by_id["create"].status_code == 201
    assert json.loads(by_id["create"].payload_json)["llm"] == {"model": "gpt-4o"}
    assert by_id["resume"].status_code == 200
    assert by_id["list_runs"].status_code == 200
    assert by_id["get_run_ok"].status_code == 200
    assert by_id["get_run_404"].status_code == 404
    assert by_id["cancel"].status_code == 200
    assert by_id["task_ok"].status_code == 200
    assert by_id["task_404"].status_code == 404
    assert by_id["list_agents"].status_code == 200
    assert by_id["agent_ok"].status_code == 200
    assert by_id["agent_404"].status_code == 404
    assert by_id["tools"].status_code == 200
    assert by_id["tool_out_ok"].status_code == 200
    assert by_id["tool_out_404"].status_code == 404
    assert by_id["delegations"].status_code == 200
    assert by_id["artifacts"].status_code == 200
    assert by_id["logs_bad_cursor"].status_code == 400
    assert by_id["logs_ok"].status_code == 200
    assert by_id["task_graph"].status_code == 200
    assert by_id["del_graph"].status_code == 200
    assert by_id["events"].status_code == 200
    assert by_id["unknown"].status_code == 400
    assert by_id["err_409"].status_code == 409
    assert by_id["err_404"].status_code == 404
    assert by_id["err_400"].status_code == 400
    assert by_id["err_500"].status_code == 500


@pytest.mark.asyncio
async def test_auth_interceptor_token_validation_and_all_four_rpc_shapes(monkeypatch):
    monkeypatch.delenv("INTERNAL_SERVICE_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="fail-closed"):
        get_internal_token()
    assert validate_token("Bearer anything") is False

    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "   ")
    with pytest.raises(RuntimeError, match="fail-closed"):
        get_internal_token()

    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "  secret-tok  ")
    assert get_internal_token() == "secret-tok"
    assert validate_token(None) is False
    assert validate_token("") is False
    assert validate_token("secret-tok") is False
    assert validate_token("Basic secret-tok") is False
    assert validate_token("Bearer   ") is False
    assert validate_token("Bearer wrong") is False
    assert validate_token("bEaReR secret-tok") is True

    interceptor = GrpcAuthInterceptor()

    async def return_none(_details):
        return None

    details_missing = SimpleNamespace(method="/svc/Unknown", invocation_metadata=())
    assert await interceptor.intercept_service(return_none, details_missing) is None

    exempt_handler = object()

    async def return_exempt(_details):
        return exempt_handler

    exempt_details = SimpleNamespace(method="/grpc.health.v1.Health/Check", invocation_metadata=())
    assert await interceptor.intercept_service(return_exempt, exempt_details) is exempt_handler

    async def dummy_fn(req, ctx):
        return req

    valid_handler = grpc.unary_unary_rpc_method_handler(dummy_fn)

    async def return_valid(_details):
        return valid_handler

    authed_details = SimpleNamespace(
        method="/svc/DoWork",
        invocation_metadata=(("authorization", "Bearer secret-tok"),),
    )
    assert await interceptor.intercept_service(return_valid, authed_details) is valid_handler

    shapes = [
        (grpc.stream_stream_rpc_method_handler(dummy_fn), "stream_stream"),
        (grpc.stream_unary_rpc_method_handler(dummy_fn), "stream_unary"),
        (grpc.unary_stream_rpc_method_handler(dummy_fn), "unary_stream"),
        (grpc.unary_unary_rpc_method_handler(dummy_fn), "unary_unary"),
    ]
    unauth_details = SimpleNamespace(method="/svc/Protected", invocation_metadata=())

    for orig_handler, attr in shapes:
        async def continuation(_details, h=orig_handler):
            return h

        replaced = await interceptor.intercept_service(continuation, unauth_details)
        ctx = FakeContext()
        with pytest.raises(RuntimeError, match="UNAUTHENTICATED"):
            await getattr(replaced, attr)(None, ctx)
        assert ctx.aborted[0][0] == grpc.StatusCode.UNAUTHENTICATED


@pytest.mark.asyncio
async def test_health_servicer_check_and_watch_all_dependency_states(monkeypatch):
    servicer = HealthServicer()
    req = health_pb2.HealthCheckRequest(service="")
    ctx = FakeContext()

    class OkSurreal:
        async def execute_query(self, sql):
            return [{"ok": True}]

    class FailSurreal:
        async def execute_query(self, sql):
            raise ConnectionError("surreal down")

    class OkRedis:
        async def ping(self):
            return True

    class FailRedis:
        async def ping(self):
            raise ConnectionError("redis down")

    class QueueStub:
        def __init__(self, client):
            self._client = client

        async def get_client(self):
            return self._client

    monkeypatch.setattr(health_servicer_module, "SurrealDirectClient", OkSurreal)
    monkeypatch.setattr(health_servicer_module, "job_queue", QueueStub(OkRedis()))
    resp_ok = await servicer.Check(req, ctx)
    assert resp_ok.status == health_pb2.HealthCheckResponse.ServingStatus.SERVING

    watch_items = [item async for item in servicer.Watch(req, ctx)]
    assert len(watch_items) == 1
    assert watch_items[0].status == health_pb2.HealthCheckResponse.ServingStatus.SERVING

    monkeypatch.setattr(health_servicer_module, "SurrealDirectClient", FailSurreal)
    resp_no_db = await servicer.Check(req, ctx)
    assert resp_no_db.status == health_pb2.HealthCheckResponse.ServingStatus.NOT_SERVING

    monkeypatch.setattr(health_servicer_module, "SurrealDirectClient", OkSurreal)
    monkeypatch.setattr(health_servicer_module, "job_queue", QueueStub(FailRedis()))
    resp_no_redis = await servicer.Check(req, ctx)
    assert resp_no_redis.status == health_pb2.HealthCheckResponse.ServingStatus.NOT_SERVING


def test_evals_validation_helpers_and_all_metric_branches():
    assert _field({"a": 1}, "a") == 1
    assert _field(SimpleNamespace(a=2), "a") == 2
    assert _mapping({"k": "v"}) == {"k": "v"}
    assert _mapping(FakeModel({"m": 1})) == {"m": 1}
    assert _mapping(SimpleNamespace(model_dump=lambda: ["not-a-dict"])) == {}
    assert _mapping(123) == {}
    assert _missing_reason(None, "x") is None
    assert _missing_reason({"x": "  "}, "x") is None
    assert _missing_reason({"x": "timeout"}, "x") == "timeout"

    valid_evidence = [
        {
            "id": "ev-1",
            "evidence": {
                "source_url": "https://acme.org/eng",
                "title": "Acme Architecture",
                "snippet": "Uses Rust and SurrealDB",
                "confidence": 0.9,
            },
        }
    ]
    valid_company = {
        "claims": [{"text": "Uses Rust", "evidence_ids": ["ev-1"]}],
        "tech_stack": [{"name": "Rust", "evidence_ids": ["ev-1"]}],
    }
    valid_skills = [
        {"name": "Distributed Systems", "slug": "distributed-systems"},
        {"name": "Rust Async", "slug": "rust_async"},
        {"name": "Observability", "slug": "observability"},
    ]
    valid_questions = [
        {"question": "Explain async runtime backpressure?", "skills_tested": ["rust-async"]},
        {"question": "How do you trace distributed requests?", "skills_tested": ["Observability"]},
    ]
    valid_relations = [
        {"source": "rust_async", "target": "distributed-systems", "relation": "prerequisite"},
        {"source": "rust_async", "target": "observability", "relation": "prerequisite"},
        {"source": "observability", "target": "distributed-systems", "relation": "prerequisite"},
        {"source": "distributed-systems", "target": "rust_async", "relation": "complements"},
    ]

    report = validate_run_outputs(
        company=valid_company,
        evidence_artifacts=valid_evidence,
        questions=valid_questions,
        skills=valid_skills,
        relations=valid_relations,
    )
    assert report.passed is True
    assert report.failures == ()
    assert len(report) == 4
    assert isinstance(report[0], EvalMetricResult)
    assert [m.metric_name for m in report] == [
        "citation_provenance",
        "question_quality",
        "skill_reference_integrity",
        "prerequisite_graph_acyclic",
    ]
    report.raise_if_invalid()

    degraded = validate_run_outputs(
        company=None,
        evidence_artifacts=[],
        questions=[],
        skills=[],
        relations=[],
        missing_research={"company": "search blocked"},
        missing_outputs={
            "interview question bank": "llm unavailable",
            "knowledge graph": "llm unavailable",
        },
    )
    assert degraded.passed is True

    unrecorded_missing = validate_run_outputs(
        company=None,
        evidence_artifacts=[],
        questions=[],
        skills=[],
        relations=[],
    )
    assert unrecorded_missing.passed is False
    assert len(unrecorded_missing.failures) == 3
    with pytest.raises(OutputQualityError, match="custom ctx"):
        unrecorded_missing.raise_if_invalid(context="custom ctx")

    empty_dossier = validate_run_outputs(
        company={"claims": [], "tech_stack": []},
        evidence_artifacts=[],
        questions=[{"question": "Q1", "skills_tested": []}],
        skills=[{"name": "Go"}],
        relations=[],
    )
    assert empty_dossier[0].passed is False
    assert empty_dossier[0].score == 0.0
    assert empty_dossier[2].passed is True
    assert empty_dossier[2].score == 1.0

    bad_evidence = [
        {"id": "no-prov", "evidence": None},
        {"id": "missing-fields", "evidence": {"source_url": "", "title": "", "snippet": "", "confidence": 0.5}},
        {"id": "bad-conf", "evidence": {"source_url": "u", "title": "t", "snippet": "s", "confidence": "high"}},
        {"id": "oob-conf", "evidence": {"source_url": "u", "title": "t", "snippet": "s", "confidence": 1.5}},
    ]
    bad_report = validate_run_outputs(
        company={
            "claims": [
                {"text": "no ids", "evidence_ids": []},
                {"text": "bad refs", "evidence_ids": ["", "unknown", "no-prov", "missing-fields"]},
            ],
            "tech_stack": [{"name": "Stack", "evidence_ids": ["bad-conf", "oob-conf"]}],
        },
        evidence_artifacts=bad_evidence,
        questions=[
            {"question": "   ", "skills_tested": [""]},
            {"question": "Duplicate Q", "skills_tested": ["unknown-skill"]},
            {"question": "duplicate   q", "skills_tested": []},
        ],
        skills=[{"name": "Known"}],
        relations=[
            {"source": "a", "target": "b", "relation": "prerequisite"},
            {"source": "b", "target": "c", "relation": "prerequisite"},
            {"source": "c", "target": "b", "relation": "prerequisite"},
        ],
    )
    assert bad_report.passed is False
    assert len(bad_report.failures) == 4
    assert "cycle" in bad_report[3].reason.lower()

    dangling_no_skills = validate_run_outputs(
        company=None,
        evidence_artifacts=[],
        questions=[{"question": "Q1", "skills_tested": ["rust"]}],
        skills=[],
        relations=[],
        missing_research={"company": "skipped"},
    )
    assert dangling_no_skills[2].passed is False


@pytest.mark.asyncio
async def test_main_create_grpc_server_serve_grpc_and_entrypoint(monkeypatch):
    monkeypatch.delenv("INTERNAL_SERVICE_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="fail-closed"):
        main_module.create_grpc_server()

    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "valid-server-token")

    class FakeServer:
        def __init__(self, interceptors=None, options=None):
            self.interceptors = interceptors
            self.options = options
            self.bound = []
            self.started = False
            self.stopped_grace = None
            self.raise_cancel = False

        def add_insecure_port(self, addr):
            self.bound.append(addr)
            return 50099

        async def start(self):
            self.started = True

        async def wait_for_termination(self):
            if self.raise_cancel:
                raise asyncio.CancelledError()

        async def stop(self, grace=None):
            self.stopped_grace = grace

    created_servers = []

    def fake_grpc_server(interceptors=None, options=None):
        srv = FakeServer(interceptors=interceptors, options=options)
        created_servers.append(srv)
        return srv

    registered = []
    monkeypatch.setattr(main_module.grpc.aio, "server", fake_grpc_server)
    monkeypatch.setattr(
        main_module.control_pb2_grpc,
        "add_DataControlServiceServicer_to_server",
        lambda servicer, srv: registered.append(("control", type(servicer).__name__, srv)),
    )
    monkeypatch.setattr(
        main_module.streaming_pb2_grpc,
        "add_WorkflowEventStreamServiceServicer_to_server",
        lambda servicer, srv: registered.append(("streaming", type(servicer).__name__, srv)),
    )
    monkeypatch.setattr(
        main_module.health_pb2_grpc,
        "add_HealthServicer_to_server",
        lambda servicer, srv: registered.append(("health", type(servicer).__name__, srv)),
    )

    server = main_module.create_grpc_server()
    assert server is created_servers[0]
    assert [r[0] for r in registered] == ["control", "streaming", "health"]

    monkeypatch.setenv("INTELLIGENCE_HOST", "127.0.0.1")
    monkeypatch.setenv("INTELLIGENCE_PORT", "50099")
    await main_module.serve_grpc()
    normal_srv = created_servers[-1]
    assert normal_srv.bound == ["127.0.0.1:50099"]
    assert normal_srv.started is True
    assert normal_srv.stopped_grace is None

    def failing_bind_server(interceptors=None, options=None):
        srv = FakeServer(interceptors=interceptors, options=options)
        srv.add_insecure_port = lambda addr: 0
        created_servers.append(srv)
        return srv

    monkeypatch.setattr(main_module.grpc.aio, "server", failing_bind_server)
    with pytest.raises(RuntimeError, match="Failed to bind"):
        await main_module.serve_grpc()
    failed_srv = created_servers[-1]
    assert failed_srv.started is False

    def cancelling_server(interceptors=None, options=None):
        srv = FakeServer(interceptors=interceptors, options=options)
        srv.raise_cancel = True
        created_servers.append(srv)
        return srv

    monkeypatch.setattr(main_module.grpc.aio, "server", cancelling_server)
    await main_module.serve_grpc()
    cancelled_srv = created_servers[-1]
    assert cancelled_srv.stopped_grace == 5.0

    ran_coros = []

    async def fake_serve():
        ran_coros.append("served")

    def fake_asyncio_run(coro):
        coro.close()
        ran_coros.append("ran")

    monkeypatch.setattr(main_module, "serve_grpc", fake_serve)
    monkeypatch.setattr(main_module.asyncio, "run", fake_asyncio_run)
    main_module.main()
    assert ran_coros == ["ran"]


def test_worker_module_and_main_execution(monkeypatch):
    assert worker_module.main is runtime_worker_module.run_worker_cli

    called = []

    async def fake_worker_cli():
        called.append("worker_started")

    monkeypatch.setattr(runtime_worker_module, "run_worker_cli", fake_worker_cli)
    runpy.run_path(worker_module.__file__, run_name="__main__")
    assert called == ["worker_started"]


def test_export_schema_generates_and_writes_to_isolated_root(monkeypatch, tmp_path, capsys):
    schema = export_schema_module.generate_workflows_v1_schema()
    assert schema["title"] == "MensetsuWorkflowsV1Schemas"
    assert "WorkflowRun" in schema["$defs"]
    assert "WorkflowCreatedEvent" in schema["$defs"]

    fake_script = tmp_path / "a" / "b" / "c" / "d" / "export_schema.py"
    fake_script.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(export_schema_module, "__file__", str(fake_script))

    export_schema_module.main()
    out_file = tmp_path / "contracts" / "rest" / "schema" / "workflows.v1.json"
    assert out_file.exists()
    written = json.loads(out_file.read_text(encoding="utf-8"))
    assert written["title"] == "MensetsuWorkflowsV1Schemas"
    assert str(out_file) in capsys.readouterr().out
