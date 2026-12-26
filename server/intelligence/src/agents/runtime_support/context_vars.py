"""LLM configuration scope, retry policy, and execution budget primitives."""
import asyncio
import contextlib
import contextvars
import logging
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from langchain_core.language_models.chat_models import BaseChatModel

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

    from src.agents.model_router import resolve_slot_config

    routing = config.get("model_routing") or {}
    if resolve_slot_config(routing, role):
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
    "lesson-writer": (
        "Rewrite the single lesson module with concrete internals, Lesson Notes, and 3-4 session "
        "outlines preserving the exact target skill name and evidence links."
    ),
    "session-writer": (
        "Write one concise Guided Session with concrete CLI/code trace and failure modes matching "
        "the assigned session_id and title."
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


