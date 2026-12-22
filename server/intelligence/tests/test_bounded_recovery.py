from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from src.agents.recovery import (
    CONTEXT_SCOPE_WARNING_CHARS,
    MAX_BOUND_EVIDENCE_CITATIONS,
    MAX_BOUND_EVIDENCE_IDS,
    MAX_HELPER_EVIDENCE_ITEMS,
    MAX_HELPER_EVIDENCE_SNIPPET_CHARS,
    MAX_HELPER_SUMMARY_CHARS,
    MAX_PARENT_EVIDENCE_ITEMS,
    HelperOutputError,
    agent_has_unrecoverable_side_effects,
    bound_evidence_inputs,
    build_parent_evidence_packet,
    find_conflicting_helper,
    measure_injected_context,
    objectives_overlap,
    validate_helper_result,
)
from src.agents.runtime import AutonomousAgentRuntime
from src.agents.runtime_support import (
    FINALIZE_RESERVED_TOKENS_IN,
    FINALIZE_RESERVED_TOKENS_OUT,
    AdvisorReviewError,
    build_agent_recovery_context,
    current_ledger_var,
    token_budget_exhausted,
)
from src.contracts.v1 import AgentExecution, Artifact, Delegation, EvidenceProvenance


def evidence_artifact(
    artifact_id: str,
    *,
    execution_id: str,
    snippet: str = "Verified implementation detail.",
    created_at: datetime | None = None,
) -> Artifact:
    return Artifact(
        id=artifact_id,
        run_id="run_recovery",
        task_id="task_recovery",
        agent_execution_id=execution_id,
        type="evidence",
        title=f"Source {artifact_id}",
        evidence=EvidenceProvenance(
            source_url=f"https://example.com/{artifact_id}",
            title=f"Source {artifact_id}",
            retrieved_at=created_at or datetime.now(timezone.utc),
            snippet=snippet,
            confidence=0.9,
        ),
        content={"snippet": snippet},
        created_at=created_at or datetime.now(timezone.utc),
    )


def child_execution(*artifact_ids: str, summary: str = "Scoped child findings.") -> AgentExecution:
    return AgentExecution(
        id="exec_child",
        run_id="run_recovery",
        task_id="task_recovery",
        agent_id="systems-deep-dive",
        objective="Inspect one subsystem",
        status="completed",
        public_summary=summary,
        artifact_ids=list(artifact_ids),
    )


def delegation(objective: str, *, status: str = "completed", parent_id: str = "exec_parent") -> Delegation:
    return Delegation(
        id=f"del_{abs(hash(objective)) % 100000}",
        run_id="run_recovery",
        parent_execution_id=parent_id,
        child_execution_id="exec_child",
        parent_agent_id="technical-research",
        child_agent_id="systems-deep-dive",
        delegation_task_id="task_recovery",
        objective=objective,
        reason="Scoped recovery",
        depth=1,
        status=status,
    )


def test_same_helper_unit_overlaps_but_distinct_units_do_not():
    assert objectives_overlap(
        "Deep dive: distributed consensus internals",
        "distributed consensus internals",
    )
    assert not objectives_overlap(
        "Deep dive: networking stack",
        "Deep dive: storage engine",
    )


def test_conflicting_helper_rejects_one_helper_per_unit():
    existing = delegation("Deep dive: distributed consensus internals")
    assert find_conflicting_helper("distributed consensus internals", [existing]) is existing
    assert find_conflicting_helper("Deep dive: storage engine", [existing]) is None


def test_rejected_helper_does_not_reserve_the_unit():
    rejected = delegation("Deep dive: distributed consensus internals", status="rejected")
    assert find_conflicting_helper("distributed consensus internals", [rejected]) is None


def test_unrecoverable_side_effect_policy_blocks_unsafe_helpers():
    assert not agent_has_unrecoverable_side_effects(SimpleNamespace(allowed_tools=["web_search"]))
    assert agent_has_unrecoverable_side_effects(SimpleNamespace(allowed_tools=["send_email"]))
    assert agent_has_unrecoverable_side_effects(
        SimpleNamespace(allowed_tools=[], unrecoverable_side_effects=True)
    )


