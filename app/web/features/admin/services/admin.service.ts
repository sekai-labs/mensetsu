import { useApiClient } from '~/services/api.client'
import type {
  AdminPipelineListResponse,
  AdminPipelineDetail,
  AdminPipelineLog,
  AdminPipelineLogsDto,
  AdminPipelineLogsResponse,
} from '../models/admin.model'

/**
 * Runtime type guard for pipeline log entries received from the admin API.
 *
 * @param value Arbitrary decoded JSON value.
 * @returns True when the value has string `step`/`level`/`message`/`timestamp`
 *   and an optional object (non-array) `details` field.
 */
const isAdminPipelineLog = (value: unknown): value is AdminPipelineLog => {
  if (!value || typeof value !== 'object') return false
  const log = value as Record<string, unknown>
  return typeof log.step === 'string'
    && typeof log.level === 'string'
    && typeof log.message === 'string'
    && typeof log.timestamp === 'string'
    && (log.details === undefined || log.details === null || (typeof log.details === 'object' && !Array.isArray(log.details)))
}

/**
 * Composable exposing admin pipeline inspection calls.
 *
 * @returns Client methods for listing pipelines, fetching detail, and paging logs.
 */
export const useAdminService = () => {
  const { request } = useApiClient()

  /**
   * Lists pipeline runs, optionally continuing from a cursor.
   *
   * @param cursor Opaque pagination cursor from a previous response.
   * @returns Page of pipeline summaries.
   */
  const listPipelines = async (cursor?: string): Promise<AdminPipelineListResponse> => {
    const query = cursor ? { cursor } : undefined
    return await request<AdminPipelineListResponse>('/api/v1/admin/pipelines', { query })
  }

  /**
   * Fetches a pipeline's detail, stripping the `workspace:` prefix and stray
   * backticks from the id before URL-encoding it.
   *
   * @param id Pipeline/workspace identifier as displayed in the admin UI.
   * @returns Detailed pipeline record.
   */
  const getPipelineDetail = async (id: string): Promise<AdminPipelineDetail> => {
    const cleanId = id.replace(/^workspace:/, '').replace(/`/g, '')
    return await request<AdminPipelineDetail>(`/api/v1/admin/pipelines/${encodeURIComponent(cleanId)}`)
  }

  /**
   * Fetches up to 100 log entries for a pipeline, filtering malformed entries
   * out of the response.
   *
   * @param id Pipeline/workspace identifier (`workspace:` prefix tolerated).
   * @param cursor Opaque pagination cursor for older entries.
   * @returns Paged logs plus the raw pagination metadata.
   */
  const getPipelineLogs = async (id: string, cursor?: string): Promise<AdminPipelineLogsResponse> => {
    const cleanId = id.replace(/^workspace:/, '').replace(/`/g, '')
    const query: Record<string, string | number> = { limit: 100 }
    if (cursor) query.cursor = cursor
    const response = await request<AdminPipelineLogsDto>(
      `/api/v1/admin/pipelines/${encodeURIComponent(cleanId)}/logs`,
      { query }
    )
    return { ...response, logs: response.logs.filter(isAdminPipelineLog) }
  }

  return {
    listPipelines,
    getPipelineDetail,
    getPipelineLogs,
  }
}
