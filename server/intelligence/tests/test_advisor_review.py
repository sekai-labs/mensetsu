import pytest
from pydantic import ValidationError

from src.agents.runtime import AutonomousAgentRuntime
from src.agents.runtime_support import AdvisorReviewError, build_agent_recovery_context
from src.agents.schemas import AdvisorReview
from src.contracts.v1 import AgentExecution, Artifact, WorkflowTask


@pytest.mark.parametrize(
    "verdict",
    [
        {"verdict": "approve", "issue": "none", "reason": "The output meets its contract."},
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "questions",
            "reason": "One required category is missing.",
            "recovery_strategy": "Generate the missing category with the same schema.",
        },
        {"verdict": "block", "issue": "unsafe_method", "reason": "The method is unsafe."},
    ],
)
def test_advisor_verdict_contract_accepts_only_well_formed_decisions(verdict):
    assert AdvisorReview.model_validate(verdict).verdict == verdict["verdict"]


@pytest.mark.parametrize(
    "verdict",
    [
        {"verdict": "approve", "issue": "off_objective", "reason": "Mismatch."},
        {"verdict": "approve", "issue": "none", "target_stage": "research", "reason": "Mismatch."},
        {"verdict": "revise", "issue": "incomplete", "reason": "Missing target and plan."},
        {
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "questions",
            "reason": "Missing plan.",
        },
        {
            "verdict": "block",
            "issue": "unsafe_method",
            "target_stage": "research",
            "reason": "Blocked decisions cannot redirect work.",
        },
        {"verdict": "approve", "issue": "none", "reason": " ", "extra": True},
    ],
)
def test_advisor_verdict_contract_rejects_inconsistent_or_extra_fields(verdict):
    with pytest.raises(ValidationError):
        AdvisorReview.model_validate(verdict)


def test_reviewer_recovery_strategy_is_used_without_changing_role_contract():
    failure = AdvisorReviewError(
        "revise",
        "incomplete",
        "One category is missing.",
        target_stage="questions",
        recovery_strategy="Generate only the missing category.",
    )
    recovery = build_agent_recovery_context("interview-generation", failure, attempt=1)
    assert recovery.alternative_strategy == "Generate only the missing category."
    assert recovery.previous_error == str(failure)


def test_approved_is_the_legacy_artifact_default():
    artifact = Artifact(id="art_old", run_id="run_old", type="finding", title="Old")
    assert artifact.review_status == "approved"

@pytest.mark.asyncio
async def test_completed_individual_advisor_review_is_reused():
    execution_id = "exec_review_cached"
    review = {"verdict": "approve", "issue": "none", "reason": "The output is complete."}
    execution = AgentExecution(
        id=execution_id,
        run_id="run_review_cache",
        task_id="task_review_cache",
        agent_id="advisor",
        objective="Review the candidate output.",
        status="completed",
    )
    artifact = Artifact(
        id="art_review_cache",
        run_id=execution.run_id,
        task_id=execution.task_id,
        agent_execution_id=execution_id,
        type="validation_result",
        title="Workflow Advisor Deliverable",
        content=review,
        review_status="approved",
    )

    class Ledger:
        async def get_agent_execution(self, run_id, requested_execution_id):
            assert (run_id, requested_execution_id) == (execution.run_id, execution_id)
            return execution

        async def list_artifacts_for_run(self, run_id, approved_only=True):
            assert (run_id, approved_only) == (execution.run_id, False)
            return [artifact]

    result_execution, result = await AutonomousAgentRuntime(ledger=Ledger()).execute_agent_loop(
        agent_id="advisor",
        objective=execution.objective,
        task_id=execution.task_id,
        run_id=execution.run_id,
        input_data={},
        execution_id=execution_id,
    )
    assert result_execution is execution
    assert result == review


