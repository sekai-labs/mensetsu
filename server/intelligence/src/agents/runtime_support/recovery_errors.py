"""LLM configuration scope, retry policy, and execution budget primitives."""
import asyncio
from typing import Any

import openai

from .context_vars import RECOVERY_STRATEGIES, AgentRecoveryContext


def build_agent_recovery_context(
    agent_id: str, previous_error: BaseException | str, attempt: int
) -> AgentRecoveryContext:
    """Build a retry context with a role-appropriate alternative strategy.

    An ``AdvisorReviewError`` carrying a ``revise`` verdict and target stage
    supplies its own strategy; non-actionable advisor errors are re-raised.

    Args:
        agent_id: Agent role being retried, used to pick its strategy.
        previous_error: Failure from the prior attempt.
        attempt: One-based recovery attempt number.

    Returns:
        A recovery context containing the diagnostic and chosen strategy.

    Raises:
        ValueError: If ``attempt`` is less than one.
        AdvisorReviewError: If the advisor error cannot be recovered from.
    """
    if attempt < 1:
        raise ValueError("Recovery attempt must be positive.")
    diagnostic = " ".join(str(previous_error).split())[:1200]
    if isinstance(previous_error, AdvisorReviewError):
        if (
            previous_error.verdict != "revise"
            or previous_error.target_stage is None
            or not previous_error.recovery_strategy
        ):
            raise previous_error
        strategy = previous_error.recovery_strategy
    else:
        strategy = RECOVERY_STRATEGIES.get(
            agent_id,
            "Choose a materially different allowed method or narrower decomposition while preserving "
            "the same objective and structured output contract.",
        )
    return AgentRecoveryContext(
        attempt=attempt,
        previous_error=diagnostic or "The previous execution did not complete.",
        alternative_strategy=strategy,
    )


REFLECTION_STRATEGY = (
    "Final reflection: the normal retries are exhausted. Reason about what is still achievable "
    "inside the same objective and contract using only the tools you were granted. Prefer a "
    "smaller, evidence-backed partial deliverable over another broad attempt. Never invent "
    "sources, never claim access you do not have, and never use or request a tool outside your "
    "granted permissions. If the contract cannot be met, produce the closest valid structure "
    "with explicit unknowns so the run can report a truthful blocked outcome."
)


def build_terminal_reflection_context(
    agent_id: str,
    previous_error: BaseException | str,
    attempt: int,
    definition: Any,
) -> AgentRecoveryContext:
    """Build the last-resort, permission-bounded reflection context for a failed task."""
    if attempt < 1:
        raise ValueError("Reflection attempt must be positive.")
    allowed_tools = tuple(sorted(getattr(definition, "allowed_tools", ()) or ()))
    delegation_permissions = tuple(
        sorted(getattr(definition, "delegation_permissions", ()) or ())
    )
    diagnostic = " ".join(str(previous_error).split())[:1200]
    permission_note = (
        f"Granted tools: {', '.join(allowed_tools) or 'none'}. "
        f"Granted delegation targets: {', '.join(delegation_permissions) or 'none'}. "
        "Only these are allowed; do not attempt to widen scope or bypass a denial."
    )
    role_strategy = RECOVERY_STRATEGIES.get(agent_id)
    alternative_strategy = REFLECTION_STRATEGY
    if role_strategy:
        alternative_strategy = f"{REFLECTION_STRATEGY} Role-specific hint: {role_strategy}"
    return AgentRecoveryContext(
        attempt=attempt,
        previous_error=diagnostic or "The previous execution did not complete.",
        alternative_strategy=alternative_strategy,
        mode="reflection",
        allowed_tools=allowed_tools,
        delegation_permissions=delegation_permissions,
        permission_note=permission_note,
    )


FAILURE_PERMISSION = "permission"
FAILURE_TIMEOUT = "timeout"
FAILURE_PROVIDER = "provider"
FAILURE_INPUT = "invalid_input"
FAILURE_EVIDENCE = "insufficient_evidence"
FAILURE_CONTRACT = "output_contract"
FAILURE_CANCELLED = "cancelled"
FAILURE_UNKNOWN = "unknown"

BLOCKING_FAILURE_CATEGORIES = frozenset(
    {FAILURE_PERMISSION, FAILURE_INPUT, FAILURE_EVIDENCE, FAILURE_CONTRACT}
)

FAILURE_NEEDS = {
    FAILURE_PERMISSION: (
        "A permission or capability outside this task's grant; the runtime denied the "
        "attempted tool or delegation."
    ),
    FAILURE_TIMEOUT: (
        "More time or a faster provider response; this failure was a timeout, not a "
        "permission denial."
    ),
    FAILURE_PROVIDER: (
        "A healthy model/provider response; this failure looks transient or infrastructural."
    ),
    FAILURE_INPUT: "Corrected or more complete input.",
    FAILURE_EVIDENCE: "Stronger evidence coverage for the claims the contract requires.",
    FAILURE_CONTRACT: "A corrected output contract or a revised objective.",
    FAILURE_CANCELLED: "A fresh worker lease and a resumed run.",
    FAILURE_UNKNOWN: "Human review to determine the missing capability or input.",
}

