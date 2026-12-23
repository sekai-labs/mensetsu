"""Bounded recovery policy for agent retries and delegated helpers.

The policy is intentionally data-only: callers decide when to retry or delegate,
while this module keeps helper ownership, evidence packets, and prompt-size
measurements deterministic and bounded.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.contracts.v1 import AgentExecution, Artifact, Delegation
from src.orchestration.sanitizer import sanitize_text

MAX_HELPERS_PER_UNIT = 1
MAX_HELPER_EVIDENCE_ITEMS = 6
MAX_HELPER_EVIDENCE_SNIPPET_CHARS = 240
MAX_HELPER_SUMMARY_CHARS = 2_000
MAX_PARENT_EVIDENCE_ITEMS = 6
MAX_PARENT_EVIDENCE_PACKET_CHARS = 2_400

MAX_BOUND_EVIDENCE_IDS = 24
MAX_BOUND_EVIDENCE_CITATIONS = 12
MAX_BOUND_EVIDENCE_SNIPPET_CHARS = 400

CONTEXT_SCOPE_WARNING_CHARS = 48_000
CONTEXT_MEASUREMENT_KEY_LIMIT = 5

UNIT_OVERLAP_JACCARD = 0.75
UNIT_OVERLAP_CONTAINMENT = 0.8
UNIT_OVERLAP_MIN_SHARED_TOKENS = 3

UNRECOVERABLE_SIDE_EFFECT_TOOLS = frozenset(
    {
        "delete_resource",
        "execute_shell",
        "publish_external",
        "send_email",
        "transfer_funds",
        "write_external",
    }
)

_UNIT_STOPWORDS = frozenset(
    {
        "and",
        "for",
        "from",
        "into",
        "its",
        "the",
        "this",
        "that",
        "with",
        "your",
    }
)
_UNIT_TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9_+.-]*")


class HelperOutputError(ValueError):
    """Raised when a delegated helper's output cannot be trusted by its parent."""