@pytest.mark.asyncio
async def test_final_advisor_review_replay_uses_revision_identity_and_events():
    import hashlib
    import json
    from types import SimpleNamespace

    run_id = "run_final_replay"
    final_revision = 1
    task_id = f"task_final_review_{run_id[:8]}_r{final_revision}"
    execution_id = (
        "exec_final_review_"
        + hashlib.sha256(f"{run_id}:{final_revision}".encode()).hexdigest()[:16]
    )
    candidate = {"question_count": 100}
    failures = []
    digest = hashlib.sha256(
        json.dumps(
            {"candidate": candidate, "failures": failures},
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()
    verdict = {"verdict": "approve", "issue": "none", "reason": "All outputs pass."}
    artifact = Artifact(
        id="art_final_review_cached",
        run_id=run_id,
        task_id=task_id,
        agent_execution_id=execution_id,
        type="validation_result",
        title="Workflow Advisor Deliverable",
        content=verdict,
        review_status="approved",
    )
    review_task = WorkflowTask(
        id=task_id,
        run_id=run_id,
        task_type="validation",
        name="Review final workflow aggregate",
        assigned_agent="advisor",
        status="running",
        input_data={"review_input_sha256": digest},
    )

    class Ledger:
        events = []

        async def get_workflow_run(self, requested_run_id):
            assert requested_run_id == run_id
            return SimpleNamespace(status="running")

        async def get_task(self, requested_run_id, requested_task_id):
            assert (requested_run_id, requested_task_id) == (run_id, task_id)
            return review_task

        async def save_task(self, task):
            assert task.id == task_id
            review_task.status = task.status

        async def list_artifacts_for_run(self, requested_run_id, approved_only=False):
            assert (requested_run_id, approved_only) == (run_id, False)
            return [artifact]

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)

    ledger = Ledger()
    runtime = AutonomousAgentRuntime(ledger=ledger)
    await runtime.review_final_output(
        run_id=run_id,
        mode="static",
        objective="Prepare for the target role.",
        candidate=candidate,
        deterministic_validation_failures=failures,
        final_revision=final_revision,
    )
    assert review_task.status == "completed"
    assert len(ledger.events) == 1
    assert ledger.events[0]["event_id"] == (
        "evt_" + hashlib.sha256(f"{run_id}:{task_id}:advisor.reviewed".encode()).hexdigest()
    )


@pytest.mark.asyncio
async def test_final_advisor_valid_revise_reserves_revision_and_returns(monkeypatch):
    import hashlib
    from types import SimpleNamespace

    run_id = "run_final_fresh_revise"
    candidate = {"question_count": 10}
    verdict = {
        "verdict": "revise",
        "issue": "incomplete",
        "target_stage": "questions",
        "reason": "A required question category is missing.",
        "recovery_strategy": "Generate the missing category with the same schema.",
    }

    class Ledger:
        def __init__(self):
            self.tasks = {}
            self.events = []
            self.reservations = []

        async def get_workflow_run(self, requested_run_id):
            assert requested_run_id == run_id
            return SimpleNamespace(status="running")

        async def get_task(self, requested_run_id, task_id):
            return self.tasks.get(task_id)

        async def save_task(self, task):
            self.tasks[task.id] = task

        async def list_artifacts_for_run(self, requested_run_id, approved_only=False):
            return []

        async def list_tasks_for_run(self, requested_run_id):
            return [
                SimpleNamespace(
                    id=f"task_qgen_{run_id[:8]}",
                    task_type="generation",
                    name="Generate Question Book & Rubrics",
                ),
                SimpleNamespace(
                    id=f"task_persist_{run_id[:8]}",
                    task_type="persistence",
                    name="Persist Domain Entities to SurrealDB",
                ),
            ]

        async def reserve_final_revision(self, requested_run_id, *, target_stage, task_ids):
            self.reservations.append((requested_run_id, target_stage, list(task_ids)))
            return 2

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)

    async def fake_execute_agent_loop(self, **kwargs):
        return SimpleNamespace(id=kwargs["execution_id"], status="completed"), verdict

    monkeypatch.setattr(
        AutonomousAgentRuntime, "execute_agent_loop", fake_execute_agent_loop
    )
    ledger = Ledger()
    review = await AutonomousAgentRuntime(ledger=ledger).review_final_output(
        run_id=run_id,
        mode="static",
        objective="Prepare for the target role.",
        candidate=candidate,
        deterministic_validation_failures=[],
        final_revision=0,
    )

    assert review.verdict == "revise"
    assert review.target_stage == "questions"
    assert ledger.reservations == [
        (
            run_id,
            "questions",
            [f"task_persist_{run_id[:8]}", f"task_qgen_{run_id[:8]}"],
        )
    ]
    task_id = f"task_final_review_{run_id[:8]}_r0"
    assert ledger.tasks[task_id].status == "completed"
    assert ledger.tasks[task_id].output_data["revision_target"] == "questions"
    assert ledger.tasks[task_id].output_data["revision_plan_revision"] == 2
    assert [event["event_type"] for event in ledger.events] == [
        "advisor.reviewed",
        "advisor.replan_requested",
    ]
    assert ledger.events[0]["event_id"] == (
        "evt_" + hashlib.sha256(f"{run_id}:{task_id}:advisor.reviewed".encode()).hexdigest()
    )


