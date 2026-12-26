"""Deterministic output-quality metrics for workflow run deliverables.

The gate is intentionally side-effect free: callers pass the exact outputs they
are about to persist and receive a metric report.  A workflow raises only when a
present output is internally inconsistent; missing research or generation output
is reported as skipped so degraded runs keep their explicit degraded semantics.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

COMPLEMENTS_RELATION = "complements"


@dataclass(frozen=True, slots=True)
class EvalMetricResult:
    """One deterministic quality metric."""

    metric_name: str
    passed: bool
    score: float
    reason: str


class OutputQualityError(ValueError):
    """Raised when a workflow attempts to persist invalid or unrecorded-missing outputs."""


@dataclass(frozen=True, slots=True)
class RunOutputValidation:
    """Metric report returned by :func:`validate_run_outputs`."""

    metrics: tuple[EvalMetricResult, ...]

    @property
    def passed(self) -> bool:
        """Return whether every collected metric passed.

        Returns:
            True when all metrics passed, including skipped/degraded ones that
            were recorded as passing.
        """
        return all(metric.passed for metric in self.metrics)

    @property
    def failures(self) -> tuple[EvalMetricResult, ...]:
        """Return the metrics that did not pass.

        Returns:
            A tuple of failing ``EvalMetricResult`` objects, in report order.
        """
        return tuple(metric for metric in self.metrics if not metric.passed)

    def raise_if_invalid(self, *, context: str = "workflow run") -> None:
        """Raise a single aggregated error when any metric failed.

        Args:
            context: Prefix used in the error message to identify the caller.

        Raises:
            OutputQualityError: If at least one metric failed; the message
                lists each failing metric and its reason.
        """
        if self.passed:
            return
        details = "; ".join(
            f"{metric.metric_name}: {metric.reason}" for metric in self.failures
        )
        raise OutputQualityError(f"{context} failed output quality validation: {details}")

    def __iter__(self) -> Iterator[EvalMetricResult]:
        """Iterate over the report's metrics in order.

        Returns:
            An iterator over the contained metrics.
        """
        return iter(self.metrics)

    def __len__(self) -> int:
        """Return the number of metrics in the report.

        Returns:
            The metric count.
        """
        return len(self.metrics)

    def __getitem__(self, index: int) -> EvalMetricResult:
        """Return the metric at ``index`` for sequence-style access.

        Args:
            index: Zero-based metric index.

        Returns:
            The selected metric.

        Raises:
            IndexError: If ``index`` is out of range.
        """
        return self.metrics[index]


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a named attribute from a mapping or object.

    Args:
        value: Mapping or object to read from.
        name: Field or attribute name.
        default: Returned when the key/attribute is absent.

    Returns:
        The field value, or ``default`` if unavailable.
    """
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _mapping(value: Any) -> dict[str, Any]:
    """Convert a mapping or pydantic-style model into a plain dict.

    Args:
        value: Mapping, model with ``model_dump``, or any other object.

    Returns:
        A shallow dict copy; an empty dict for unsupported values or
        non-dict dumps.
    """
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, "model_dump"):
        dumped = value.model_dump()
        return dumped if isinstance(dumped, dict) else {}
    return {}


def _missing_reason(reasons: Mapping[str, Any] | None, key: str) -> str | None:
    """Return a non-empty degradation reason for ``key``, if recorded.

    Args:
        reasons: Mapping of output name to recorded failure reason, or None.
        key: Output identifier to look up.

    Returns:
        The stripped reason string, or ``None`` when absent or blank.
    """
    if not reasons:
        return None
    reason = reasons.get(key)
    return str(reason).strip() if reason is not None and str(reason).strip() else None


def _iter_items(value: Any) -> list[Any]:
    """Materialize an optional sequence as a list.

    Args:
        value: Any sequence, or ``None``.

    Returns:
        A list of the items; empty when ``value`` is falsy.
    """
    return list(value or [])


def _normalise_text(value: Any) -> str:
    """Casefold and collapse whitespace for comparison keys.

    Args:
        value: Any value to normalize; ``None`` becomes an empty string.

    Returns:
        A lowercase, single-spaced comparison string.
    """
    return " ".join(str(value or "").casefold().split())


def _normalise_skill(value: Any) -> str:
    """Normalize a skill identifier, treating hyphens/underscores as spaces.

    Args:
        value: Skill name or slug.

    Returns:
        The normalized skill key used for set membership checks.
    """
    return _normalise_text(str(value or "").replace("-", " ").replace("_", " "))


def _skill_keys(skills: Sequence[Any]) -> set[str]:
    """Collect all normalized names and slugs for a set of skills.

    Args:
        skills: Skill objects or mappings with ``name`` and/or ``slug``.

    Returns:
        The set of non-empty normalized skill identifiers.
    """
    keys: set[str] = set()
    for skill in skills:
        for field_name in ("name", "slug"):
            key = _normalise_skill(_field(skill, field_name))
            if key:
                keys.add(key)
    return keys


def _provenance_problem(artifact: Any) -> str | None:
    """Check that an evidence artifact carries complete provenance.

    Requires non-empty ``source_url``, ``title``, and ``snippet`` fields plus a
    confidence in ``[0, 1]``.

    Args:
        artifact: Evidence artifact object or mapping.

    Returns:
        A human-readable problem description, or ``None`` when provenance is
        valid.
    """
    artifact_id = str(_field(artifact, "id") or "<unknown>")
    provenance = _field(artifact, "evidence")
    if provenance is None:
        return f"evidence {artifact_id} has no provenance record"
    data = _mapping(provenance)
    missing = [
        field
        for field in ("source_url", "title", "snippet")
        if not str(data.get(field) or "").strip()
    ]
    if missing:
        return f"evidence {artifact_id} provenance is missing {', '.join(missing)}"
    confidence = data.get("confidence")
    if confidence is None:
        return f"evidence {artifact_id} provenance confidence is invalid"
    try:
        numeric_confidence = float(confidence)
    except (TypeError, ValueError):
        return f"evidence {artifact_id} provenance confidence is invalid"
    if not 0.0 <= numeric_confidence <= 1.0:
        return f"evidence {artifact_id} provenance confidence is outside [0, 1]"
    return None


