"""LLM configuration scope, retry policy, and execution budget primitives."""
import asyncio
import contextlib
import contextvars
import logging
from dataclasses import dataclass
from typing import Any, Callable, Iterator

import openai
from langchain.agents.middleware import wrap_model_call
from langchain_core.language_models.chat_models import BaseChatModel

from src.orchestration import limits as limits_module
from src.orchestration.ledger import SurrealLedgerRepository

current_agent_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "current_agent_id", default=None
)
current_ledger_var: contextvars.ContextVar[SurrealLedgerRepository | None] = contextvars.ContextVar(
    "current_ledger", default=None
)
current_lost_lease_var: contextvars.ContextVar[asyncio.Event | None] = contextvars.ContextVar(
    "current_lost_lease", default=None
)
current_model_factory_var: contextvars.ContextVar[Callable[[], BaseChatModel] | None] = (
    contextvars.ContextVar("current_model_factory", default=None)
)

current_llm_config_var: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "current_llm_config", default=None
)


@contextlib.contextmanager
def llm_config_scope(config: dict[str, Any] | None) -> Iterator[None]:
    """Bind an LLM configuration to the current context for the duration of a block.

    The previous configuration is always restored, including when the block
    raises, so nested scopes remain safe.

    Args:
        config: Provider/routing configuration to expose, or ``None``.
    """
    token = current_llm_config_var.set(config)
    try:
        yield
    finally:
        current_llm_config_var.reset(token)


def has_explicit_llm_config(config: dict[str, Any] | None, role: str) -> bool:
    """Report whether a role or provider has user-supplied model credentials.

    A role counts as explicit when its routing slot (or the raw role name) is
    configured, or when an OpenAI provider entry has an API key or base URL.

    Args:
        config: LLM configuration mapping, possibly empty.
        role: Agent role whose routing slot should be checked.

    Returns:
        True when explicit configuration exists for the role or provider.
    """
    if not config:
        return False

    from src.agents.model_router import ROLE_SLOT_MAP

    routing = config.get("model_routing") or {}
    slot_name = ROLE_SLOT_MAP.get(role, role)
    if routing.get(slot_name) or routing.get(role):
        return True

    provider_key = "openai"
    for source in ("user_providers", "system_providers"):
        provider = (config.get(source) or {}).get(provider_key) or {}
        if provider.get("api_key") or provider.get("base_url"):
            return True
    return False


logger = logging.getLogger("mensetsu.agents.runtime")

MAX_DELEGATION_DEPTH = 1
MAX_DELEGATION_CHILDREN = 2
MAX_CONSECUTIVE_NOT_FOUND = 3

FINALIZE_RESERVED_TOOL_CALLS = 2
FINALIZE_RESERVED_MODEL_CALLS = 3
FINALIZE_RESERVED_TOKENS_IN = 4_000
FINALIZE_RESERVED_TOKENS_OUT = 1_500
FINALIZE_ACTIVE_BUDGET_FRACTION = 0.75
FINALIZE_TIME_RATIO = 1.0 - FINALIZE_ACTIVE_BUDGET_FRACTION
FINALIZE_MIN_WALL_TIME_RESERVE_S = 90.0
FINALIZE_MODEL_CALL_HEADROOM = 4
MAX_MISSING_OUTPUT_TOOL_NUDGES = 3
DELEGATION_PARENT_RESERVE_S = 90.0
SEARCH_QUOTA_BASE = 6
SEARCH_QUOTA_PER_SAVE = 4
SEARCH_QUOTA_MIN_SAVES = 2
EVIDENCE_FLOOR_BY_AGENT = {
    "company-research": 4,
    "technical-research": 4,
    "job-analysis": 1,
    "systems-deep-dive": 2,
}


@dataclass(frozen=True, slots=True)
class AgentRecoveryContext:
    attempt: int
    previous_error: str
    alternative_strategy: str
    mode: str = "recovery"
    allowed_tools: tuple[str, ...] = ()
    delegation_permissions: tuple[str, ...] = ()
    permission_note: str | None = None

    def __post_init__(self) -> None:
        """Validate that ``mode`` is a supported recovery kind.

        Raises:
            ValueError: If ``mode`` is neither ``"recovery"`` nor ``"reflection"``.
        """
        if self.mode not in ("recovery", "reflection"):
            raise ValueError(f"Unsupported recovery mode: {self.mode}")


