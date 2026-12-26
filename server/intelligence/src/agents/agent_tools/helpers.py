"""Tool implementations exposed to delegated research agents."""
import logging
import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.extractor.models import PromptInjectionDefense
from src.orchestration.sanitizer import sanitize_text

logger = logging.getLogger("mensetsu.agents.runtime")


def contain_untrusted_text(text: str, label: str = "EXTERNAL_UNTRUSTED_CONTENT") -> str:
    """Wrap sanitized external text in a boundary-safe untrusted block."""
    return PromptInjectionDefense.wrap_untrusted_input(sanitize_text(text), label=label)

READ_SOURCE_ALIASES = {
    "url": ("url", "link", "source_url", "source"),
}
SAVE_EVIDENCE_ALIASES = {
    "source_url": ("source_url", "url", "link", "source"),
    "snippet": ("snippet", "quote", "exact_quote", "excerpt", "citation", "text"),
    "title": ("title", "name", "page_title"),
    "confidence": ("confidence",),
}
SAVE_FINDING_ALIASES = {
    "category": ("category", "topic", "area"),
    "claim": ("claim", "finding", "statement", "text"),
    "confidence": ("confidence",),
    "evidence_ids": ("evidence_ids", "evidence", "sources", "source_ids"),
}
SAVE_FINDING_OPTIONAL = frozenset({"evidence_ids"})


def normalize_tool_args(
    tool_name: str,
    raw_args: dict[str, Any],
    aliases: dict[str, tuple[str, ...]],
    optional: frozenset[str] = frozenset(),
) -> tuple[dict[str, Any], str | None]:
    """Resolve alias-based tool arguments against their canonical names.

    Each canonical argument is filled from the first alias that carries a
    non-empty value. Unknown keys are rejected so the model cannot silently
    pass misspelled arguments.

    Args:
        tool_name: Tool name used in error messages.
        raw_args: Arguments exactly as supplied by the model.
        aliases: Canonical name to accepted aliases mapping.
        optional: Canonical names that may be omitted from the result.

    Returns:
        A ``(resolved, error)`` pair; ``error`` is a user-facing message and
        ``resolved`` is empty when validation fails.
    """
    known = {alias for names in aliases.values() for alias in names}
    unknown = sorted(k for k in raw_args if k not in known)
    valid_names = ", ".join(
        f"{canonical}{' (optional)' if canonical in optional else ''} "
        f"(aliases: {', '.join(a for a in names if a != canonical) or 'none'})"
        for canonical, names in aliases.items()
    )
    if unknown:
        return {}, f"Error: {tool_name} got unknown argument(s) {unknown}. Valid arguments: {valid_names}."
    resolved: dict[str, Any] = {}
    for canonical, names in aliases.items():
        value = next((raw_args[n] for n in names if raw_args.get(n) not in (None, "")), None)
        if value is None:
            if canonical in optional:
                continue
            return {}, f"Error: {tool_name} is missing '{canonical}'. Valid arguments: {valid_names}."
        resolved[canonical] = value
    return resolved, None

def parse_confidence(value: Any, tool_name: str) -> float | str:
    """Coerce a model-supplied confidence into a bounded float.

    Booleans are rejected even though they are ``int`` subclasses, and values
    outside ``[0.0, 1.0]`` or non-finite numbers are refused.

    Args:
        value: Raw confidence value from the tool call.
        tool_name: Tool name used in the returned error message.

    Returns:
        The parsed float, or an error string when the value is invalid.
    """
    error = f"Error: {tool_name} 'confidence' must be a finite number between 0.0 and 1.0."
    if isinstance(value, bool):
        return error
    try:
        confidence = float(value)
    except (TypeError, ValueError, OverflowError):
        return error
    if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
        return error
    return confidence


class ReadSourceArgs(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str | None = Field(default=None, description="URL to fetch (from search results or provided company URLs).")


class SaveEvidenceArgs(BaseModel):
    model_config = ConfigDict(extra="allow")
    source_url: str | None = Field(default=None, description="Exact URL you fetched with read_source.")
    title: str | None = Field(default=None, description="Title of the source page.")
    snippet: str | None = Field(default=None, description="Verbatim substring copied from the fetched page text.")
    confidence: float | None = Field(default=None, description="Confidence between 0.0 and 1.0.")


class SaveFindingArgs(BaseModel):
    model_config = ConfigDict(extra="allow")
    category: str | None = Field(default=None, description="Finding category, e.g. architecture.")
    claim: str | None = Field(default=None, description="The finding or deduction.")
    confidence: float | None = Field(default=None, description="Confidence between 0.0 and 1.0.")
    evidence_ids: list[str] | None = Field(
        default=None, description="Evidence IDs (from save_evidence) that support this finding."
    )