_PERMISSION_MARKERS = (
    "not allowed for agent",
    "delegation rejected",
    "does not have delegation permission",
    "permission denied",
    "not permitted",
    "permission",
)
_CANCELLED_MARKERS = (
    "lease lost",
    "cancelled",
    "canceled",
    "run cancellation",
    "cooperative abort",
)
_TIMEOUT_MARKERS = (
    "timed out",
    "timeout",
    "deadline exceeded",
    "took too long",
    "wall time",
)
_PROVIDER_MARKERS = (
    "rate limit",
    "rate_limit",
    "too many requests",
    "temporarily",
    "unavailable",
    "overloaded",
    "connection",
    "provider",
    "server error",
    "api error",
    "status 500",
    "status 502",
    "status 503",
    "status 504",
    "http 429",
)
_EVIDENCE_MARKERS = (
    "evidence",
    "citation",
    "provenance",
    "fabricat",
    "unsupported claim",
)
_CONTRACT_MARKERS = (
    "contract",
    "schema",
    "validation",
    "under-delivered",
    "incomplete",
    "exactly",
    "required output",
    "structured output",
)
_INPUT_MARKERS = (
    "invalid",
    "must ",
    "cannot run",
    "did not produce",
    "missing required",
    "expected ",
    "not a structured",
)


def _matches(text: str, markers: tuple[str, ...]) -> bool:
    """Return True when any marker substring appears in the text.

    Args:
        text: Already normalized, casefolded failure text.
        markers: Substrings characteristic of one failure category.

    Returns:
        True on the first matching marker.
    """
    return any(marker in text for marker in markers)


def classify_failure(failure: BaseException | str) -> str:
    """Classify a terminal failure so callers do not mislabel transient errors as blocks."""
    if isinstance(failure, (asyncio.TimeoutError, TimeoutError)):
        return FAILURE_TIMEOUT
    if isinstance(failure, PermissionError):
        return FAILURE_PERMISSION
    if isinstance(failure, openai.APITimeoutError):
        return FAILURE_TIMEOUT
    if isinstance(failure, openai.RateLimitError):
        return FAILURE_PROVIDER
    if isinstance(failure, openai.APIConnectionError):
        return FAILURE_PROVIDER
    if isinstance(failure, openai.APIStatusError):
        return FAILURE_PROVIDER

    text = " ".join(str(failure).casefold().split())
    if _matches(text, _PERMISSION_MARKERS):
        return FAILURE_PERMISSION
    if _matches(text, _CANCELLED_MARKERS):
        return FAILURE_CANCELLED
    if _matches(text, _TIMEOUT_MARKERS):
        return FAILURE_TIMEOUT
    if _matches(text, _PROVIDER_MARKERS):
        return FAILURE_PROVIDER
    if _matches(text, _EVIDENCE_MARKERS):
        return FAILURE_EVIDENCE
    if _matches(text, _CONTRACT_MARKERS):
        return FAILURE_CONTRACT
    if isinstance(failure, ValueError):
        return FAILURE_INPUT
    if _matches(text, _INPUT_MARKERS):
        return FAILURE_INPUT
    return FAILURE_UNKNOWN


def failure_category_is_blocking(category: str) -> bool:
    """Return True when the category needs user action rather than a transient retry."""
    return category in BLOCKING_FAILURE_CATEGORIES


def describe_blocked_outcome(
    agent_id: str,
    failure: BaseException | str,
    *,
    attempts: int,
    definition: Any,
    partial_output: Any = None,
    last_strategy: str | None = None,
) -> dict[str, Any]:
    """Structured, user-visible explanation of a terminal failure."""
    category = classify_failure(failure)
    return {
        "agent_id": agent_id,
        "attempts": attempts,
        "reason": " ".join(str(failure).split())[:2000],
        "category": category,
        "allowed_tools": sorted(getattr(definition, "allowed_tools", ()) or ()),
        "delegation_permissions": sorted(
            getattr(definition, "delegation_permissions", ()) or ()
        ),
        "last_strategy": last_strategy,
        "partial_output_available": partial_output is not None,
        "needs": FAILURE_NEEDS[category],
    }


LLM_REQUEST_TIMEOUT_S = 90.0
LLM_RETRY_DELAYS_S = (5.0, 15.0)
LLM_MAX_SERVER_RETRY_AFTER_S = 20.0
LLM_RETRYABLE_STATUS = {408, 409, 425, 429, 524}


class AgentExecutionError(RuntimeError):
    pass

class AdvisorReviewError(AgentExecutionError):
    def __init__(
        self,
        verdict: str,
        issue: str,
        reason: str,
        *,
        target_stage: str | None = None,
        recovery_strategy: str | None = None,
    ):
        """Build a structured advisor review failure.

        Args:
            verdict: Advisor verdict such as ``"revise"`` or ``"reject"``.
            issue: Short issue identifier included in the message.
            reason: Human-readable explanation of the verdict.
            target_stage: Pipeline stage the revision applies to, if any.
            recovery_strategy: Strategy the retry should follow, if supplied.
        """
        super().__init__(f"Advisor {verdict}: {issue}: {reason}")
        self.verdict = verdict
        self.issue = issue
        self.target_stage = target_stage
        self.recovery_strategy = recovery_strategy

def best_matching_excerpt(document: str, snippet: str, width: int = 300) -> str:
    """Find the document window most similar to a rejected snippet.

    Used to show the model a verbatim passage it can copy after a snippet
    mismatch. Windows slide by roughly a third of their width and are scored
    by how many snippet words they contain.

    Args:
        document: Fetched document text.
        snippet: The snippet that failed verbatim matching.
        width: Maximum excerpt length in characters.

    Returns:
        The best-scoring excerpt, or an empty string for an empty document.
    """
    flat_doc = " ".join(document.split())
    if not flat_doc:
        return ""
    words = [w for w in " ".join(snippet.split()).lower().split(" ") if len(w) > 3]
    lowered = flat_doc.lower()
    best_pos, best_hits = 0, -1
    step = max(1, width // 3)
    for start in range(0, max(1, len(flat_doc) - width + 1), step):
        window = lowered[start : start + width]
        hits = sum(1 for w in words if w in window)
        if hits > best_hits:
            best_pos, best_hits = start, hits
    return flat_doc[best_pos : best_pos + width]