@dataclass(frozen=True, slots=True)
class HelperResult:
    child_execution_id: str
    agent_id: str
    summary: str
    evidence: tuple[dict[str, Any], ...]
    evidence_omitted: int

    def as_packet(self) -> dict[str, Any]:
        """Serialize the validated helper result into a JSON-ready packet.

        Returns:
            A mapping with summary, evidence and omission count, marked as
            validated so the parent can trust it.
        """
        return {
            "child_execution_id": self.child_execution_id,
            "agent_id": self.agent_id,
            "summary": self.summary,
            "evidence": list(self.evidence),
            "evidence_omitted": self.evidence_omitted,
            "validated": True,
        }

    def to_json(self) -> str:
        """Render the helper packet as compact UTF-8 JSON text.

        Returns:
            A compact JSON string suitable for handing back to the parent model.
        """
        return json.dumps(self.as_packet(), ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class ContextMeasurement:
    system_prompt_chars: int
    objective_chars: int
    context_chars: int
    recovery_chars: int
    total_prompt_chars: int
    estimated_prompt_tokens: int
    largest_context_keys: tuple[tuple[str, int], ...]
    exceeds_scope_threshold: bool
    recommended_action: str

    def as_event_payload(self) -> dict[str, Any]:
        """Convert the measurement into an event-log payload.

        Returns:
            A JSON-serializable mapping of character counts, the estimated
            token count, largest context keys and the recommended action.
        """
        return {
            "system_prompt_chars": self.system_prompt_chars,
            "objective_chars": self.objective_chars,
            "context_chars": self.context_chars,
            "recovery_chars": self.recovery_chars,
            "total_prompt_chars": self.total_prompt_chars,
            "estimated_prompt_tokens": self.estimated_prompt_tokens,
            "largest_context_keys": [
                {"key": key, "chars": chars} for key, chars in self.largest_context_keys
            ],
            "exceeds_scope_threshold": self.exceeds_scope_threshold,
            "recommended_action": self.recommended_action,
        }


def _unit_tokens(value: str) -> frozenset[str]:
    """Extract comparable content tokens from a free-text objective.

    Tokens shorter than three characters and common stopwords are dropped so
    overlap checks focus on meaningful terms.

    Args:
        value: Objective or unit description text.

    Returns:
        A casefolded set of significant tokens.
    """
    return frozenset(
        token
        for token in _UNIT_TOKEN_PATTERN.findall(value.casefold())
        if len(token) >= 3 and token not in _UNIT_STOPWORDS
    )


def objectives_overlap(left: str, right: str) -> bool:
    """Return True when two free-text helper objectives describe the same unit."""
    left_tokens = _unit_tokens(left)
    right_tokens = _unit_tokens(right)
    if not left_tokens or not right_tokens:
        left_normalized = " ".join(left.split()).casefold()
        return bool(left_normalized) and left_normalized == " ".join(right.split()).casefold()
    if left_tokens == right_tokens:
        return True
    shared = left_tokens & right_tokens
    if len(shared) < UNIT_OVERLAP_MIN_SHARED_TOKENS:
        return False
    smaller = min(len(left_tokens), len(right_tokens))
    if len(shared) / smaller >= UNIT_OVERLAP_CONTAINMENT:
        return True
    union = left_tokens | right_tokens
    return len(shared) / len(union) >= UNIT_OVERLAP_JACCARD


def find_conflicting_objective(objective: str, objectives: Sequence[str]) -> str | None:
    """Return an already-claimed unit that overlaps the requested objective."""
    for claimed in objectives:
        if objectives_overlap(objective, claimed):
            return claimed
    return None


def find_conflicting_helper(
    objective: str, delegations: Sequence[Delegation]
) -> Delegation | None:
    """Return an existing helper for the same unit, excluding rejected requests."""
    for delegation in delegations:
        if delegation.status == "rejected":
            continue
        if objectives_overlap(objective, delegation.objective):
            return delegation
    return None


def agent_has_unrecoverable_side_effects(definition: Any) -> bool:
    """Return True when an agent may perform work that cannot be safely retried."""
    if bool(getattr(definition, "unrecoverable_side_effects", False)):
        return True
    return any(
        tool in UNRECOVERABLE_SIDE_EFFECT_TOOLS
        for tool in getattr(definition, "allowed_tools", ())
    )


def _bounded_snippet(value: Any, limit: int) -> str:
    """Sanitize a possibly non-string value and truncate it.

    Args:
        value: Candidate snippet or label.
        limit: Maximum number of characters to keep.

    Returns:
        The sanitized prefix, or an empty string for non-string input.
    """
    if not isinstance(value, str):
        return ""
    return sanitize_text(value)[:limit]


def build_parent_evidence_packet(
    artifacts: Sequence[Artifact],
    parent_execution_id: str,
    *,
    max_items: int = MAX_PARENT_EVIDENCE_ITEMS,
    max_chars: int = MAX_PARENT_EVIDENCE_PACKET_CHARS,
) -> dict[str, Any]:
    """Build a small packet of the parent's own evidence for a helper's context."""
    owned = sorted(
        (
            artifact
            for artifact in artifacts
            if artifact.type == "evidence"
            and artifact.agent_execution_id == parent_execution_id
            and artifact.evidence is not None
        ),
        key=lambda artifact: (artifact.created_at, artifact.id),
    )
    items: list[dict[str, Any]] = []
    used_chars = 0
    for artifact in owned:
        if len(items) >= max_items:
            break
        evidence = artifact.evidence
        assert evidence is not None
        item = {
            "id": artifact.id,
            "title": _bounded_snippet(evidence.title, 120),
            "source_url": _bounded_snippet(evidence.source_url, 300),
            "snippet": _bounded_snippet(evidence.snippet, MAX_HELPER_EVIDENCE_SNIPPET_CHARS),
            "confidence": evidence.confidence,
        }
        item_chars = len(json.dumps(item, ensure_ascii=False, default=str))
        if items and used_chars + item_chars > max_chars:
            break
        items.append(item)
        used_chars += item_chars
    return {
        "evidence": items,
        "evidence_omitted": max(0, len(owned) - len(items)),
        "ownership_note": (
            "Parent evidence is context only. Collect and cite evidence saved by this execution."
        ),
    }


def extract_evidence_ids(value: Any) -> set[str]:
    """Collect evidence/source IDs referenced anywhere in a structured output."""
    found: set[str] = set()

    def visit(item: Any) -> None:
        """Recursively collect ID strings from evidence/source key lists.

        Args:
            item: Arbitrary structured value to traverse in place; results are
                accumulated in the enclosing ``found`` set.
        """
        if isinstance(item, dict):
            for key, child in item.items():
                if key in {"evidence_ids", "source_ids"} and isinstance(child, list):
                    found.update(entry for entry in child if isinstance(entry, str))
                visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return found


def _helper_evidence_items(
    artifacts: Sequence[Artifact],
    child_execution_id: str,
    referenced_ids: set[str],
) -> tuple[list[dict[str, Any]], int]:
    """Select bounded evidence summaries owned by one helper execution.

    Referenced evidence is ordered first, and each field is sanitized and
    truncated to keep the parent's context small.

    Args:
        artifacts: All artifacts available to the run.
        child_execution_id: Execution whose evidence may be included.
        referenced_ids: Evidence IDs the helper cited; these sort first.

    Returns:
        A ``(items, omitted_count)`` pair where ``omitted_count`` is owned
        evidence that did not fit.
    """
    owned = sorted(
        (
            artifact
            for artifact in artifacts
            if artifact.type == "evidence"
            and artifact.agent_execution_id == child_execution_id
            and artifact.evidence is not None
        ),
        key=lambda artifact: (artifact.id not in referenced_ids, artifact.created_at, artifact.id),
    )
    items: list[dict[str, Any]] = []
    for artifact in owned:
        if len(items) >= MAX_HELPER_EVIDENCE_ITEMS:
            break
        evidence = artifact.evidence
        assert evidence is not None
        items.append(
            {
                "id": artifact.id,
                "title": _bounded_snippet(evidence.title, 120),
                "source_url": _bounded_snippet(evidence.source_url, 300),
                "snippet": _bounded_snippet(evidence.snippet, MAX_HELPER_EVIDENCE_SNIPPET_CHARS),
                "confidence": evidence.confidence,
            }
        )
    return items, max(0, len(owned) - len(items))


def validate_helper_result(
    child_execution: AgentExecution,
    candidate: Mapping[str, Any],
    artifacts: Sequence[Artifact],
) -> HelperResult:
    """Validate a helper's output before the parent may rely on it."""
    if child_execution.status != "completed":
        raise HelperOutputError(
            f"helper execution {child_execution.id} did not complete (status={child_execution.status})"
        )
    if not child_execution.artifact_ids:
        raise HelperOutputError(f"helper execution {child_execution.id} produced no artifact")

    artifact_by_id = {artifact.id: artifact for artifact in artifacts}
    referenced_ids = extract_evidence_ids(candidate)
    for evidence_id in sorted(referenced_ids):
        artifact = artifact_by_id.get(evidence_id)
        if artifact is None or artifact.type != "evidence":
            raise HelperOutputError(
                f"helper output references missing evidence '{evidence_id}'"
            )
        if artifact.agent_execution_id != child_execution.id:
            raise HelperOutputError(
                f"helper output references evidence '{evidence_id}' owned by another execution"
            )

    summary = " ".join(
        str(child_execution.public_summary or candidate.get("summary") or "").split()
    )
    if not summary:
        raise HelperOutputError(f"helper execution {child_execution.id} returned an empty summary")

    evidence, omitted = _helper_evidence_items(
        artifacts, child_execution.id, referenced_ids
    )
    return HelperResult(
        child_execution_id=child_execution.id,
        agent_id=child_execution.agent_id,
        summary=summary[:MAX_HELPER_SUMMARY_CHARS],
        evidence=tuple(evidence),
        evidence_omitted=omitted,
    )


def _compact_nested_value(value: Any, *, max_str: int = 1200, max_items: int = 12) -> Any:
    """Recursively bound oversized strings and lists in downstream context payloads."""
    if isinstance(value, str):
        return value if len(value) <= max_str else f"{value[:max_str]}... [truncated]"
    if isinstance(value, list):
        items = [
            _compact_nested_value(item, max_str=max_str, max_items=max_items)
            for item in value[:max_items]
        ]
        if len(value) > max_items:
            items.append(f"... ({len(value) - max_items} more items omitted)")
        return items
    if isinstance(value, dict):
        return {
            k: _compact_nested_value(v, max_str=max_str, max_items=max_items)
            for k, v in value.items()
        }
    return value


def bound_evidence_inputs(input_data: Mapping[str, Any]) -> dict[str, Any]:
    """Cap evidence-heavy and verbose downstream prompt fields."""
    if not input_data:
        return {}
    bounded = dict(input_data)

    for text_key, limit in (("resume_text", 6000), ("job_description", 6000), ("candidate", 10000)):
        raw = bounded.get(text_key)
        if isinstance(raw, str) and len(raw) > limit:
            bounded[text_key] = f"{raw[:limit]}... [truncated {len(raw) - limit} chars]"

    for nested_key in (
        "company_research",
        "technical_research",
        "job_analysis",
        "match_analysis",
        "curriculum",
        "source_metadata",
    ):
        val = bounded.get(nested_key)
        if val is not None:
            try:
                raw_len = len(json.dumps(val, ensure_ascii=False, default=str))
            except (TypeError, ValueError):
                raw_len = 0
            if raw_len > 12000:
                bounded[nested_key] = _compact_nested_value(val)

    prior_ids = bounded.get("prior_evidence_ids")
    if isinstance(prior_ids, list):
        ids = [entry for entry in prior_ids if isinstance(entry, str)]
        if len(ids) > MAX_BOUND_EVIDENCE_IDS:
            bounded["prior_evidence_ids"] = ids[:MAX_BOUND_EVIDENCE_IDS]
            bounded["prior_evidence_ids_omitted"] = len(ids) - MAX_BOUND_EVIDENCE_IDS

    for key in ("citation_ids", "evidence_ids"):
        values = bounded.get(key)
        if isinstance(values, list):
            ids = [entry for entry in values if isinstance(entry, str)]
            if len(ids) > MAX_BOUND_EVIDENCE_IDS:
                bounded[key] = ids[:MAX_BOUND_EVIDENCE_IDS]
                bounded[f"{key}_omitted"] = len(ids) - MAX_BOUND_EVIDENCE_IDS

    citations = bounded.get("evidence_citations")
    if isinstance(citations, list):
        clipped: list[Any] = []
        omitted = 0
        for citation in citations:
            if len(clipped) >= MAX_BOUND_EVIDENCE_CITATIONS:
                omitted += 1
                continue
            if isinstance(citation, dict):
                item = dict(citation)
                if isinstance(item.get("snippet"), str):
                    item["snippet"] = _bounded_snippet(
                        item["snippet"], MAX_BOUND_EVIDENCE_SNIPPET_CHARS
                    )
                clipped.append(item)
            else:
                clipped.append(citation)
        bounded["evidence_citations"] = clipped
        if omitted:
            bounded["evidence_citations_omitted"] = omitted

    return bounded


def measure_injected_context(
    system_prompt: str,
    objective: str,
    input_data: Mapping[str, Any],
    recovery_context: Any | None = None,
) -> ContextMeasurement:
    """Measure prompt/context size using the fields already injected into the model."""
    key_sizes: list[tuple[str, int]] = []
    for key, value in input_data.items():
        try:
            size = len(json.dumps(value, ensure_ascii=False, default=str))
        except (TypeError, ValueError):
            size = len(str(value))
        key_sizes.append((str(key), size))
    key_sizes.sort(key=lambda item: (-item[1], item[0]))

    recovery_chars = 0
    if recovery_context is not None:
        recovery_chars = len(str(getattr(recovery_context, "previous_error", "")))

    context_chars = sum(size for _, size in key_sizes)
    total_prompt_chars = len(system_prompt) + len(objective) + context_chars + recovery_chars
    exceeds = total_prompt_chars > CONTEXT_SCOPE_WARNING_CHARS
    return ContextMeasurement(
        system_prompt_chars=len(system_prompt),
        objective_chars=len(objective),
        context_chars=context_chars,
        recovery_chars=recovery_chars,
        total_prompt_chars=total_prompt_chars,
        estimated_prompt_tokens=(total_prompt_chars + 3) // 4,
        largest_context_keys=tuple(key_sizes[:CONTEXT_MEASUREMENT_KEY_LIMIT]),
        exceeds_scope_threshold=exceeds,
        recommended_action="scoped_retrieval_or_chunking" if exceeds else "none",
    )