RECOVERY_STRATEGIES = {
    "company-research": (
        "Change source-finding method: pivot between targeted search and supplied official URLs, "
        "reuse saved evidence, and stop repeating inaccessible sources. Preserve provenance and "
        "state evidence gaps instead of inventing company facts."
    ),
    "technical-research": (
        "Change the research path: narrow the question, pivot source types or search terms, and "
        "reuse saved evidence. Separate sourced facts from clearly labeled inference."
    ),
    "job-analysis": (
        "Re-parse the supplied job description by section and extract only requirements supported "
        "by its text; do not use external assumptions."
    ),
    "planner": (
        "Rebuild the plan with a materially different task decomposition while retaining required "
        "deliverable coverage, allowed agents, and DAG limits."
    ),
    "evidence-evaluator": (
        "Re-evaluate using a claim-to-evidence matrix, omit unsupported claims, and retain the same "
        "match-analysis sections."
    ),
    "curriculum": (
        "Rebuild the graph or lesson in smaller steps, preserve canonical skill names and evidence "
        "links, and keep the same structured curriculum contract."
    ),
    "interview-generation": (
        "Use a different question angle, select skills only from the supplied canonical list, and "
        "preserve the requested category, count, and structured rubric."
    ),
}


def token_budget_exhausted(budgets: Any, used: Any) -> bool:
    """Return True when only the finalization token reserve remains."""
    return (
        budgets.tokens_in - used.tokens_in <= FINALIZE_RESERVED_TOKENS_IN
        or budgets.tokens_out - used.tokens_out <= FINALIZE_RESERVED_TOKENS_OUT
    )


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


def is_retryable_llm_error(err: BaseException) -> bool:
    """Decide whether an LLM call failure is worth retrying.

    Timeouts, connection failures and rate limits are retryable; status errors
    are retryable only for known transient codes or server-side 5xx responses.

    Args:
        err: Exception raised by the model call.

    Returns:
        True when the same request has a reasonable chance of succeeding.
    """
    if isinstance(err, (asyncio.TimeoutError, TimeoutError, openai.APITimeoutError, openai.APIConnectionError)):
        return True
    if isinstance(err, openai.RateLimitError):
        return True
    if isinstance(err, openai.APIStatusError):
        return err.status_code in LLM_RETRYABLE_STATUS or err.status_code >= 500
    return False


def llm_retry_delay(err: BaseException, default_delay: float) -> float:
    """Choose the backoff delay, honoring a bounded server Retry-After header.

    The server value only wins when it is positive and within
    ``LLM_MAX_SERVER_RETRY_AFTER_S``; otherwise the configured default is used.

    Args:
        err: Exception raised by the model call.
        default_delay: Fallback delay in seconds.

    Returns:
        Seconds to wait before retrying.
    """
    response = getattr(err, "response", None)
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("retry-after") if hasattr(headers, "get") else None
    try:
        server_delay = float(raw) if raw is not None else None
    except ValueError:
        server_delay = None
    if server_delay is not None and 0 < server_delay <= LLM_MAX_SERVER_RETRY_AFTER_S:
        return max(server_delay, default_delay)
    return default_delay


def build_llm_retry_middleware(label: str):
    """Create a model-call middleware that retries transient LLM failures.

    Retries follow ``LLM_RETRY_DELAYS_S`` and pause the execution budget clock
    while backing off so retries do not consume the agent's active time.

    Args:
        label: Agent/execution label used in warning logs.

    Returns:
        A ``wrap_model_call`` middleware callable.
    """
    @wrap_model_call
    async def llm_retry_middleware(request, handler):
        """Retry the wrapped model call until success or a non-retryable error.

        Args:
            request: Model call request passed through to ``handler``.
            handler: Next middleware/handler in the chain.

        Returns:
            The model response from the first successful attempt.

        Raises:
            Exception: The original error when it is non-retryable or retries
                are exhausted.
        """
        for attempt, delay in enumerate((*LLM_RETRY_DELAYS_S, None), start=1):
            try:
                return await handler(request)
            except Exception as llm_err:
                if delay is None or not is_retryable_llm_error(llm_err):
                    raise
                wait_s = llm_retry_delay(llm_err, delay)
                logger.warning(
                    f"{label}: model call attempt {attempt} failed "
                    f"({llm_err.__class__.__name__}: {str(llm_err)[:200]}); retrying in {wait_s:.0f}s"
                )
                with budget_pause("llm retry backoff"):
                    await asyncio.sleep(wait_s)
        raise RuntimeError("Unreachable model retry loop")

    return llm_retry_middleware


