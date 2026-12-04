import asyncio
import uuid
from pathlib import Path

import pytest

from src.contracts.v1 import Artifact, WorkflowRun, WorkflowTask
from src.orchestration.ledger import SurrealLedgerRepository
from src.orchestration.ledger.base import FinalRevisionConflict


@pytest.mark.asyncio
async def test_final_revision_reservation_is_atomic_and_stage_scoped():
    ledger = SurrealLedgerRepository()
    repo_root = Path(__file__).resolve().parents[3]
    migration = repo_root / "infra" / "migrations" / "019_collection_pagination_indexes.surql"
    await ledger.db.execute_query(migration.read_text(encoding="utf-8"))
    run_id = f"run_final_revision_{uuid.uuid4().hex[:8]}"
    workspace_id = f"ws_final_revision_{uuid.uuid4().hex[:8]}"
    await ledger.create_workflow_run(
        WorkflowRun(
            id=run_id,
            workflow_id="interview-preparation-static",
            workflow_name="Final revision reservation test",
            workspace_id=workspace_id,
            user_id="usr_final_revision_test",
            type="static",
            status="running",
        )
    )

    task_ids = {"research": "task_research_r0", "questions": "task_questions_r0"}
    for task_id in task_ids.values():
        await ledger.save_task(
            WorkflowTask(
                id=task_id,
                run_id=run_id,
                task_type="research" if "research" in task_id else "question_generation",
                name=task_id,
                assigned_agent="company-research" if "research" in task_id else "question-generator",
                status="completed",
            )
        )
        await ledger.save_artifact(
            Artifact(
                id=f"art_{uuid.uuid4().hex[:12]}",
                run_id=run_id,
                task_id=task_id,
                type="finding",
                title=f"Output from {task_id}",
                content={"summary": task_id},
                review_status="approved",
            )
        )

    results = await asyncio.gather(
        ledger.reserve_final_revision(
            run_id, target_stage="research", task_ids=[task_ids["research"]]
        ),
        ledger.reserve_final_revision(
            run_id, target_stage="questions", task_ids=[task_ids["questions"]]
        ),
        return_exceptions=True,
    )

    winners = [result for result in results if isinstance(result, int)]
    conflicts = [result for result in results if isinstance(result, FinalRevisionConflict)]
    assert len(winners) == 1, results
    assert len(conflicts) == 1, results

    run = await ledger.get_workflow_run(run_id)
    assert run is not None
    assert run.final_revisions_used == 1
    assert run.plan_revision == winners[0]
    assert run.final_revision_target in task_ids

    marker = await ledger.get_task(run_id, f"task_final_revision_{run_id[:8]}")
    assert marker is not None
    assert marker.output_data["target_stage"] == run.final_revision_target
    assert marker.output_data["plan_revision"] == run.plan_revision

    tasks = {task.id: task for task in await ledger.list_tasks_for_run(run_id)}
    artifacts = await ledger.list_artifacts_for_run(run_id, approved_only=False)
    superseded_task_id = task_ids[run.final_revision_target]
    retained_task_id = next(task_id for task_id in task_ids.values() if task_id != superseded_task_id)
    assert tasks[superseded_task_id].superseded_in_revision == run.plan_revision
    assert tasks[retained_task_id].superseded_in_revision is None
    assert next(a for a in artifacts if a.task_id == superseded_task_id).review_status == "superseded"
    assert next(a for a in artifacts if a.task_id == retained_task_id).review_status == "approved"

    replayed = await ledger.reserve_final_revision(
        run_id,
        target_stage=run.final_revision_target,
        task_ids=[task_ids[run.final_revision_target]],
    )
    assert replayed == run.plan_revision