@pytest.mark.asyncio
async def test_final_advisor_revise_replay_resumes_reserved_revision(monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace

    run_id = "run_final_replay_revise"
    task_id = f"task_final_review_{run_id[:8]}_r0"
    execution_id = "exec_final_review_" + hashlib.sha256(
        f"{run_id}:0".encode()
    ).hexdigest()[:16]
    candidate = {"question_count": 10}
    verdict = {
        "verdict": "revise",
        "issue": "incomplete",
        "target_stage": "questions",
        "reason": "A required question category is missing.",
        "recovery_strategy": "Generate the missing category with the same schema.",
    }
    artifact = Artifact(
        id="art_final_replay_revise",
        run_id=run_id,
        task_id=task_id,
        agent_execution_id=execution_id,
        type="validation_result",
        title="Workflow Advisor Deliverable",
        content=verdict,
        review_status="superseded",
    )
    review_task = WorkflowTask(
        id=task_id,
        run_id=run_id,
        task_type="validation",
        name="Review final workflow aggregate",
        assigned_agent="advisor",
        status="completed",
        input_data={
            "review_input_sha256": hashlib.sha256(
                json.dumps(
                    {"candidate": candidate, "failures": []},
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    default=str,
                ).encode("utf-8")
            ).hexdigest()
        },
    )

    class Ledger:
        def __init__(self):
            self.events = []
            self.reservations = []
            self.saved = []

        async def get_workflow_run(self, requested_run_id):
            return SimpleNamespace(status="running", plan_revision=2)

        async def get_task(self, requested_run_id, requested_task_id):
            assert requested_task_id == task_id
            return review_task

        async def save_task(self, task):
            self.saved.append(task)

        async def list_artifacts_for_run(self, requested_run_id, approved_only=False):
            return [artifact]

        async def list_tasks_for_run(self, requested_run_id):
            return [
                SimpleNamespace(
                    id=f"task_qgen_{run_id[:8]}",
                    task_type="generation",
                    name="Generate Question Book & Rubrics",
                ),
            ]

        async def reserve_final_revision(self, requested_run_id, *, target_stage, task_ids):
            self.reservations.append((requested_run_id, target_stage, list(task_ids)))
            return 2

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)

    async def fail_model_call(self, **kwargs):
        raise AssertionError("Replay must not call the advisor model again.")

    monkeypatch.setattr(AutonomousAgentRuntime, "execute_agent_loop", fail_model_call)
    ledger = Ledger()
    review = await AutonomousAgentRuntime(ledger=ledger).review_final_output(
        run_id=run_id,
        mode="static",
        objective="Prepare for the target role.",
        candidate=candidate,
        deterministic_validation_failures=[],
        final_revision=0,
    )

    assert review.verdict == "revise"
    assert ledger.reservations == [
        (run_id, "questions", [f"task_qgen_{run_id[:8]}"])
    ]
    assert ledger.saved[-1].status == "completed"
    assert [event["event_type"] for event in ledger.events] == [
        "advisor.reviewed",
        "advisor.replan_requested",
    ]


