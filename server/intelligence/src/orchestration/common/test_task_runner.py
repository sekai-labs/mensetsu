"""Isolated contract tests for the bounded task attempt runner.

These live outside ``tests/`` on purpose: the repository's ``tests/conftest.py``
provisions SurrealDB and Redis for the integration suite, while the task runner
only needs a fake ledger.
"""
from typing import Any

import pytest

from src.agents.registry import AgentDefinition
from src.agents.runtime_support import AgentRecoveryContext
from src.contracts.v1 import WorkflowTask
from src.orchestration.common import task_runner
from src.orchestration.common.task_runner import run_task_attempts


class FakeLedger:
    def __init__(self) -> None:
        """Initialize in-memory task and event recording state."""
        self.events: list[dict[str, Any]] = []
        self.saved_tasks: list[WorkflowTask] = []
        self.first_attempt = 1

    async def next_task_attempt(self, run_id: str, task_id: str) -> int:
        """Return the configured first attempt number.

        Args:
            run_id: Ignored run identifier.
            task_id: Ignored task identifier.

        Returns:
            The ``first_attempt`` value configured on the fake.
        """
        return self.first_attempt

    async def save_task(self, task: WorkflowTask) -> None:
        """Record a saved task for later assertions.

        Args:
            task: Task instance to append to ``saved_tasks``.
        """
        self.saved_tasks.append(task)

    async def append_event_transactional(self, **kwargs: Any) -> None:
        """Record an emitted lifecycle event.

        Args:
            **kwargs: Event fields captured verbatim for assertions.
        """
        self.events.append(kwargs)


def _task() -> WorkflowTask:
    """Build the running research task used across contract tests.

    Returns:
        A fresh ``WorkflowTask`` assigned to ``research-agent``.
    """
    return WorkflowTask(
        id="task_company_run_test",
        run_id="run_test",
        task_type="research",
        name="Company research",
        assigned_agent="research-agent",
        status="running",
    )


def _definition() -> AgentDefinition:
    """Build the agent definition governing permission checks in tests.

    Returns:
        An ``AgentDefinition`` granting one tool and one delegation.
    """
    return AgentDefinition(
        id="research-agent",
        name="Research Agent",
        description="Test double for task runner contracts.",
        allowed_tools=["read_source"],
        delegation_permissions=["research-child"],
    )


def _event_types(ledger: FakeLedger) -> list[str]:
    """Extract recorded event types in emission order.

    Args:
        ledger: Fake ledger containing captured events.

    Returns:
        Event type strings.
    """
    return [event["event_type"] for event in ledger.events]


async def _noop_sleep(_delay: float) -> None:
    """Replace asyncio sleep in tests to avoid real retry delays.

    Args:
        _delay: Ignored delay in seconds.
    """
    return None


@pytest.mark.asyncio
async def test_success_after_failure_uses_final_reflection_attempt(monkeypatch):
    """Verify a retried task receives reflection context and then succeeds."""
    monkeypatch.setattr(task_runner.asyncio, "sleep", _noop_sleep)
    ledger = FakeLedger()
    calls: list[tuple[int, AgentRecoveryContext | None]] = []

    async def execute(
        attempt: int, recovery_context: AgentRecoveryContext | None
    ) -> tuple[str, dict[str, str]]:
        """Fail on the first call and succeed with a summary on the second.

        Args:
            attempt: One-based attempt number passed by the runner.
            recovery_context: Reflection context; ``None`` on the first call.

        Returns:
            A fake execution record and result mapping on success.

        Raises:
            RuntimeError: On the first call to exercise retry behavior.
        """
        calls.append((attempt, recovery_context))
        if len(calls) == 1:
            raise RuntimeError("first attempt exhausted its tool budget")
        return "execution-record", {"summary": "recovered"}

    task = _task()
    outcome = await run_task_attempts(
        ledger=ledger,
        run_id=task.run_id,
        task=task,
        agent_id="research-agent",
        execute=execute,
        max_attempts=2,
        definition=_definition(),
        emit_retry_mode=True,
    )

    assert outcome.succeeded is True
    assert outcome.execution == "execution-record"
    assert outcome.output == {"summary": "recovered"}
    assert len(calls) == 2
    assert calls[0][1] is None
    assert calls[1][1] is not None
    assert calls[1][1].mode == "reflection"
    assert calls[1][1].attempt == 1
    assert _event_types(ledger) == ["task.started", "task.retrying"]
    assert ledger.events[1]["payload"]["mode"] == "reflection"
    assert task.status == "running"
    assert task.attempt == 2


