"""Bounded agent-call retries that rebuild recovery context from the prior failure."""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from src.agents.registry import AgentDefinition
from src.agents.runtime_support import (
    AgentRecoveryContext,
    build_agent_recovery_context,
    build_terminal_reflection_context,
)

T = TypeVar("T")

Operation = Callable[[int, "AgentRecoveryContext | None"], Awaitable[T]]
RetryHook = Callable[[int, BaseException, AgentRecoveryContext], Awaitable[None]]


@dataclass(slots=True)
class AttemptOutcome(Generic[T]):
    """Result of a bounded retry loop; ``value`` is set only on success."""

    succeeded: bool
    value: T | None
    error: BaseException | None
    attempts: int
    last_strategy: str | None = None


async def run_with_recovery(
    agent_id: str,
    operation: Operation[T],
    *,
    max_attempts: int = 2,
    definition: AgentDefinition | None = None,
    reflection_on_final: bool = True,
    on_retry: RetryHook | None = None,
) -> AttemptOutcome[T]:
    """Run ``operation`` up to ``max_attempts`` times.

    The first attempt receives no recovery context. Each later attempt receives a
    recovery context built from the previous failure; when ``reflection_on_final``
    is set, the last permitted attempt receives the permission-bounded reflection
    context instead of another recovery hint. That keeps exactly one final
    reflection attempt and never adds attempts beyond ``max_attempts``.

    Args:
        agent_id: Agent whose recovery/reflection guidance is built.
        operation: Async callable receiving the zero-based attempt index and
            the recovery context (``None`` on the first attempt).
        max_attempts: Total attempts allowed, including the first (>= 1).
        definition: Agent definition constraining reflection permissions.
        reflection_on_final: Whether the last attempt is a terminal
            reflection attempt instead of an ordinary recovery hint.
        on_retry: Optional async hook invoked before each retry with the
            failed attempt index, the error, and the next context.

    Returns:
        An :class:`AttemptOutcome` describing success/failure, the value or
        last error, attempts consumed, and the last recovery strategy.

    Raises:
        ValueError: If ``max_attempts`` is less than one.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1.")

    last_error: BaseException | None = None
    last_strategy: str | None = None
    for offset in range(max_attempts):
        recovery_context: AgentRecoveryContext | None = None
        if last_error is not None:
            recovery_attempt = offset
            if reflection_on_final and offset == max_attempts - 1:
                recovery_context = build_terminal_reflection_context(
                    agent_id, last_error, recovery_attempt, definition
                )
            else:
                recovery_context = build_agent_recovery_context(
                    agent_id, last_error, recovery_attempt
                )
            last_strategy = recovery_context.alternative_strategy
        try:
            value = await operation(offset, recovery_context)
            return AttemptOutcome(
                succeeded=True,
                value=value,
                error=None,
                attempts=offset + 1,
                last_strategy=last_strategy,
            )
        except Exception as error:  # noqa: BLE001 - the retry loop owns terminal handling
            last_error = error
            is_timeout = isinstance(error, (asyncio.TimeoutError, TimeoutError)) or (
                "wall-time budget exceeded" in str(error).lower()
            )
            if is_timeout or offset == max_attempts - 1:
                return AttemptOutcome(
                    succeeded=False,
                    value=None,
                    error=last_error,
                    attempts=offset + 1,
                    last_strategy=last_strategy,
                )
            if on_retry is not None:
                next_context: AgentRecoveryContext
                if reflection_on_final and offset + 1 == max_attempts - 1:
                    next_context = build_terminal_reflection_context(
                        agent_id, error, offset + 1, definition
                    )
                else:
                    next_context = build_agent_recovery_context(
                        agent_id, error, offset + 1
                    )
                await on_retry(offset, error, next_context)

    assert last_error is not None
    return AttemptOutcome(
        succeeded=False,
        value=None,
        error=last_error,
        attempts=max_attempts,
        last_strategy=last_strategy,
    )
