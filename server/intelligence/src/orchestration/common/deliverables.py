"""Shared deliverable selection helpers excluding advisor review artifacts."""

from __future__ import annotations

from typing import Any

from src.contracts.v1 import Artifact
from src.orchestration.common.revisions import revision_suffix


def select_stage_deliverable(
    artifacts: list[Artifact],
    base_task_id: str,
    artifact_type: str,
    revision: int,
) -> dict[str, Any]:
    """Return the newest approved deliverable for a stage and revision.

    Excludes advisor review verdict artifacts (``exec_review_*``) so review
    verdicts can never overwrite the underlying stage deliverable.
    """
    suffix = revision_suffix(revision)
    candidates = [
        artifact
        for artifact in artifacts
        if artifact.review_status == "approved"
        and artifact.type == artifact_type
        and not (artifact.agent_execution_id or "").startswith("exec_review_")
        and (
            artifact.task_id == base_task_id
            or artifact.task_id == f"{base_task_id}{suffix}"
            or (artifact.task_id or "").startswith(f"{base_task_id}_final_r")
        )
    ]
    if not candidates:
        return {}
    content = max(candidates, key=lambda artifact: (artifact.created_at, artifact.id)).content
    return content if isinstance(content, dict) else {}
