"""Final-revision task preparation and routing for the hybrid workflow."""
from typing import Any

from langgraph.types import Send

from src.contracts.v1 import WorkflowTask
from src.orchestration.final_revision import STAGE_AGENTS, revision_task_id
from src.orchestration.hybrid_support import HybridWorkflowState, check_lease


def build_hybrid_revision_nodes(ledger):
    """Build nodes that prepare and route a bounded final revision.

    Args:
        ledger: Durable ledger used to check existing revision tasks.

    Returns:
        Mapping with ``prepare_final_revision_node`` and
        ``route_after_final_revision``.
    """

    async def prepare_final_revision_node(state: HybridWorkflowState) -> dict[str, Any]:
        """Reset downstream state and enqueue the tasks targeted by a revision.

        Validates the requested revision target, reuses any already-created
        revision task ids, creates missing stage tasks for research targets,
        and clears the artifacts that will be regenerated. Non-research
        targets clear only their dependent outputs.

        Args:
            state: Hybrid workflow state carrying the revision target.

        Returns:
            Partial state updates (``revision_target``, new ``tasks``, and
            cleared downstream artifacts).

        Raises:
            RuntimeError: If the revision target is missing or unsupported.
        """
        check_lease()
        target = state.revision_target
        revision = state.final_revision
        if not target or target not in {
            "research",
            "job",
            "synthesis",
            "curriculum",
            "questions",
        }:
            raise RuntimeError(
                f"Run {state.run_id} requested an unavailable final revision target "
                f"'{target}' for the hybrid workflow."
            )
        updates: dict[str, Any] = {"revision_target": target}
        agents = STAGE_AGENTS.get(target)
        if agents:
            existing_ids = {task["id"] for task in state.tasks}
            target_ids = {
                task["id"]
                for task in state.tasks
                if (task.get("assigned_agent") or task.get("agent")) in agents
            }
            planned: list[dict[str, Any]] = []
            for task in state.tasks:
                if task["id"] not in target_ids:
                    continue
                scoped_id = revision_task_id(task["id"], revision)
                if scoped_id in existing_ids:
                    continue
                planned.append(
                    {
                        **task,
                        "id": scoped_id,
                        "dependencies": [
                            revision_task_id(dependency, revision)
                            for dependency in task.get("dependencies", [])
                            if dependency in target_ids
                        ],
                        "required": True,
                        "assigned_agent": task.get("assigned_agent") or task.get("agent"),
                    }
                )
            if not planned:
                raise RuntimeError(
                    f"Run {state.run_id} has no planned tasks for revision target '{target}'."
                )
            for item in planned:
                await ledger.save_task(
                    WorkflowTask(
                        id=item["id"],
                        run_id=state.run_id,
                        task_type="research",
                        name=item["name"],
                        assigned_agent=item["assigned_agent"],
                        dependencies=item["dependencies"],
                        required=True,
                        added_in_revision=state.revision_plan_revision,
                        status="pending",
                    )
                )
            updates["tasks"] = [*state.tasks, *planned]
            if target == "research":
                updates["missing_research"] = {"company": None, "tech": None}
                updates["research_results"] = {"company": None, "tech": None}
            else:
                updates["missing_research"] = {"job": None}
                updates["research_results"] = {"job": None}
            return updates
        if target == "synthesis":
            updates.update({"match_analysis": {}, "curriculum": {}, "questions": []})
        elif target == "curriculum":
            updates.update({"curriculum": {}, "questions": []})
        else:
            updates.update({"questions": []})
        return updates

    def route_after_final_revision(state: HybridWorkflowState):
        """Choose the next node after a revision's tasks have run.

        Args:
            state: Hybrid workflow state after revision preparation/execution.

        Returns:
            A list of ``Send`` objects when newly ready research tasks exist,
            otherwise the fixed next node for the revision target
            (``execute_dynamic_task``, ``synthesize``, ``curriculum``, or
            ``interview``).
        """
        ready = [
            task
            for task in state.tasks
            if task["id"] not in state.completed_task_ids
            and task["id"] not in state.failed_task_ids
            and all(dep in state.completed_task_ids for dep in task.get("dependencies", []))
        ]
        if ready:
            return [
                Send(
                    "execute_dynamic_task",
                    {
                        "task_info": task,
                        "run_id": state.run_id,
                        "workspace_id": state.workspace_id,
                        "company_name": state.company_name,
                        "role_title": state.role_title,
                        "company_urls": state.company_urls,
                        "parsed_resume": state.parsed_resume,
                        "job_description": state.job_description,
                        "user_prompt": state.user_prompt,
                        "revision_recovery_strategy": state.revision_recovery_strategy,
                        "added_in_revision": state.revision_plan_revision,
                    },
                )
                for task in ready
            ]
        target = state.revision_target or "synthesis"
        return {
            "synthesis": "synthesize",
            "curriculum": "curriculum",
            "questions": "interview",
        }[target]

    return {
        "prepare_final_revision_node": prepare_final_revision_node,
        "route_after_final_revision": route_after_final_revision,
    }
