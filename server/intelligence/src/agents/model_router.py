import logging
import os
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

logger = logging.getLogger("mensetsu.model_router")

ROLE_SLOT_MAP = {
    "router": "reasoning",
    "workflow-router": "reasoning",
    "planner": "reasoning",
    "advisor": "reasoning",
    "job-analysis": "extraction",
    "company-research": "research",
    "technical-research": "research",
    "systems-deep-dive": "research",
    "evidence-evaluator": "matching",
    "curriculum": "qa",
    "lesson-writer": "generation",
    "session-writer": "generation",
    "interview-generation": "qa",
}

ROLE_SLOT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "router": ("reasoning", "router"),
    "workflow-router": ("reasoning", "router"),
    "planner": ("reasoning", "planner"),
    "advisor": ("reasoning", "planner"),
    "job-analysis": ("extraction", "research"),
    "company-research": ("research",),
    "technical-research": ("research",),
    "systems-deep-dive": ("research",),
    "evidence-evaluator": ("matching", "generation"),
    "curriculum": ("qa", "generation"),
    "lesson-writer": ("generation", "qa"),
    "session-writer": ("generation", "qa"),
    "interview-generation": ("qa", "generation"),
}


def resolve_slot_config(routing: dict[str, Any], role: str) -> dict[str, Any] | None:
    """Return the first matching routing slot configuration for an agent role."""
    for key in (*ROLE_SLOT_CANDIDATES.get(role, ()), role):
        cfg = routing.get(key)
        if isinstance(cfg, dict) and cfg:
            return cfg
    return None


def resolve_provider_credentials(
    provider_key: str,
    user_providers: dict[str, Any],
    system_providers: dict[str, Any],
) -> tuple[str, str | None]:
    """Resolve credentials with user-BYOKey precedence over platform/env keys.

    Order: the user's non-empty key for the provider, then the platform's,
    then environment fallbacks (``LLM_OPENAI_API_KEY``/``OPENAI_API_KEY`` and
    matching base-URL variables). Empty or whitespace keys are skipped.

    Args:
        provider_key: Provider name; matched case-insensitively.
        user_providers: Per-user provider configuration by lowercased name.
        system_providers: Platform provider configuration by lowercased name.

    Returns:
        ``(api_key, base_url)``; the key may be empty if nothing is configured
        and the base URL may be ``None`` to let the SDK default apply.
    """
    norm_key = provider_key.lower()

    if norm_key in user_providers:
        u_cfg = user_providers[norm_key]
        u_key = u_cfg.get("api_key")
        if u_key and u_key.strip():
            return u_key.strip(), u_cfg.get("base_url")

    if norm_key in system_providers:
        s_cfg = system_providers[norm_key]
        s_key = s_cfg.get("api_key")
        if s_key and s_key.strip():
            return s_key.strip(), s_cfg.get("base_url")


    env_key = os.environ.get("LLM_OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    env_base = os.environ.get("LLM_OPENAI_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    return env_key, env_base


def create_model_instance(
    provider_key: str,
    model: str,
    temperature: float,
    api_key: str,
    base_url: str | None,
    timeout_s: float,
) -> BaseChatModel:
    """Instantiate an OpenAI-compatible chat model for a provider.

    Applies provider default base URLs when none is given (OpenRouter,
    Ollama), leaves other providers on the SDK default, and disables SDK
    retries so the orchestration/retry layer owns retry policy. A placeholder
    key is used when none is configured (local providers often ignore it).

    Args:
        provider_key: Provider name used to pick a default base URL.
        model: Model identifier.
        temperature: Sampling temperature.
        api_key: Resolved API key (may be empty).
        base_url: Explicit base URL; environment/default resolution otherwise.
        timeout_s: Per-request timeout in seconds.

    Returns:
        A configured ``ChatOpenAI`` client.
    """
    norm_provider = provider_key.lower()
    norm_base = base_url or os.environ.get("OPENAI_BASE_URL")
    if not norm_base:
        if norm_provider == "openrouter":
            norm_base = "https://openrouter.ai/api/v1"
        elif norm_provider == "ollama":
            norm_base = "http://localhost:11434/v1"

    return ChatOpenAI(
        model=model,
        api_key=SecretStr(api_key or "sk-dummy-key"),
        base_url=norm_base,
        temperature=temperature,
        timeout=timeout_s,
        max_retries=0,
    )


def resolve_chat_model_for_role(
    role: str,
    llm_config_payload: dict[str, Any] | None,
    timeout_s: float = 90.0,
) -> BaseChatModel:
    """Resolve the chat model for a functional role with optional fallback.

    Maps agent/role names to a routing slot (router, planner, research,
    generation), reads the slot's primary/fallback definitions, and applies
    credential resolution per provider. When no slot or model is configured
    it falls back to ``LLM_DEFAULT_MODEL``/``OPENAI_MODEL`` (``gpt-4o``).
    A defined fallback is bound via ``with_fallbacks`` so provider failures
    automatically retry on the secondary model.

    Args:
        role: Agent id or functional role name.
        llm_config_payload: Optional ``user_providers``, ``system_providers``,
            and ``model_routing`` configuration.
        timeout_s: Per-request model timeout in seconds.

    Returns:
        The primary model, or a fallback-wrapped model when one is defined.
    """
    cfg = llm_config_payload or {}
    user_providers = cfg.get("user_providers") or {}
    system_providers = cfg.get("system_providers") or {}
    routing = cfg.get("model_routing") or {}

    slot_config = resolve_slot_config(routing, role)

    primary_def = None
    fallback_def = None

    if slot_config and isinstance(slot_config, dict):
        primary_def = slot_config.get("primary")
        fallback_def = slot_config.get("fallback")

    default_model = os.environ.get("LLM_DEFAULT_MODEL") or os.environ.get(
        "OPENAI_MODEL", "gpt-4o"
    )
    if primary_def:
        p_provider = primary_def.get("provider_key") or "openai"
        p_model = primary_def.get("model") or default_model
        p_raw_temp = primary_def.get("temperature")
        if p_raw_temp is None:
            logger.warning(
                "Missing/null primary temperature for role=%s model=%s; falling back to 0.2",
                role,
                p_model,
            )
            p_temp = 0.2
        else:
            p_temp = float(p_raw_temp)
    else:
        p_provider = "openai"
        p_model = default_model
        p_temp = 0.2

    p_key, p_base = resolve_provider_credentials(p_provider, user_providers, system_providers)
    primary_model = create_model_instance(p_provider, p_model, p_temp, p_key, p_base, timeout_s)

    if fallback_def and isinstance(fallback_def, dict) and fallback_def.get("model"):
        f_provider = fallback_def.get("provider_key") or "openai"
        f_model = fallback_def.get("model")
        f_raw_temp = fallback_def.get("temperature")
        if f_raw_temp is None:
            logger.warning(
                "Missing/null fallback temperature for role=%s model=%s; falling back to 0.2",
                role,
                f_model,
            )
            f_temp = 0.2
        else:
            f_temp = float(f_raw_temp)
        f_key, f_base = resolve_provider_credentials(f_provider, user_providers, system_providers)
        fallback_model = create_model_instance(
            f_provider, str(f_model or "gpt-4o"), f_temp, f_key, f_base, timeout_s
        )
        return primary_model.with_fallbacks([fallback_model])  # type: ignore[return-value]

    return primary_model