class ExecutionBudgetClock:
    def __init__(self, label: str, budget_s: float):
        """Initialize an unstarted active-time budget clock.

        The clock tracks elapsed wall time minus explicitly paused intervals so
        waits for provider slots and retry backoff do not consume the budget.

        Args:
            label: Execution label used in log messages.
            budget_s: Allowed active seconds before the deadline expires.
        """
        self.label = label
        self.budget_s = budget_s
        self.timeout_cm: asyncio.Timeout | None = None
        self.started: float | None = None
        self.excluded_by_reason: dict[str, float] = {}
        self._pause_depth = 0
        self._pause_started: float | None = None
        self._pause_reason = ""

    def start(self, timeout_cm: asyncio.Timeout) -> None:
        """Attach the deadline context and record the start time.

        Args:
            timeout_cm: Living ``asyncio.Timeout`` whose deadline is rescheduled
                while the clock is paused.
        """
        self.timeout_cm = timeout_cm
        self.started = asyncio.get_running_loop().time()

    @property
    def excluded_s(self) -> float:
        """Total paused seconds accumulated across all pause reasons.

        Returns:
            Sum of the per-reason excluded durations.
        """
        return sum(self.excluded_by_reason.values())

    def active_elapsed_s(self) -> float:
        """Return non-paused elapsed time since the clock started.

        Includes any currently open pause interval, which is subtracted but not
        yet recorded in ``excluded_by_reason``.

        Returns:
            Active seconds, never negative; zero before ``start`` is called.
        """
        if self.started is None:
            return 0.0
        now = asyncio.get_running_loop().time()
        paused_now = now - self._pause_started if self._pause_started is not None else 0.0
        return max(0.0, now - self.started - self.excluded_s - paused_now)

    def remaining_s(self) -> float:
        """Return the active-time budget left, possibly negative.

        Returns:
            ``budget_s`` minus the active elapsed seconds.
        """
        return self.budget_s - self.active_elapsed_s()

    @contextlib.contextmanager
    def paused(self, reason: str):
        """Suspend the deadline while the caller performs excluded work.

        Pauses nest: only the outermost entry reschedules the timeout, and the
        resumed deadline is pushed out by the total paused duration.

        Args:
            reason: Pause category recorded in ``excluded_by_reason``.

        Yields:
            Control back to the caller while the clock is paused.
        """
        loop = asyncio.get_running_loop()
        cm = self.timeout_cm
        if self._pause_depth == 0:
            self._pause_started = loop.time()
            self._pause_reason = reason
            if cm is not None and cm.when() is not None and not cm.expired():
                cm.reschedule(None)
        self._pause_depth += 1
        try:
            yield
        finally:
            self._pause_depth -= 1
            if self._pause_depth == 0 and self._pause_started is not None:
                waited = loop.time() - self._pause_started
                outer_reason = self._pause_reason
                self._pause_started = None
                self.excluded_by_reason[outer_reason] = self.excluded_by_reason.get(outer_reason, 0.0) + waited
                if cm is not None and not cm.expired():
                    cm.reschedule(loop.time() + max(0.0, self.remaining_s()))
                if waited >= 1.0:
                    logger.info(f"{self.label}: {outer_reason} took {waited:.1f}s; deadline paused for it")


current_budget_clock_var: contextvars.ContextVar[ExecutionBudgetClock | None] = contextvars.ContextVar(
    "current_budget_clock", default=None
)


def budget_pause(reason: str):
    """Pause the ambient execution budget clock, if one is bound.

    Args:
        reason: Pause category passed to the clock.

    Returns:
        The clock's pause context manager, or a no-op context when no clock is
        active in this context.
    """
    clock = current_budget_clock_var.get()
    return clock.paused(reason) if clock is not None else contextlib.nullcontext()


def build_provider_slot_middleware(provider: str):
    """Create middleware that serializes calls through a provider slot limiter.

    Waiting for a slot is wrapped in a budget pause, so concurrency throttling
    does not count against the agent's active time.

    Args:
        provider: Provider key used to select the slot limiter.

    Returns:
        A ``wrap_model_call`` middleware callable.
    """
    @wrap_model_call
    async def provider_slot_middleware(request, handler):
        """Acquire a provider slot and forward the model call.

        Args:
            request: Model call request passed through to ``handler``.
            handler: Next middleware/handler in the chain.

        Returns:
            The wrapped model response.
        """
        async with limits_module.agent_limits.provider_slot(provider, wait_scope=lambda: budget_pause("provider slot wait")):
            return await handler(request)

    return provider_slot_middleware
