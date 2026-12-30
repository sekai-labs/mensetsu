"""Prompt assembly and cache-telemetry helpers for prompt cache hit optimization."""

from __future__ import annotations

import json
from typing import Any

from .agent_tools import contain_untrusted_text
from .recovery import bound_evidence_inputs
from .runtime_support import AgentRecoveryContext

UNTRUSTED_INPUT_KEY_LABELS: dict[str, str] = {
    "job_description": "UNTRUSTED_JOB_DESCRIPTION",
    "resume": "UNTRUSTED_RESUME",
    "cv": "UNTRUSTED_RESUME",
    "candidate_cv": "UNTRUSTED_RESUME",
    "resume_text": "UNTRUSTED_RESUME",
    "user_prompt": "UNTRUSTED_USER_INPUT",
    "user_input": "UNTRUSTED_USER_INPUT",
    "untrusted_content": "EXTERNAL_UNTRUSTED_CONTENT",
    "candidate": "UNTRUSTED_CANDIDATE",
}

# Container fields whose nested string values originate from scraped or
# model-derived external content and must be fenced before reaching a prompt.
NESTED_UNTRUSTED_KEYS: frozenset[str] = frozenset(
    {
        "evidence_citations",
        "source_metadata",
        "job_requirements",
        "company_intelligence",
        "technical_stack",
        "job_analysis",
        "company_research",
        "technical_research",
        "research_results",
    }
)

DYNAMIC_INPUT_KEYS: frozenset[str] = frozenset(
    {
        "target_category",
        "count",
        "batches_per_category",
        "batch_part",
        "curriculum_stage",
        "target_skills",
        "candidate_status",
        "depth_tier",
        "existing_titles",
        "existing_question_titles",
        "existing_units",
        "review_recovery_strategy",
    }
)


# Identifier/locator fields are consumed verbatim by downstream lookups and
# must stay byte-identical instead of being wrapped as untrusted prose.
STRUCTURAL_KEYS: frozenset[str] = frozenset(
    {"id", "type", "category", "provider", "domain", "created_at", "updated_at", "retrieved_at"}
)


def _is_structural_key(key: str) -> bool:
    """Return whether a nested key carries an identifier or timestamp."""
    return key in STRUCTURAL_KEYS or key.endswith(("_id", "_ids", "_url", "_at"))


def _contain_untrusted_nested(value: Any) -> Any:
    """Fence nested free text inside an untrusted container field."""
    if isinstance(value, dict):
        return {
            key: child if _is_structural_key(key) else _contain_untrusted_nested(child)
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [_contain_untrusted_nested(item) for item in value]
    if isinstance(value, str):
        return contain_untrusted_text(value, label="EXTERNAL_UNTRUSTED_CONTENT")
    return value


def contain_untrusted_model_inputs(value: Any) -> Any:
    """Wrap untrusted model inputs before they enter model context."""
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if key in UNTRUSTED_INPUT_KEY_LABELS and isinstance(child, str):
                label = UNTRUSTED_INPUT_KEY_LABELS[key]
                result[key] = contain_untrusted_text(child, label=label)
            elif key in NESTED_UNTRUSTED_KEYS and isinstance(child, (dict, list)):
                result[key] = _contain_untrusted_nested(child)
            else:
                result[key] = contain_untrusted_model_inputs(child)
        return result
    if isinstance(value, list):
        return [contain_untrusted_model_inputs(item) for item in value]
    return value


def split_static_dynamic_inputs(
    input_data: dict[str, Any] | None,
    *,
    static_input: dict[str, Any] | None = None,
    dynamic_input: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split input payload into deterministic static and per-batch dynamic dicts."""
    static_part: dict[str, Any] = dict(static_input or {})
    dynamic_part: dict[str, Any] = dict(dynamic_input or {})

    for key, value in (input_data or {}).items():
        if key in DYNAMIC_INPUT_KEYS:
            dynamic_part.setdefault(key, value)
        else:
            static_part.setdefault(key, value)

    return static_part, dynamic_part


def build_cache_friendly_user_message(
    objective: str,
    *,
    input_data: dict[str, Any] | None = None,
    static_input: dict[str, Any] | None = None,
    dynamic_input: dict[str, Any] | None = None,
    recovery_context: AgentRecoveryContext | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build a HumanMessage string placing sorted Shared Context before Task/Batch Context.

    Bounding is applied strictly to ``static_part`` before serialization so variable-size
    dynamic fields cannot alter the Shared Context byte prefix across batches.
    """
    raw_static, raw_dynamic = split_static_dynamic_inputs(
        input_data, static_input=static_input, dynamic_input=dynamic_input
    )
    bounded_static = bound_evidence_inputs(raw_static)
    safe_static = contain_untrusted_model_inputs(bounded_static)
    safe_dynamic = contain_untrusted_model_inputs(raw_dynamic)

    static_json = json.dumps(safe_static, sort_keys=True, ensure_ascii=False, default=str)
    dynamic_json = json.dumps(safe_dynamic, sort_keys=True, ensure_ascii=False, default=str)
    safe_objective = contain_untrusted_text(objective, label="UNTRUSTED_USER_INPUT")

    user_msg = (
        f"Shared Context:\n{static_json}\n\n"
        f"Batch / Task Context:\n{dynamic_json}\n"
        f"Task: {safe_objective}"
    )

    if recovery_context is not None:
        prior_error = contain_untrusted_text(
            recovery_context.previous_error,
            label="EXTERNAL_UNTRUSTED_CONTENT",
        )
        user_msg += (
            f"\n\nRecovery attempt {recovery_context.attempt}; previous failure "
            f"(diagnostic only): {prior_error}"
        )

    combined_safe = {**safe_static, **safe_dynamic}
    return user_msg, combined_safe


def build_cache_friendly_revision_message(
    objective: str,
    input_data: dict[str, Any] | None,
    saved_list: str,
    compact_candidate: str,
    feedback: str,
    strategy_note: str,
) -> str:
    """Build a cache-friendly advisor revision message with Shared Context first."""
    base_msg, _ = build_cache_friendly_user_message(objective, input_data=input_data)
    return (
        f"{base_msg}\n"
        f"Already-saved evidence IDs (cite only valid IDs): {saved_list}\n\n"
        f"Your previous deliverable (fix only the flagged issues):\n{compact_candidate}\n\n"
        f"Advisor review feedback (continue from your saved evidence; do not start over):\n"
        f"{feedback}{strategy_note}"
    )


def extract_cached_tokens(msg: Any) -> int:
    """Extract cached input token count from LangChain usage_metadata or response_metadata."""
    usage = getattr(msg, "usage_metadata", None)
    if isinstance(usage, dict):
        details = usage.get("input_token_details")
        if isinstance(details, dict):
            cache_read = details.get("cache_read")
            if isinstance(cache_read, int) and not isinstance(cache_read, bool) and cache_read >= 0:
                return cache_read

    resp_meta = getattr(msg, "response_metadata", None)
    if isinstance(resp_meta, dict):
        token_usage = resp_meta.get("token_usage")
        if isinstance(token_usage, dict):
            direct_hit = token_usage.get("prompt_cache_hit_tokens")
            if isinstance(direct_hit, int) and not isinstance(direct_hit, bool) and direct_hit >= 0:
                return direct_hit
            prompt_details = token_usage.get("prompt_tokens_details")
            if isinstance(prompt_details, dict):
                cached = prompt_details.get("cached_tokens")
                if isinstance(cached, int) and not isinstance(cached, bool) and cached >= 0:
                    return cached

    return 0
