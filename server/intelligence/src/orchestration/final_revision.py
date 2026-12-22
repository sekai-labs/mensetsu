"""Stage mapping for one bounded final-output revision."""

from collections.abc import Iterable
from typing import Any

from src.orchestration.common.revisions import (
    revision_suffix as revision_suffix,
)
from src.orchestration.common.revisions import (
    revision_task_id as revision_task_id,
)

_DOWNSTREAM = {
    "plan": {"plan", "research", "job", "synthesis", "curriculum", "questions", "final"},
    "research": {"research", "synthesis", "curriculum", "questions", "final"},
    "job": {"job", "synthesis", "curriculum", "questions", "final"},
    "synthesis": {"synthesis", "curriculum", "questions", "final"},
    "curriculum": {"curriculum", "questions", "final"},
    "questions": {"questions", "final"},
}

STAGE_AGENTS: dict[str, frozenset[str]] = {
    "plan": frozenset({"planner"}),
    "research": frozenset({"company-research", "technical-research"}),
    "job": frozenset({"job-analysis"}),
}

LOCAL_OUTPUT_STAGES = frozenset({"synthesis", "curriculum", "questions"})


async def assert_revision_tasks_completed(
    ledger: Any, run_id: str, plan_revision: int
) -> None:
    """Fail closed when a revision-scoped stage did not reach completion."""
    tasks = await ledger.list_tasks_for_run(run_id)
    incomplete = [
        task
        for task in tasks
        if getattr(task, "added_in_revision", 1) == plan_revision
        and getattr(task, "superseded_in_revision", None) is None
        and getattr(task, "status", None) != "completed"
    ]
    if incomplete:
        details = ", ".join(f"{task.id} ({task.status})" for task in incomplete)
        raise RuntimeError(
            f"Final revision stage for run {run_id} did not complete: {details}"
        )


def _task_value(task: Any, field: str) -> str:
    """Read a string field from a task object or mapping.

    Args:
        task: Task as an object or dictionary.
        field: Field name to read.

    Returns:
        The field value when it is a string, otherwise an empty string.
    """
    value = task.get(field, "") if isinstance(task, dict) else getattr(task, field, "")
    return value if isinstance(value, str) else ""


def _task_stage(task: Any) -> str | None:
    """Infer the workflow stage a task belongs to from its ID and metadata.

    Args:
        task: Task object or mapping with ``id``, ``task_type``, ``name``, and
            optional ``assigned_agent``.

    Returns:
        A stage name such as ``"plan"``, ``"research"``, ``"curriculum"``, or
        ``None`` when the task matches no known stage.
    """
    task_id = _task_value(task, "id").lower().replace("-", "_")
    task_type = _task_value(task, "task_type").lower().replace("-", "_")
    metadata = " ".join(
        _task_value(task, field).lower().replace("-", "_")
        for field in ("task_type", "name")
    )
    if "planner" in metadata or "task_plan_" in task_id or "plan" in metadata:
        return "plan"
    if task_type in {"dynamic", "research"}:
        assigned_agent = _task_value(task, "assigned_agent").lower().replace("-", "_")
        if assigned_agent in {"company_research", "technical_research"}:
            return "research"
        if assigned_agent == "job_analysis":
            return "job"
    if (
        "job_analysis" in metadata
        or "job analysis" in metadata
        or "task_job_" in task_id
    ):
        return "job"
    if (
        "company_research" in metadata
        or "technical_research" in metadata
        or "task_company_" in task_id
        or "task_tech_" in task_id
        or "research" in metadata
    ):
        return "research"
    if "synthesis" in metadata or "task_synth_" in task_id:
        return "synthesis"
    if "curriculum" in metadata or "learning_path" in metadata or "task_curriculum_" in task_id:
        return "curriculum"
    if (
        "question" in metadata
        or "task_qgen_" in task_id
        or "task_qval_" in task_id
    ):
        return "questions"
    if (
        "persist" in metadata
        or "finalize" in metadata
        or "task_persist_" in task_id
        or "final_review" in task_id
    ):
        return "final"
    return None


def revision_descendants(mode: str, target_stage: str, tasks: Iterable[Any]) -> set[str]:
    """Return target-stage and downstream task IDs, rejecting unsupported revisions."""
    if mode not in {"static", "dynamic", "hybrid"}:
        raise ValueError(f"Unknown workflow mode '{mode}'.")
    if target_stage not in _DOWNSTREAM:
        raise ValueError(f"Unknown final revision target '{target_stage}'.")
    if target_stage == "plan" and mode != "dynamic":
        raise ValueError(f"Workflow mode '{mode}' has no revisable planner stage.")

    task_list = list(tasks)
    selected_stages = _DOWNSTREAM[target_stage]
    task_ids = {
        task_id
        for task in task_list
        if (task_id := _task_value(task, "id")) and _task_stage(task) in selected_stages
    }
    if not any(_task_stage(task) == target_stage for task in task_list):
        raise ValueError(f"Workflow has no task for revision target '{target_stage}'.")
    return task_ids
