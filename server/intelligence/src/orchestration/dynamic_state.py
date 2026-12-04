"""State, limits, and DAG validation for the dynamic workflow."""
import collections
from typing import Annotated, Any

from pydantic import BaseModel, Field

from src.agents.registry import registry
from src.orchestration.common.merges import merge_completed, merge_results
from src.orchestration.id_validator import ID_PATTERN

MAX_PLAN_TASKS = 15
MAX_RESEARCH_TASKS_PER_REVISION = 4
MAX_PLAN_DEPTH = 4
MAX_PLAN_TOOL_CALLS = 240
TASK_ATTEMPTS = 2
PLANNABLE_AGENTS: dict[str, str] = {
    "company-research": "company",
    "job-analysis": "job",
    "technical-research": "tech",
}


class DynamicWorkflowState(BaseModel):
    run_id: str
    workspace_id: str
    user_id: str = ""
    company_name: str
    role_title: str
    company_urls: list[str] = Field(default_factory=list)
    resume_text: str = ""
    resume_upload_id: str | None = None
    resume_filename: str | None = None
    job_description: str = ""
    jd_url: str | None = None
    seniority: str | None = None
    parsed_resume: dict[str, Any] = Field(default_factory=dict)
    jd_evidence_id: str | None = None
    plan_revision: int = 1
    revision_evaluated: bool = False
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    completed_task_ids: Annotated[list[str], merge_completed] = Field(default_factory=list)
    research_results: Annotated[dict[str, Any], merge_results] = Field(default_factory=dict)
    failed_task_ids: Annotated[list[str], merge_completed] = Field(default_factory=list)
    missing_research: Annotated[dict[str, str], merge_results] = Field(default_factory=dict)
    final_revision: int = 0
    revision_target: str | None = None
    revision_recovery_strategy: str | None = None
    revision_plan_revision: int = 1
    final_review_complete: bool = False


def validate_plan_dag(tasks: list[dict[str, Any]]) -> None:
    """Validate a dynamic plan's size, ids, agents, dependencies, and budgets.

    Checks the task cap, unique/injection-safe ids, known plannable agents,
    duplicate or missing dependencies, acyclicity, maximum depth, required
    job-analysis tasks, research-task caps, and the aggregate tool-call
    budget before the plan is dispatched.

    Args:
        tasks: Planned task dictionaries, each with ``id``,
            ``assigned_agent``, ``dependencies``, ``required``, and ``name``.

    Raises:
        ValueError: Describing the first violated constraint.
    """
    if len(tasks) > MAX_PLAN_TASKS:
        raise ValueError(f"Dynamic plan exceeds maximum task count of {MAX_PLAN_TASKS}.")

    task_ids: set[str] = set()
    graph: dict[str, list[str]] = collections.defaultdict(list)
    in_degree: dict[str, int] = collections.defaultdict(int)

    for t in tasks:
        tid = t["id"]
        if tid in task_ids:
            raise ValueError(f"Duplicate task ID '{tid}' in plan.")
        task_ids.add(tid)
        if not ID_PATTERN.match(tid):
            raise ValueError(f"Task ID '{tid}' must match ^[A-Za-z0-9_\\-]+$.")

        agent_id = t["assigned_agent"]
        try:
            registry.get(agent_id)
        except KeyError:
            raise ValueError(f"Unknown agent '{agent_id}' in planned task '{tid}'.")

    for t in tasks:
        tid = t["id"]
        deps = t.get("dependencies", [])
        if len(set(deps)) != len(deps):
            raise ValueError(f"Task '{tid}' lists a dependency more than once.")
        for d in deps:
            if d not in task_ids:
                raise ValueError(f"Task '{tid}' references nonexistent dependency '{d}'.")
            graph[d].append(tid)
            in_degree[tid] += 1

    queue = [t["id"] for t in tasks if in_degree[t["id"]] == 0]
    depth_map = {tid: 1 for tid in queue}
    visited = 0

    while queue:
        curr = queue.pop(0)
        visited += 1
        curr_depth = depth_map[curr]
        if curr_depth > MAX_PLAN_DEPTH:
            raise ValueError(
                f"Plan exceeds maximum depth of {MAX_PLAN_DEPTH} (task '{curr}' has depth {curr_depth})."
            )
        for neighbor in graph[curr]:
            in_degree[neighbor] -= 1
            depth_map[neighbor] = max(depth_map.get(neighbor, 1), curr_depth + 1)
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if visited != len(tasks):
        raise ValueError("Cycle detected in planned task DAG.")

    for t in tasks:
        if t["assigned_agent"] not in PLANNABLE_AGENTS:
            raise ValueError(
                f"Agent '{t['assigned_agent']}' in task '{t['id']}' is not permitted in dynamic plans. "
                f"Plannable agents: {sorted(PLANNABLE_AGENTS)}. Synthesis, curriculum and questions run after the plan."
            )
        if not str(t.get("name", "")).strip():
            raise ValueError(f"Task '{t['id']}' has an empty name.")
        if t["assigned_agent"] == "job-analysis" and not t["required"]:
            raise ValueError(f"Task '{t['id']}' runs job-analysis and must be required.")

    research = [
        t for t in tasks if t["assigned_agent"] in ("company-research", "technical-research")
    ]
    if len(research) > MAX_RESEARCH_TASKS_PER_REVISION:
        raise ValueError(
            f"Plan proposes {len(research)} research tasks; maximum permitted per revision is {MAX_RESEARCH_TASKS_PER_REVISION}."
        )
    if research and not any(t["required"] for t in research):
        raise ValueError(
            "At least one company-research or technical-research task must be required."
        )
    planned_tool_calls = sum(registry.get(t["assigned_agent"]).tool_calls_budget for t in tasks)
    if planned_tool_calls > MAX_PLAN_TOOL_CALLS:
        raise ValueError(
            f"Plan requests {planned_tool_calls} tool calls across tasks; the dynamic budget is {MAX_PLAN_TOOL_CALLS}."
        )

