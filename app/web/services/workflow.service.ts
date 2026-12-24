import type { Schemas } from '@mensetsu/contracts'
import type {
  WorkflowRun,
  AgentExecution,
  Delegation,
  Artifact,
  TaskGraphResponse,
  DelegationGraphResponse,
  RunsPageResponse,
  LogsPageResponse,
  EventsHistoryPageResponse,
  ToolInvocationsPageResponse,
  ToolOutputResponse,
} from '~/models/generated/workflows.v1'

type AgentExecutionsPageResponse = Schemas['AgentExecutionsPageResponse']
type DelegationsPageResponse = Schemas['DelegationsPageResponse']
type ArtifactsPageResponse = Schemas['ArtifactsPageResponse']
import {
  parseWorkflowRunResponse,
  parseRunsPageResponse,
  parseTaskGraphResponse,
  parseDelegationGraphResponse,
  parseEventsHistoryResponse,
  parseLogsPageResponse,
  parseToolInvocationsPageResponse,
  parseToolOutputResponse,
} from '~/features/workflows/api/contract'
import { useApiClient } from '~/services/api.client'

export interface CreateWorkflowRunPayload {
  workflow_id: string
  workspace_id: string
}

/**
 * Provides the workflow-run read/write API surface, validating every response
 * through the generated contract parsers.
 *
 * @returns Handlers for runs, graphs, logs, event history, agents, tools,
 * delegations, artifacts, and cancellation.
 */
