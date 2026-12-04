"""Citation helpers for evidence artifacts."""
from collections.abc import Iterable
from typing import Any

from src.contracts.v1 import Artifact


def build_evidence_citations(
    artifacts: Iterable[Artifact],
    *,
    limit: int | None = None,
    require_evidence: bool = False,
    prefer_evidence_title: bool = False,
) -> list[dict[str, Any]]:
    """Build the citation dictionaries shared by curriculum and question prompts."""
    citations: list[dict[str, Any]] = []
    for artifact in artifacts:
        if artifact.type != "evidence":
            continue
        evidence = artifact.evidence
        if require_evidence and not evidence:
            continue
        title = evidence.title if evidence and prefer_evidence_title else artifact.title
        if prefer_evidence_title and not title:
            title = artifact.title
        citations.append(
            {
                "id": artifact.id,
                "title": title,
                "url": evidence.source_url
                if evidence
                else (artifact.source_links[0].url if artifact.source_links else ""),
                "snippet": evidence.snippet
                if evidence
                else (
                    artifact.content.get("snippet", "")
                    if isinstance(artifact.content, dict)
                    else str(artifact.content)
                ),
            }
        )
        if limit is not None and len(citations) >= limit:
            break
    return citations
