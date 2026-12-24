import logging

from src.contracts.v1 import (
    AgentExecution,
    AgentExecutionsPageResponse,
    ArtifactsPageResponse,
    DelegationGraphResponse,
    DelegationsPageResponse,
    EventsHistoryPageResponse,
    LogsPageResponse,
    RunsPageResponse,
    TaskGraphResponse,
    ToolInvocationsPageResponse,
    ToolOutputResponse,
    WorkflowRun,
    WorkflowTask,
)
from src.orchestration.shared import get_ledger

logger = logging.getLogger("mensetsu.orchestration.service")


class WorkflowQueriesMixin:
    @staticmethod
    async def list_runs(
        run_ids: list[str] | None = None,
        workspace_id: str | None = None,
        status: str | None = None,
        run_type: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> RunsPageResponse:
        """List runs by explicit ids or through filtered pagination.

        Args:
            run_ids: Optional explicit ids to fetch; when provided, at most 100
                and the other filters are ignored.
            workspace_id: Optional workspace filter.
            status: Optional status filter.
            run_type: Optional run type filter.
            limit: Maximum number of runs in a paginated page.
            cursor: Pagination cursor for the filtered listing.

        Returns:
            A page of runs; ``next_cursor`` is always None for explicit ids.

        Raises:
            ValueError: If more than 100 explicit ``run_ids`` are supplied.
        """
        active_ledger = get_ledger()
        if run_ids:
            if len(run_ids) > 100:
                raise ValueError("Maximum 100 run_ids allowed.")
            runs = []
            for r_id in run_ids:
                run = await active_ledger.get_workflow_run(r_id)
                if run:
                    runs.append(run)
            return RunsPageResponse(items=runs, next_cursor=None)

        return await active_ledger.list_workflow_runs(
            workspace_id=workspace_id,
            status=status,
            run_type=run_type,
            limit=limit,
            cursor=cursor,
        )

    @staticmethod
    async def get_run(run_id: str) -> WorkflowRun | None:
        """Fetch a workflow run by id.

        Args:
            run_id: Id of the run to fetch.

        Returns:
            The run, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_workflow_run(run_id)

    @staticmethod
    async def get_task(run_id: str, task_id: str) -> WorkflowTask | None:
        """Fetch a single task within a run.

        Args:
            run_id: Id of the run owning the task.
            task_id: Id of the task to fetch.

        Returns:
            The task, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_task(run_id, task_id)

    @staticmethod
    async def list_agents(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> AgentExecutionsPageResponse:
        """Return one page of agent executions for a run.

        Args:
            run_id: Id of the run to list executions for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of agent executions.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_agent_executions_page(run_id, cursor, limit)

    @staticmethod
    async def get_agent(run_id: str, execution_id: str) -> AgentExecution | None:
        """Fetch a single agent execution within a run.

        Args:
            run_id: Id of the run owning the execution.
            execution_id: Id of the execution to fetch.

        Returns:
            The execution, or None when it does not exist.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_agent_execution(run_id, execution_id)

    @staticmethod
    async def list_agent_tools(
        run_id: str,
        execution_id: str,
        cursor: str | None = None,
        limit: int = 50,
    ) -> ToolInvocationsPageResponse:
        """Return one page of tool invocations for an agent execution.

        Args:
            run_id: Id of the run owning the execution.
            execution_id: Execution whose tool calls are listed.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of tool invocations.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_tools_for_execution(
            execution_id=execution_id, cursor=cursor, limit=limit
        )

    @staticmethod
    async def get_tool_output(
        run_id: str,
        tool_invocation_id: str,
        offset: int = 0,
        limit: int = 1000,
    ) -> ToolOutputResponse | None:
        """Return a UTF-8-safe byte slice of a tool invocation's output.

        Boundaries are advanced past continuation bytes so the returned chunk
        never splits a multi-byte character; offsets are clamped to the stored
        byte length.

        Args:
            run_id: Id of the run owning the invocation.
            tool_invocation_id: Tool invocation whose output is read.
            offset: Byte offset to start from; negative values clamp to 0.
            limit: Maximum bytes to return; values below 1 clamp to 1.

        Returns:
            The output slice with its byte offsets and ``has_more`` flag, or
            None when the invocation does not exist.
        """
        active_ledger = get_ledger()
        tool = await active_ledger.get_tool_invocation(run_id, tool_invocation_id)
        if not tool:
            return None
        summary = tool.output_summary or ""
        encoded_summary = summary.encode("utf-8")
        total_bytes = len(encoded_summary)
        start = min(max(offset, 0), total_bytes)
        while start < total_bytes and encoded_summary[start] & 0xC0 == 0x80:
            start += 1

        effective_limit = max(limit, 1)
        end = min(start + effective_limit, total_bytes)
        while end < total_bytes and encoded_summary[end] & 0xC0 == 0x80:
            end += 1

        chunk = encoded_summary[start:end].decode("utf-8")
        return ToolOutputResponse(
            tool_invocation_id=tool_invocation_id,
            offset=start,
            limit=effective_limit,
            total_bytes=total_bytes,
            has_more=end < total_bytes,
            content=chunk,
        )

    @staticmethod
    async def list_delegations(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> DelegationsPageResponse:
        """Return one page of delegations for a run.

        Args:
            run_id: Id of the run to list delegations for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of delegations.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_delegations_page(run_id, cursor, limit)

    @staticmethod
    async def list_artifacts(
        run_id: str, cursor: str | None = None, limit: int = 50
    ) -> ArtifactsPageResponse:
        """Return one page of approved artifacts for a run.

        Args:
            run_id: Id of the run to list artifacts for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of items in the page.

        Returns:
            The requested page of artifacts.
        """
        active_ledger = get_ledger()
        return await active_ledger.list_artifacts_page(run_id, cursor, limit)

    @staticmethod
    async def get_logs(
        run_id: str,
        cursor: str | None = None,
        limit: int = 100,
        severity: str | None = None,
        task_id: str | None = None,
        execution_id: str | None = None,
    ) -> LogsPageResponse:
        """Return one filtered page of execution logs for a run.

        Args:
            run_id: Id of the run to list logs for.
            cursor: Cursor from the previous page, or None.
            limit: Maximum number of entries in the page.
            severity: Optional severity filter.
            task_id: Optional task id filter.
            execution_id: Optional execution id filter.

        Returns:
            The requested page of log entries.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_logs_page(
            run_id=run_id,
            cursor=cursor,
            limit=limit,
            severity=severity,
            task_id=task_id,
            execution_id=execution_id,
        )

    @staticmethod
    async def get_task_graph(run_id: str) -> TaskGraphResponse:
        """Return the task dependency graph for a run.

        Args:
            run_id: Id of the run to project.

        Returns:
            Task nodes and dependency edges.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_task_graph(run_id)

    @staticmethod
    async def get_delegation_graph(run_id: str) -> DelegationGraphResponse:
        """Return the agent delegation graph for a run.

        Args:
            run_id: Id of the run to project.

        Returns:
            Agent nodes and delegation edges.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_delegation_graph(run_id)

    @staticmethod
    async def get_events_history(
        run_id: str,
        after_seq: int = 0,
        limit: int = 50,
    ) -> EventsHistoryPageResponse:
        """Return event history for a run after a sequence number.

        Args:
            run_id: Id of the run to read history for.
            after_seq: Return events with a strictly greater sequence.
            limit: Maximum number of events to return.

        Returns:
            The history page and the run's current last sequence.
        """
        active_ledger = get_ledger()
        return await active_ledger.get_events_history(
            run_id=run_id, after_seq=after_seq, limit=limit
        )