@pytest.mark.asyncio
async def test_final_advisor_block_stays_fail_closed_without_reservation(monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace

    run_id = "run_final_block"
    candidate = {"question_count": 10}
    task_id = f"task_final_review_{run_id[:8]}_r0"
    execution_id = "exec_final_review_" + hashlib.sha256(
        f"{run_id}:0".encode()
    ).hexdigest()[:16]
    verdict = {"verdict": "block", "issue": "unsafe_method", "reason": "Unsafe method."}
    artifact = Artifact(
        id="art_final_block",
        run_id=run_id,
        task_id=task_id,
        agent_execution_id=execution_id,
        type="validation_result",
        title="Workflow Advisor Deliverable",
        content=verdict,
        review_status="approved",
    )
    review_task = WorkflowTask(
        id=task_id,
        run_id=run_id,
        task_type="validation",
        name="Review final workflow aggregate",
        assigned_agent="advisor",
        status="running",
        input_data={
            "review_input_sha256": hashlib.sha256(
                json.dumps(
                    {"candidate": candidate, "failures": []},
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    default=str,
                ).encode("utf-8")
            ).hexdigest()
        },
    )

    class Ledger:
        def __init__(self):
            self.events = []

        async def get_workflow_run(self, requested_run_id):
            return SimpleNamespace(status="running", plan_revision=1)

        async def get_task(self, requested_run_id, requested_task_id):
            return review_task

        async def save_task(self, task):
            review_task.status = task.status

        async def list_artifacts_for_run(self, requested_run_id, approved_only=False):
            return [artifact]

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)

        async def reserve_final_revision(self, *args, **kwargs):
            raise AssertionError("A block verdict must not reserve a revision.")

    async def fail_model_call(self, **kwargs):
        raise AssertionError("Replay must not call the advisor model again.")

    monkeypatch.setattr(AutonomousAgentRuntime, "execute_agent_loop", fail_model_call)
    ledger = Ledger()
    with pytest.raises(AdvisorReviewError):
        await AutonomousAgentRuntime(ledger=ledger).review_final_output(
            run_id=run_id,
            mode="static",
            objective="Prepare for the target role.",
            candidate=candidate,
            deterministic_validation_failures=[],
            final_revision=0,
        )

    assert review_task.status == "failed"
    assert [event["event_type"] for event in ledger.events] == ["advisor.reviewed"]
@pytest.mark.asyncio
async def test_final_advisor_second_revise_is_fail_closed_without_reservation(monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace

    run_id = "run_final_second_revision"
    final_revision = 1
    task_id = f"task_final_review_{run_id[:8]}_r{final_revision}"
    execution_id = (
        "exec_final_review_"
        + hashlib.sha256(f"{run_id}:{final_revision}".encode()).hexdigest()[:16]
    )
    candidate = {"question_count": 99}
    failures = []
    digest = hashlib.sha256(
        json.dumps(
            {"candidate": candidate, "failures": failures},
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()
    artifact = Artifact(
        id="art_final_second_revision",
        run_id=run_id,
        task_id=task_id,
        agent_execution_id=execution_id,
        type="validation_result",
        title="Workflow Advisor Deliverable",
        content={
            "verdict": "revise",
            "issue": "incomplete",
            "target_stage": "questions",
            "reason": "A required question category is missing.",
            "recovery_strategy": "Generate the missing category.",
        },
        review_status="approved",
    )
    review_task = WorkflowTask(
        id=task_id,
        run_id=run_id,
        task_type="validation",
        name="Review final workflow aggregate",
        assigned_agent="advisor",
        status="running",
        input_data={"review_input_sha256": digest},
    )

    class Ledger:
        events = []

        async def get_workflow_run(self, requested_run_id):
            assert requested_run_id == run_id
            return SimpleNamespace(status="running")

        async def get_task(self, requested_run_id, requested_task_id):
            assert (requested_run_id, requested_task_id) == (run_id, task_id)
            return review_task

        async def save_task(self, task):
            review_task.status = task.status
            review_task.error = task.error

        async def list_artifacts_for_run(self, requested_run_id, approved_only=False):
            assert (requested_run_id, approved_only) == (run_id, False)
            return [artifact]

        async def append_event_transactional(self, **kwargs):
            self.events.append(kwargs)

    ledger = Ledger()
    with pytest.raises(AdvisorReviewError, match="invalid or unavailable revision target"):
        await AutonomousAgentRuntime(ledger=ledger).review_final_output(
            run_id=run_id,
            mode="static",
            objective="Prepare for the target role.",
            candidate=candidate,
            deterministic_validation_failures=failures,
            final_revision=final_revision,
        )

    assert review_task.status == "failed"
    assert [event["event_type"] for event in ledger.events] == ["advisor.reviewed"]
