"""Revision-scoped task identifier helpers for orchestration workflows."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.orchestration.static_support import StaticWorkflowState


def revision_suffix(revision: int) -> str:
    """Return the deterministic suffix appended to tasks created by a final revision."""
    return "" if revision <= 0 else f"_final_r{revision}"


def revision_task_id(task_id: str, revision: int) -> str:
    """Version a task/artifact identifier so revisions never overwrite superseded work."""
    return f"{task_id}{revision_suffix(revision)}"


def revision_task_suffix(state: StaticWorkflowState) -> str:
    """Return the suffix for the workflow's active final revision.

    Args:
        state: Static workflow state carrying ``final_revision``.

    Returns:
        ``""`` for revision 0, otherwise ``_final_r<N>``.
    """
    return revision_suffix(state.final_revision)


def stage_task_id(base: str, run_id: str, state: StaticWorkflowState) -> str:
    """Build a deterministic stage task id scoped to the active final revision."""
    return f"{base}_{run_id[:8]}{revision_task_suffix(state)}"


def with_revision_guidance(
    input_data: dict[str, Any], state: StaticWorkflowState
) -> dict[str, Any]:
    """Attach the reviewer's bounded recovery guidance for a revised rerun."""
    if state.final_revision > 0 and state.revision_recovery_strategy:
        return {**input_data, "review_recovery_strategy": state.revision_recovery_strategy}
    return input_data


def hybrid_stage_task_id(base_task_id: str, revision: int) -> str:
    """Append the final-revision suffix to an existing hybrid task identifier."""
    return f"{base_task_id}{revision_suffix(revision)}"