export const useWorkflowService = () => {
  const { request } = useApiClient()

  /**
   * Drains a cursor-paginated endpoint into a single array.
   *
   * Keeps requesting until the response has no `next_cursor`, so callers get
   * every item at the cost of multiple sequential requests.
   *
   * @template T Item type returned by each page.
   * @param loadPage Fetches one page for the given cursor; pass `null` for the
   * first page.
   * @returns All items concatenated in page order.
   */
  const collectPages = async <T>(
    loadPage: (
      cursor: string | null
    ) => Promise<{ items: T[]; next_cursor?: string | null }>
  ): Promise<T[]> => {
    const items: T[] = []
    let cursor: string | null = null
    do {
      const page = await loadPage(cursor)
      items.push(...page.items)
      cursor = page.next_cursor ?? null
    } while (cursor)
    return items
  }

  /**
   * Lists workflow runs, optionally filtered by workspace, status, or type.
   *
   * @param params Optional filters and cursor/limit for one page.
   * @returns A validated page of runs.
   */
  const listWorkflowRuns = async (params?: {
    workspace_id?: string
    status?: string
    type?: string
    cursor?: string
    limit?: number
  }): Promise<RunsPageResponse> => {
    const raw = await request<unknown>('/api/v1/workflows/runs', {
      method: 'GET',
      query: params,
    })
    return parseRunsPageResponse(raw)
  }

  /**
   * Starts a new workflow run for a workflow/workspace pair.
   *
   * @param payload Workflow definition id and owning workspace id.
   * @returns The newly created, validated run.
   */
  const createWorkflowRun = async (
    payload: CreateWorkflowRunPayload
  ): Promise<WorkflowRun> => {
    const raw = await request<unknown>('/api/v1/workflows/runs', {
      method: 'POST',
      body: payload,
    })
    return parseWorkflowRunResponse(raw)
  }

  /**
   * Fetches a single workflow run by id.
   *
   * @param runId Run identifier; URL-encoded before use.
   * @returns The validated run.
   */
  const getWorkflowRun = async (runId: string): Promise<WorkflowRun> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}`, {
      method: 'GET',
    })
    return parseWorkflowRunResponse(raw)
  }

  /**
   * Fetches the task graph (nodes and edges) for a run.
   *
   * @param runId Run identifier.
   * @returns Validated task-graph nodes/edges.
   */
  const getWorkflowTaskGraph = async (runId: string): Promise<TaskGraphResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/graph`, {
      method: 'GET',
    })
    return parseTaskGraphResponse(raw)
  }

  /**
   * Fetches the delegation graph (nodes and edges) for a run.
   *
   * @param runId Run identifier.
   * @returns Validated delegation-graph nodes/edges.
   */
  const getWorkflowDelegationGraph = async (runId: string): Promise<DelegationGraphResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/delegations/graph`, {
      method: 'GET',
    })
    return parseDelegationGraphResponse(raw)
  }

  /**
   * Fetches one page of execution logs for a run.
   *
   * @param runId Run identifier.
   * @param params Optional severity/task/execution filters plus cursor and
   * limit.
   * @returns A validated page of log entries with its next cursor.
   */
  const getWorkflowLogs = async (
    runId: string,
    params?: {
      cursor?: string
      limit?: number
      severity?: string
      task_id?: string
      execution_id?: string
    }
  ): Promise<LogsPageResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/logs`, {
      method: 'GET',
      query: params,
    })
    return parseLogsPageResponse(raw)
  }

  /**
   * Fetches recorded workflow events after a sequence number for replay.
   *
   * @param runId Run identifier.
   * @param params Optional `after_seq` (exclusive lower bound) and page limit.
   * @returns A validated page of ordered events.
   */
  const getEventsHistory = async (
    runId: string,
    params?: {
      after_seq?: number
      limit?: number
    }
  ): Promise<EventsHistoryPageResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/events/history`, {
      method: 'GET',
      query: params,
    })
    return parseEventsHistoryResponse(raw)
  }

  /**
   * Fetches one page of tool invocations for an agent execution.
   *
   * @param runId Run identifier.
   * @param executionId Agent execution identifier.
   * @param params Optional cursor and limit.
   * @returns A validated page of tool invocations.
   */
  const getAgentTools = async (
    runId: string,
    executionId: string,
    params?: {
      cursor?: string
      limit?: number
    }
  ): Promise<ToolInvocationsPageResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/agents/${encodeURIComponent(executionId)}/tools`, {
      method: 'GET',
      query: params,
    })
    return parseToolInvocationsPageResponse(raw)
  }

  /**
   * Fetches a byte range of captured output for a tool invocation.
   *
   * @param runId Run identifier.
   * @param toolInvocationId Tool invocation whose output is requested.
   * @param params Optional byte `offset` and maximum byte `limit`.
   * @returns The validated output chunk and its metadata.
   */
  const getToolOutput = async (
    runId: string,
    toolInvocationId: string,
    params?: {
      offset?: number
      limit?: number
    }
  ): Promise<ToolOutputResponse> => {
    const raw = await request<unknown>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/tools/${encodeURIComponent(toolInvocationId)}/output`, {
      method: 'GET',
      query: params,
    })
    return parseToolOutputResponse(raw)
  }

  /**
   * Fetches every delegation for a run, draining all cursor pages.
   *
   * @param runId Run identifier.
   * @returns Complete delegation list in page order.
   */
  const getWorkflowDelegations = async (runId: string): Promise<Delegation[]> => {
    const endpoint = `/api/v1/workflows/runs/${encodeURIComponent(runId)}/delegations`
    return collectPages<Delegation>((cursor) =>
      request<DelegationsPageResponse>(endpoint, {
        method: 'GET',
        query: { limit: 100, cursor: cursor ?? undefined },
      })
    )
  }

  /**
   * Fetches every agent execution for a run, draining all cursor pages.
   *
   * @param runId Run identifier.
   * @returns Complete agent-execution list in page order.
   */
  const getWorkflowAgents = async (runId: string): Promise<AgentExecution[]> => {
    const endpoint = `/api/v1/workflows/runs/${encodeURIComponent(runId)}/agents`
    return collectPages<AgentExecution>((cursor) =>
      request<AgentExecutionsPageResponse>(endpoint, {
        method: 'GET',
        query: { limit: 100, cursor: cursor ?? undefined },
      })
    )
  }

  /**
   * Fetches a single agent execution by id.
   *
   * @param runId Run identifier.
   * @param executionId Agent execution identifier.
   * @returns The agent execution record.
   */
  const getAgentExecution = async (runId: string, executionId: string): Promise<AgentExecution> => {
    return await request<AgentExecution>(`/api/v1/workflows/runs/${encodeURIComponent(runId)}/agents/${encodeURIComponent(executionId)}`, {
      method: 'GET',
    })
  }

  /**
   * Fetches every artifact for a run, draining all cursor pages and normalizing
   * evidence `retrieved_at` to `undefined` when absent.
   *
   * @param runId Run identifier.
   * @returns Complete artifact list in page order.
   */
  const getWorkflowArtifacts = async (runId: string): Promise<Artifact[]> => {
    const endpoint = `/api/v1/workflows/runs/${encodeURIComponent(runId)}/artifacts`
    const artifacts = await collectPages<Schemas['Artifact']>((cursor) =>
      request<ArtifactsPageResponse>(endpoint, {
        method: 'GET',
        query: { limit: 100, cursor: cursor ?? undefined },
      })
    )
    return artifacts.map((artifact): Artifact => ({
      ...artifact,
      evidence: artifact.evidence
        ? {
            ...artifact.evidence,
            retrieved_at: artifact.evidence.retrieved_at ?? undefined,
          }
        : artifact.evidence,
    }))
  }

  /**
   * Requests cancellation of a running workflow.
   *
   * @param runId Run identifier.
   * @returns The validated run state after the cancellation request.
   */
  const cancelWorkflowRun = async (
    runId: string
  ): Promise<WorkflowRun> => {
    const raw = await request<unknown>(
      `/api/v1/workflows/runs/${encodeURIComponent(runId)}/cancel`,
      {
        method: 'POST',
      }
    )
    return parseWorkflowRunResponse(raw)
  }

  /**
   * Permanently deletes a workflow run and its associated records.
   *
   * @param runId Run identifier.
   */
  const deleteWorkflowRun = async (runId: string): Promise<void> => {
    await request<unknown>(
      `/api/v1/workflows/runs/${encodeURIComponent(runId)}`,
      {
        method: 'DELETE',
      }
    )
  }

  return {
    listWorkflowRuns,
    createWorkflowRun,
    getWorkflowRun,
    getWorkflowTaskGraph,
    getWorkflowDelegationGraph,
    getWorkflowLogs,
    getEventsHistory,
    getAgentTools,
    getToolOutput,
    getWorkflowDelegations,
    getWorkflowAgents,
    getAgentExecution,
    getWorkflowArtifacts,
    cancelWorkflowRun,
    deleteWorkflowRun,
  }
}
