"""Autonomous agent runtime package with backward-compatible re-exports."""
import logging

from src.agents.prompt_builder import (
    UNTRUSTED_INPUT_KEY_LABELS,
    contain_untrusted_model_inputs,
)
from src.agents.runtime_support import (
    FINALIZE_MODEL_CALL_HEADROOM,
    FINALIZE_RESERVED_MODEL_CALLS,
    FINALIZE_RESERVED_TOOL_CALLS,
    LLM_REQUEST_TIMEOUT_S,
    MAX_MISSING_OUTPUT_TOOL_NUDGES,
    AgentExecutionError,
    ExecutionBudgetClock,
    build_llm_retry_middleware,
    build_provider_slot_middleware,
    build_tool_choice_fallback_middleware,
    current_agent_id_var,
    current_budget_clock_var,
    current_ledger_var,
    current_llm_config_var,
    current_lost_lease_var,
    current_model_factory_var,
    has_explicit_llm_config,
    llm_config_scope,
    token_budget_exhausted,
)
from src.fetcher.search_engine import AgentSearchEngine

from .core import AutonomousAgentRuntime, agent_runtime
from .helpers import (
    _mask_and_compact_messages,
    _resolve_output_schema,
    _sanitize_continuation_messages,
)

logger = logging.getLogger("mensetsu.agents.runtime")

__all__ = [
    "AgentExecutionError",
    "AgentSearchEngine",
    "AutonomousAgentRuntime",
    "ExecutionBudgetClock",
    "FINALIZE_MODEL_CALL_HEADROOM",
    "FINALIZE_RESERVED_MODEL_CALLS",
    "FINALIZE_RESERVED_TOOL_CALLS",
    "LLM_REQUEST_TIMEOUT_S",
    "MAX_MISSING_OUTPUT_TOOL_NUDGES",
    "UNTRUSTED_INPUT_KEY_LABELS",
    "_mask_and_compact_messages",
    "_resolve_output_schema",
    "_sanitize_continuation_messages",
    "agent_runtime",
    "build_llm_retry_middleware",
    "build_provider_slot_middleware",
    "build_tool_choice_fallback_middleware",
    "contain_untrusted_model_inputs",
    "current_agent_id_var",
    "current_budget_clock_var",
    "current_ledger_var",
    "current_llm_config_var",
    "current_lost_lease_var",
    "current_model_factory_var",
    "has_explicit_llm_config",
    "llm_config_scope",
    "logger",
    "token_budget_exhausted",
]
