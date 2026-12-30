"""Provider credential resolution and live model listing for server/tutor."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from src.net_guard import pinned_async_client, url_host_is_loopback

logger = logging.getLogger("mensetsu.tutor.providers")

_DEFAULT_MODELS: dict[str, list[str]] = {
    "openai": ["gpt-4o", "gpt-4o-mini", "o3-mini"],
    "openrouter": [
        "anthropic/claude-3.7-sonnet",
        "openai/gpt-4o",
        "google/gemini-2.5-pro",
    ],
    "anthropic": ["claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"],
    "gemini": ["gemini-2.5-flash", "gemini-2.5-pro"],
    "ollama": ["llama3.2", "qwen2.5-coder:14b"],
}


_PROVIDER_ENV_API_KEYS: dict[str, tuple[str, ...]] = {
    "openai": ("LLM_OPENAI_API_KEY", "OPENAI_API_KEY"),
    "openrouter": ("OPENROUTER_API_KEY", "LLM_OPENROUTER_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
}


def _provider_env_api_key(provider_key: str) -> str:
    """Return the first non-empty env API key for ``provider_key`` (aliases included)."""
    aliases = _PROVIDER_ENV_API_KEYS.get(provider_key, _PROVIDER_ENV_API_KEYS["openai"])
    for env_name in aliases:
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    return ""


def _parse_llm_config(llm_config_json: str | None) -> dict[str, Any]:
    if not llm_config_json:
        return {}
    try:
        parsed = json.loads(llm_config_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _provider_base_default(provider_key: str) -> str:
    norm = provider_key.lower()
    if norm == "openrouter":
        return "https://openrouter.ai/api/v1"
    if norm == "ollama":
        return os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
    if norm == "gemini":
        return "https://generativelanguage.googleapis.com/v1beta/openai"
    if norm == "anthropic":
        return "https://api.anthropic.com/v1"
    return "https://api.openai.com/v1"


def resolve_credentials(
    provider_key: str, llm_config_json: str | None
) -> tuple[str, str]:
    """Return ``(api_key, base_url)`` using user override -> system provider -> env."""
    cfg = _parse_llm_config(llm_config_json)
    norm = provider_key.lower().strip() or "openai"
    user_providers = cfg.get("user_providers") or {}
    system_providers = cfg.get("system_providers") or {}

    u_cfg = user_providers.get(norm) if isinstance(user_providers, dict) else None
    s_cfg = system_providers.get(norm) if isinstance(system_providers, dict) else None

    api_key = ""
    base_url = ""
    if isinstance(u_cfg, dict) and u_cfg.get("api_key"):
        api_key = str(u_cfg["api_key"])
        base_url = str(u_cfg.get("base_url") or "")
    elif isinstance(s_cfg, dict) and s_cfg.get("api_key"):
        api_key = str(s_cfg["api_key"])
        base_url = str(s_cfg.get("base_url") or "")

    if not api_key:
        api_key = _provider_env_api_key(norm)

    if not base_url:
        if norm == "openai":
            base_url = (
                os.environ.get("LLM_OPENAI_BASE_URL")
                or os.environ.get("OPENAI_BASE_URL")
                or _provider_base_default(norm)
            )
        else:
            base_url = _provider_base_default(norm)

    return api_key, base_url.rstrip("/")


def list_configured_providers(llm_config_json: str | None) -> list[dict[str, Any]]:
    cfg = _parse_llm_config(llm_config_json)
    user_providers = cfg.get("user_providers") or {}
    system_providers = cfg.get("system_providers") or {}
    keys: set[str] = set()
    if isinstance(user_providers, dict):
        keys.update(k.lower() for k in user_providers)
    if isinstance(system_providers, dict):
        keys.update(k.lower() for k in system_providers)
    for env_provider in _PROVIDER_ENV_API_KEYS:
        if _provider_env_api_key(env_provider):
            keys.add(env_provider)
    if not keys:
        keys.add("openai")

    results: list[dict[str, Any]] = []
    env_default = (
        os.environ.get("LLM_DEFAULT_MODEL")
        or os.environ.get("OPENAI_MODEL")
        or ""
    ).strip()
    routing = cfg.get("routing") if isinstance(cfg.get("routing"), dict) else {}
    for pkey in sorted(keys):
        api_key, base_url = resolve_credentials(pkey, llm_config_json)
        s_cfg = system_providers.get(pkey) if isinstance(system_providers, dict) else {}
        allowed = s_cfg.get("allowed_models") if isinstance(s_cfg, dict) else []
        defaults = list(allowed) if allowed else _DEFAULT_MODELS.get(pkey, [])
        routed_model = ""
        if isinstance(routing, dict):
            for slot in ("qa", "reasoning", "chat"):
                slot_cfg = routing.get(slot)
                if (
                    isinstance(slot_cfg, dict)
                    and str(slot_cfg.get("provider_key") or "").lower() == pkey
                    and slot_cfg.get("model")
                ):
                    routed_model = str(slot_cfg["model"]).strip()
                    break
        default_model = (
            routed_model
            or (defaults[0] if defaults else "")
            or (env_default if pkey == "openai" else "")
            or "gpt-4o"
        )
        results.append(
            {
                "provider_key": pkey,
                "name": str(
                    (s_cfg.get("name") if isinstance(s_cfg, dict) else None)
                    or pkey.capitalize()
                ),
                "has_key": bool(api_key) or pkey == "ollama",
                "base_url": base_url,
                "default_models": defaults,
                "default_model": default_model,
            }
        )
    return results


async def fetch_provider_models(
    provider_key: str, llm_config_json: str | None
) -> tuple[list[dict[str, str]], str]:
    """Fetch live model list from the provider API using backend-stored credentials."""
    norm = provider_key.lower().strip() or "openai"
    api_key, base_url = resolve_credentials(norm, llm_config_json)

    if norm == "ollama":
        ollama_root = base_url.removesuffix("/v1")
        try:
            ollama_url = f"{ollama_root}/api/tags"
            async with await pinned_async_client(
                ollama_url, timeout=6.0, allow_private=url_host_is_loopback(ollama_url)
            ) as client:
                resp = await client.get(f"{ollama_root}/api/tags")
                if resp.status_code == 200:
                    models = [
                        {
                            "id": str(m.get("name") or ""),
                            "name": str(m.get("name") or ""),
                            "owned_by": "ollama",
                        }
                        for m in resp.json().get("models", [])
                        if isinstance(m, dict) and m.get("name")
                    ]
                    if models:
                        return models, "live"
        except Exception as exc:
            logger.warning("Ollama model list failed: %s", exc)

    elif api_key:
        headers: dict[str, str] = {}
        url = f"{base_url}/models"
        if norm == "anthropic":
            headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            async with await pinned_async_client(url, timeout=8.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    raw_items = data.get("data") or data.get("models") or []
                    models: list[dict[str, str]] = []
                    for item in raw_items:
                        if not isinstance(item, dict):
                            continue
                        mid = str(item.get("id") or item.get("name") or "").strip()
                        if not mid:
                            continue
                        models.append(
                            {
                                "id": mid,
                                "name": str(item.get("name") or mid),
                                "owned_by": str(item.get("owned_by") or norm),
                            }
                        )
                    if models:
                        models.sort(key=lambda m: m["id"])
                        return models[:150], "live"
        except Exception as exc:
            logger.warning("Live model fetch failed for %s: %s", norm, exc)

    fallback = [
        {"id": m, "name": m, "owned_by": norm}
        for m in _DEFAULT_MODELS.get(norm, ["gpt-4o", "gpt-4o-mini"])
    ]
    return fallback, "fallback"