def test_parent_evidence_packet_is_bounded_to_owned_items():
    artifacts = [
        evidence_artifact(
            f"ev_parent_{index}", execution_id="exec_parent", snippet="x" * 2_000
        )
        for index in range(12)
    ] + [evidence_artifact("ev_other", execution_id="exec_other")]

    packet = build_parent_evidence_packet(artifacts, "exec_parent")

    assert len(packet["evidence"]) == MAX_PARENT_EVIDENCE_ITEMS
    assert packet["evidence_omitted"] == 12 - MAX_PARENT_EVIDENCE_ITEMS
    assert all(item["id"].startswith("ev_parent_") for item in packet["evidence"])
    assert all(
        len(item["snippet"]) <= MAX_HELPER_EVIDENCE_SNIPPET_CHARS
        for item in packet["evidence"]
    )


def test_helper_result_validation_rejects_foreign_evidence():
    child = child_execution("art_child_output")
    artifacts = [
        evidence_artifact("ev_child", execution_id=child.id),
        evidence_artifact("ev_parent", execution_id="exec_parent"),
    ]

    result = validate_helper_result(
        child,
        {"summary": "Child summary", "evidence_ids": ["ev_child"]},
        artifacts,
    )
    assert result.evidence[0]["id"] == "ev_child"
    assert result.as_packet()["evidence"][0]["id"] == "ev_child"

    with pytest.raises(HelperOutputError, match="owned by another execution"):
        validate_helper_result(child, {"evidence_ids": ["ev_parent"]}, artifacts)
    with pytest.raises(HelperOutputError, match="missing evidence"):
        validate_helper_result(child, {"evidence_ids": ["ev_missing"]}, artifacts)


def test_helper_result_packet_bounds_summary_and_evidence():
    child = child_execution(
        *[f"ev_child_{index}" for index in range(10)],
        summary="s" * (MAX_HELPER_SUMMARY_CHARS + 500),
    )
    artifacts = [
        evidence_artifact(f"ev_child_{index}", execution_id=child.id) for index in range(10)
    ]

    result = validate_helper_result(child, {"summary": child.public_summary}, artifacts)

    assert len(result.summary) == MAX_HELPER_SUMMARY_CHARS
    assert len(result.evidence) == MAX_HELPER_EVIDENCE_ITEMS
    assert result.evidence_omitted == 10 - MAX_HELPER_EVIDENCE_ITEMS


def test_helper_result_accepts_completed_helper_without_evidence():
    child = child_execution("art_validation_result")

    result = validate_helper_result(child, {"summary": "Audit complete."}, [])

    assert result.evidence == ()
    assert result.evidence_omitted == 0


def test_helper_result_rejects_incomplete_helper():
    child = child_execution("art_child_output")
    child.status = "failed"

    with pytest.raises(HelperOutputError, match="did not complete"):
        validate_helper_result(child, {"summary": "partial"}, [])


def test_bound_evidence_inputs_caps_retry_payload_without_mutating_caller():
    input_data = {
        "prior_evidence_ids": [f"ev_{index}" for index in range(MAX_BOUND_EVIDENCE_IDS + 5)],
        "evidence_citations": [
            {"id": f"ev_{index}", "snippet": "s" * 900}
            for index in range(MAX_BOUND_EVIDENCE_CITATIONS + 4)
        ],
    }

    bounded = bound_evidence_inputs(input_data)

    assert len(bounded["prior_evidence_ids"]) == MAX_BOUND_EVIDENCE_IDS
    assert bounded["prior_evidence_ids_omitted"] == 5
    assert len(bounded["evidence_citations"]) == MAX_BOUND_EVIDENCE_CITATIONS
    assert bounded["evidence_citations_omitted"] == 4
    assert len(bounded["evidence_citations"][0]["snippet"]) == 400
    assert len(input_data["evidence_citations"]) == MAX_BOUND_EVIDENCE_CITATIONS + 4


def test_context_measurement_prefers_scoped_retrieval_over_longer_timeout():
    small = measure_injected_context("system", "objective", {"job_description": "short"})
    assert not small.exceeds_scope_threshold
    assert small.recommended_action == "none"

    large = measure_injected_context(
        "system", "objective", {"job_description": "x" * CONTEXT_SCOPE_WARNING_CHARS}
    )
    assert large.exceeds_scope_threshold
    assert large.recommended_action == "scoped_retrieval_or_chunking"
    assert large.estimated_prompt_tokens >= CONTEXT_SCOPE_WARNING_CHARS // 4


