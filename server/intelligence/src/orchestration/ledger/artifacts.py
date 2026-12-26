"""Artifact persistence and graph projections."""

from typing import Any, cast

from src.contracts.v1 import (
    Artifact,
    ArtifactReviewStatus,
    ArtifactsPageResponse,
    DelegationGraphEdge,
    DelegationGraphEdgeData,
    DelegationGraphNode,
    DelegationGraphNodeData,
    DelegationGraphResponse,
    TaskGraphEdge,
    TaskGraphNode,
    TaskGraphNodeData,
    TaskGraphResponse,
)
from src.orchestration.id_validator import validate_id

from .base import LedgerHostStub


class ArtifactMixin(LedgerHostStub):
    async def save_artifact(self, artifact: Artifact) -> None:
        """Upsert an artifact record for the given run.

        Optional fields (``surreal_record_id``, ``evidence``) are only written
        when present on the payload, so an upsert without them preserves the
        previously stored values.

        Args:
            artifact: Artifact to persist; its id and run_id must be valid
                identifiers or validation raises.

        Raises:
            ValueError: If ``artifact.id`` or ``artifact.run_id`` is not a
                valid identifier.
        """
        clean_id = validate_id(artifact.id, "artifact_id")
        clean_run_id = validate_id(artifact.run_id, "run_id")
        query = """
        UPSERT type::record('artifact', $art_id) SET
            run_id = type::record('workflow_run', $run_id),
            task_id = $task_id,
            agent_execution_id = $agent_execution_id,
            type = $type,
            title = $title,
            version = $version,
            evidence_ids = $evidence_ids,
            source_links = $source_links,
            content = $content,
            review_status = $review_status,
            created_at = time::now();
        """
        vars_payload = {
            "art_id": clean_id,
            "run_id": clean_run_id,
            "task_id": artifact.task_id or "",
            "agent_execution_id": artifact.agent_execution_id or "",
            "type": artifact.type,
            "title": artifact.title,
            "version": artifact.version,
            "evidence_ids": artifact.evidence_ids,
            "source_links": [sl.model_dump() for sl in artifact.source_links],
            "content": artifact.content
            if isinstance(artifact.content, dict)
            else {"text": artifact.content},
            "review_status": artifact.review_status,
        }
        if artifact.surreal_record_id:
            query = query.replace(
                "created_at = time::now();",
                "surreal_record_id = $surreal_record_id, created_at = time::now();",
            )
            vars_payload["surreal_record_id"] = artifact.surreal_record_id
        if artifact.evidence:
            query = query.replace(
                "created_at = time::now();", "evidence = $evidence, created_at = time::now();"
            )
            vars_payload["evidence"] = artifact.evidence.model_dump()
        await self.db.execute_query(query, vars=vars_payload)

    async def set_artifact_review_status(
        self, artifact_id: str, review_status: ArtifactReviewStatus
    ) -> None:
        """Update the review status of an existing artifact.

        Args:
            artifact_id: Id of the artifact to update.
            review_status: One of ``pending``, ``approved``, ``rejected``, or
                ``superseded``.

        Raises:
            ValueError: If ``review_status`` is not a supported status or the
                artifact id is invalid.
        """
        if review_status not in {"pending", "approved", "rejected", "superseded"}:
            raise ValueError(f"Invalid artifact review status '{review_status}'.")
        clean_id = validate_id(artifact_id, "artifact_id")
        await self.db.execute_query(
            "UPDATE type::record('artifact', $art_id) SET review_status = $review_status;",
            vars={"art_id": clean_id, "review_status": review_status},
        )

    async def list_artifacts_for_run(
        self, run_id: str, *, approved_only: bool = True
    ) -> list[Artifact]:
        """Return all artifacts for a run, optionally approved only.

        Args:
            run_id: Id of the workflow run to query.
            approved_only: When True (the default), only artifacts whose review
                status is ``approved`` are returned.

        Returns:
            Artifacts in query order; an empty list when none match.
        """
        clean_run_id = validate_id(run_id, "run_id")
        status_filter = " AND review_status = 'approved'" if approved_only else ""
        query = (
            "SELECT * FROM artifact WHERE run_id = type::record('workflow_run', $run_id)"
            f"{status_filter};"
        )
        res = await self.db.execute_query(query, vars={"run_id": clean_run_id})
        items = []
        if isinstance(res, list) and res:
            for item in res:
                if isinstance(item, dict) and item.get("result"):
                    for r in item["result"]:
                        row = dict(r)
                        row["id"] = row.get("id", "").replace("artifact:", "")
                        if "run_id" in row and isinstance(row["run_id"], str):
                            row["run_id"] = row["run_id"].replace("workflow_run:", "")
                        items.append(Artifact.model_validate(row))
        return items

    async def list_artifacts_page(
        self, run_id: str, cursor: str | None, limit: int
    ) -> ArtifactsPageResponse:
        """Return one cursor-paginated page of approved artifacts for a run.

        Pages are ordered by ``created_at`` and id descending. The cursor is
        the id of the last item from the previous page.

        Args:
            run_id: Id of the workflow run to query.
            cursor: Id of the last artifact of the previous page, or None for
                the first page.
            limit: Maximum number of items; must be between 1 and 100.

        Returns:
            A page whose ``next_cursor`` is set only when more items exist.

        Raises:
            ValueError: If ``limit`` is out of range or ``cursor`` does not
                identify an approved artifact in the run.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Artifact page limit must be between 1 and 100.")
        clean_run_id = validate_id(run_id, "run_id")
        clean_cursor = validate_id(cursor, "artifact cursor") if cursor else None
        fetch_limit = limit + 1
        if clean_cursor:
            cursor_result = await self.db.execute_query(
                """
                SELECT id FROM ONLY type::record('artifact', $cursor)
                WHERE run_id = type::record('workflow_run', $run_id)
                  AND review_status = 'approved';
                """,
                vars={"cursor": clean_cursor, "run_id": clean_run_id},
            )
            cursor_rows = cursor_result[-1].get("result") if cursor_result else None
            if not cursor_rows:
                raise ValueError("Invalid artifact cursor.")
        query = """
            LET $cur = IF !$cursor { NONE } ELSE {
                (SELECT id, created_at FROM ONLY type::record('artifact', $cursor)
                 WHERE run_id = type::record('workflow_run', $run_id)
                   AND review_status = 'approved')
            };
            SELECT * FROM artifact
            WHERE run_id = type::record('workflow_run', $run_id)
              AND review_status = 'approved'
              AND ($cur = NONE OR created_at < $cur.created_at OR
                   (created_at = $cur.created_at AND id < $cur.id))
            ORDER BY created_at DESC, id DESC
            LIMIT $fetch_limit;
        """
        res = await self.db.execute_query(
            query,
            vars={
                "run_id": clean_run_id,
                "cursor": clean_cursor,
                "fetch_limit": fetch_limit,
            },
        )
        rows = (res[-1].get("result") or []) if isinstance(res, list) and res else []
        has_more = len(rows) > limit
        items = []
        for raw in rows[:limit]:
            row = dict(raw)
            row["id"] = row.get("id", "").replace("artifact:", "")
            if isinstance(row.get("run_id"), str):
                row["run_id"] = row["run_id"].replace("workflow_run:", "")
            items.append(Artifact.model_validate(row))
        return ArtifactsPageResponse(
            items=items,
            next_cursor=items[-1].id if has_more and items else None,
        )

    async def get_task_graph(self, run_id: str) -> TaskGraphResponse:
        """Project the run's tasks and their dependencies into a graph.

        Each task becomes a node; every dependency of a task becomes a directed
        ``dependency`` edge from the prerequisite task to the dependent one.

        Args:
            run_id: Id of the workflow run to project.

        Returns:
            Nodes keyed by task id plus dependency edges; empty when the run
            has no tasks.
        """
        tasks = await self.list_tasks_for_run(run_id)
        nodes: list[TaskGraphNode] = []
        edges: list[TaskGraphEdge] = []

        for t in tasks:
            node = TaskGraphNode(
                id=t.id,
                label=t.name,
                data=TaskGraphNodeData(
                    status=t.status,
                    assigned_agent=t.assigned_agent,
                    attempt=t.attempt,
                    task_type=t.task_type,
                    required=t.required,
                    added_in_revision=t.added_in_revision,
                    superseded_in_revision=t.superseded_in_revision,
                    execution_ids=t.execution_ids,
                    group=t.task_type,
                ),
            )
            nodes.append(node)
            for dep in t.dependencies:
                edges.append(
                    TaskGraphEdge(
                        id=f"edge_{dep}_to_{t.id}",
                        source=dep,
                        target=t.id,
                        kind="dependency",
                    )
                )

        return TaskGraphResponse(nodes=nodes, edges=edges)

    async def get_delegation_graph(self, run_id: str) -> DelegationGraphResponse:
        """Project the run's delegations into an agent/edge graph.

        Execution ids are deduplicated into agent nodes, and each delegation
        becomes a directed ``delegation`` edge carrying its metadata.

        Args:
            run_id: Id of the workflow run to project.

        Returns:
            Deduplicated agent nodes and delegation edges; empty when the run
            has no delegations.
        """
        delegations = await self.list_delegations_for_run(run_id)
        nodes: list[DelegationGraphNode] = []
        edges: list[DelegationGraphEdge] = []
        seen_agents: set[str] = set()

        for d in delegations:
            if d.parent_execution_id not in seen_agents:
                seen_agents.add(d.parent_execution_id)
                nodes.append(
                    DelegationGraphNode(
                        id=d.parent_execution_id,
                        label=d.parent_agent_id,
                        data=DelegationGraphNodeData(
                            status="completed",
                            task_id=d.delegation_task_id,
                            agent_id=d.parent_agent_id,
                        ),
                    )
                )
            if d.child_execution_id not in seen_agents:
                seen_agents.add(d.child_execution_id)
                nodes.append(
                    DelegationGraphNode(
                        id=d.child_execution_id,
                        label=d.child_agent_id,
                        data=DelegationGraphNodeData(
                            status=d.status
                            if d.status
                            in ("pending", "running", "completed", "failed", "cancelled")
                            else "completed",
                            task_id=d.delegation_task_id,
                            agent_id=d.child_agent_id,
                        ),
                    )
                )

            edges.append(
                DelegationGraphEdge(
                    id=f"del_edge_{d.id}",
                    source=d.parent_execution_id,
                    target=d.child_execution_id,
                    kind="delegation",
                    data=DelegationGraphEdgeData(
                        delegation_id=d.id,
                        objective=d.objective,
                        status=cast(Any, d.status),
                        created_at=d.created_at,
                        parent_agent_id=d.parent_agent_id,
                        child_agent_id=d.child_agent_id,
                    ),
                )
            )
        return DelegationGraphResponse(nodes=nodes, edges=edges)