@pytest.mark.asyncio
async def test_permission_failure_after_reflection_is_blocked(monkeypatch):
    """Verify a permission failure after reflection blocks rather than fails."""
    monkeypatch.setattr(task_runner.asyncio, "sleep", _noop_sleep)
    ledger = FakeLedger()
    calls: list[int] = []

    async def execute(
        attempt: int, recovery_context: AgentRecoveryContext | None
    ) -> tuple[str, dict[str, str]]:
        """Always raise a permission error to drive the blocked path.

        Args:
            attempt: One-based attempt number appended to ``calls``.
            recovery_context: Reflection context, unused.

        Raises:
            PermissionError: Always, to exercise blocking classification.
        """
        calls.append(attempt)
        raise PermissionError("permission denied: write_source is not granted")

    task = _task()
    outcome = await run_task_attempts(
        ledger=ledger,
        run_id=task.run_id,
        task=task,
        agent_id="research-agent",
        execute=execute,
        max_attempts=2,
        definition=_definition(),
        emit_retry_mode=True,
    )

    assert outcome.succeeded is False
    assert outcome.failure is not None
    assert outcome.failure["category"] == "permission"
    assert len(calls) == 2
    assert task.status == "blocked"
    blocked = task.output_data["blocked"]
    assert blocked["category"] == "permission"
    assert blocked["attempts"] == 2
    assert "permission denied" in blocked["reason"]
    assert blocked["allowed_tools"] == ["read_source"]
    assert blocked["delegation_permissions"] == ["research-child"]
    assert task.error == f"blocked: {blocked['reason']}"
    assert _event_types(ledger) == ["task.started", "task.retrying", "task.blocked"]
    assert ledger.events[1]["payload"]["mode"] == "reflection"
    assert "task.failed" not in _event_types(ledger)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "category"),
    [
        (TimeoutError("provider request timed out"), "timeout"),
        (RuntimeError("provider temporarily unavailable"), "provider"),
    ],
    ids=["timeout", "provider"],
)
async def test_transient_failure_is_failed_not_blocked(monkeypatch, failure, category):
    """Verify transient failures end as failed and are not retryable by callers."""
    monkeypatch.setattr(task_runner.asyncio, "sleep", _noop_sleep)
    ledger = FakeLedger()
    calls: list[int] = []

    async def execute(
        attempt: int, recovery_context: AgentRecoveryContext | None
    ) -> tuple[str, dict[str, str]]:
        """Raise the parametrized transient failure on every attempt.

        Args:
            attempt: One-based attempt number appended to ``calls``.
            recovery_context: Reflection context, unused.

        Raises:
            BaseException: The parametrized ``failure`` instance.
        """
        calls.append(attempt)
        raise failure

    task = _task()
    outcome = await run_task_attempts(
        ledger=ledger,
        run_id=task.run_id,
        task=task,
        agent_id="research-agent",
        execute=execute,
        max_attempts=2,
        definition=_definition(),
        emit_retry_mode=True,
    )

    assert outcome.succeeded is False
    assert outcome.failure is not None
    assert outcome.failure["category"] == category
    assert len(calls) == 2
    assert task.status == "failed"
    assert task.output_data["failure"] == outcome.failure
    assert task.error == str(failure)
    assert _event_types(ledger) == ["task.started", "task.retrying", "task.failed"]
    assert ledger.events[-1]["payload"]["can_retry"] is False
    assert "task.blocked" not in _event_types(ledger)