def test_token_budget_reserves_finalization_headroom():
    budgets = SimpleNamespace(tokens_in=50_000, tokens_out=10_000)

    assert not token_budget_exhausted(
        budgets, SimpleNamespace(tokens_in=0, tokens_out=0)
    )
    assert token_budget_exhausted(
        budgets,
        SimpleNamespace(
            tokens_in=50_000 - FINALIZE_RESERVED_TOKENS_IN,
            tokens_out=FINALIZE_RESERVED_TOKENS_OUT,
        ),
    )
    assert token_budget_exhausted(
        budgets,
        SimpleNamespace(tokens_in=0, tokens_out=10_000 - FINALIZE_RESERVED_TOKENS_OUT),
    )


def test_recovery_context_keeps_one_changed_strategy_and_bounded_diagnostic():
    recovery = build_agent_recovery_context(
        "company-research", RuntimeError("x" * 5_000), attempt=1
    )
    assert recovery.attempt == 1
    assert recovery.alternative_strategy
    assert len(recovery.previous_error) <= 1_200

    with pytest.raises(ValueError):
        build_agent_recovery_context("company-research", RuntimeError("x"), attempt=0)

    blocked = AdvisorReviewError("block", "unsafe_method", "Do not retry.")
    with pytest.raises(AdvisorReviewError):
        build_agent_recovery_context("company-research", blocked, attempt=1)


class DelegationLedgerStub:
    def __init__(self, delegations: list[Delegation]):
        self.delegations = delegations

    async def list_delegations_for_run(self, run_id: str) -> list[Delegation]:
        assert run_id == "run_recovery"
        return self.delegations

    async def list_artifacts_for_run(self, run_id: str) -> list[Artifact]:
        assert run_id == "run_recovery"
        return []


@pytest.mark.asyncio
async def test_delegation_tool_rejects_second_helper_for_the_same_unit():
    parent = AgentExecution(
        id="exec_parent",
        run_id="run_recovery",
        task_id="task_recovery",
        agent_id="technical-research",
        objective="Research the target stack",
    )
    existing = delegation("Deep dive: distributed consensus internals")
    token = current_ledger_var.set(None)
    try:
        runtime = AutonomousAgentRuntime(ledger=DelegationLedgerStub([existing]))
        tools = runtime.create_tools_for_execution(
            execution=parent,
            run_id="run_recovery",
            depth=0,
            ancestors=["technical-research"],
        )
        delegate = next(tool for tool in tools if tool.name == "delegate_task")

        result = await delegate.ainvoke(
            {
                "target_agent_id": "systems-deep-dive",
                "objective": "distributed consensus internals",
                "reason": "Retry the same unit",
            }
        )
    finally:
        current_ledger_var.reset(token)

    assert "single helper" in result
    assert parent.child_execution_ids == []


@pytest.mark.asyncio
async def test_delegation_tool_rejects_target_with_unrecoverable_side_effects(monkeypatch):
    from src.agents.registry import AgentDefinition, registry

    parent = AgentExecution(
        id="exec_parent",
        run_id="run_recovery",
        task_id="task_recovery",
        agent_id="technical-research",
        objective="Research the target stack",
    )
    monkeypatch.setitem(
        registry._agents,
        "unsafe-helper",
        AgentDefinition(
            id="unsafe-helper",
            name="Unsafe helper",
            description="Performs an unrecoverable action.",
            delegation_permissions=[],
            unrecoverable_side_effects=True,
        ),
    )
    monkeypatch.setitem(
        registry._agents,
        "technical-research",
        registry.get("technical-research").model_copy(
            update={"delegation_permissions": ["unsafe-helper"]}
        ),
    )

    token = current_ledger_var.set(None)
    try:
        runtime = AutonomousAgentRuntime(ledger=DelegationLedgerStub([]))
        tools = runtime.create_tools_for_execution(
            execution=parent,
            run_id="run_recovery",
            depth=0,
            ancestors=["technical-research"],
        )
        delegate = next(tool for tool in tools if tool.name == "delegate_task")

        result = await delegate.ainvoke(
            {
                "target_agent_id": "unsafe-helper",
                "objective": "Do something irreversible",
                "reason": "Recovery",
            }
        )
    finally:
        current_ledger_var.reset(token)

    assert "unrecoverable side effects" in result
    assert parent.child_execution_ids == []
