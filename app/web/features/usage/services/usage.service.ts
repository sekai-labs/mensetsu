import type {
  TokenUsageResponse,
  TokenUsageTotals,
} from '@mensetsu/contracts'
import { useApiClient } from '~/services/api.client'
import type {
  MetricsSummary,
  MetricsSummaryResponseDto,
  DailyTokenUsageResponse,
  TokenUsageFilterQuery,
} from '~/models/metrics.model'

/**
 * Narrows an unknown value to an indexable object without throwing.
 *
 * @param value Value to inspect.
 * @returns The value as a plain record when it is a non-null object, otherwise
 * an empty record so property lookups stay safe.
 */
const asRecord = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === 'object' ? (value as Record<string, unknown>) : {}

/**
 * Coerces a possibly-string/number metric to a finite number.
 *
 * @param value Raw metric from the API.
 * @returns The numeric value when finite, otherwise `0` (never `NaN`/`Infinity`).
 */
const finiteNumber = (value: unknown): number => {
  const number = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(number) ? number : 0
}

/**
 * Normalizes the backend metrics DTO into the UI model, selecting the
 * user-token or platform-token totals and guarding every count against
 * non-numeric values.
 *
 * Platform HTTP/service metrics are only surfaced for `scope === 'platform'`
 * and only when both the success rate and request rate parse as finite numbers.
 *
 * @param response Raw metrics summary payload.
 * @param scope Which totals to read: `user` (default) or `platform`.
 * @returns Summary with sanitized token totals and optional HTTP metrics.
 */
export const normalizeMetricsSummary = (
  response: MetricsSummaryResponseDto,
  scope: 'user' | 'platform' = 'user'
): MetricsSummary => {
  const payload = response as unknown as Record<string, unknown>
  const totals = asRecord(
    scope === 'platform'
      ? payload.platform_token_totals ?? payload.token_totals
      : payload.token_totals
  )

  const token_usage: TokenUsageTotals = {
    request_count: finiteNumber(totals.request_count),
    input_tokens: finiteNumber(totals.input_tokens),
    output_tokens: finiteNumber(totals.output_tokens),
    total_tokens: finiteNumber(totals.total_tokens),
  }

  let http: MetricsSummary['http'] = null
  const serviceMetrics = asRecord(payload.service_metrics)
  if (scope === 'platform' && payload.service_metrics && typeof payload.service_metrics === 'object') {
    const successRate = Number(serviceMetrics.success_rate_percent)
    const requestsPerSecond = Number(serviceMetrics.requests_per_second)
    if (Number.isFinite(successRate) && Number.isFinite(requestsPerSecond)) {
      http = {
        success_rate_percent: successRate,
        requests_per_second: requestsPerSecond,
      }
    }
  }

  return { scope, token_usage, http }
}

/**
 * Builds the token-usage query string parameters from a filter, trimming blank
 * text fields and omitting them entirely.
 *
 * The cursor is only sent when both `before_timestamp` and `before_event_id`
 * are present, and `user_id` is only forwarded for admin callers.
 *
 * @param filter UI filter state; `limit` defaults to `25`.
 * @param isAdmin Whether the caller may filter by `user_id`.
 * @returns Flat query-parameter map ready for the API client.
 */
export const buildTokenUsageQueryParams = (
  filter: TokenUsageFilterQuery,
  isAdmin = false
): Record<string, string | number> => {
  const params: Record<string, string | number> = {
    limit: filter.limit ?? 25,
  }

  if (filter.search?.trim()) {
    params.search = filter.search.trim()
  }
  if (filter.provider?.trim()) {
    params.provider = filter.provider.trim()
  }
  if (filter.agent?.trim()) {
    params.agent = filter.agent.trim()
  }
  if (filter.from_date?.trim()) {
    params.from_date = filter.from_date.trim()
  }
  if (filter.to_date?.trim()) {
    params.to_date = filter.to_date.trim()
  }
  if (isAdmin && filter.user_id?.trim()) {
    params.user_id = filter.user_id.trim()
  }
  if (filter.before_timestamp && filter.before_event_id) {
    params.before_timestamp = filter.before_timestamp
    params.before_event_id = filter.before_event_id
  }

  return params
}

/**
 * Provides the usage/metrics API surface for the current session.
 *
 * @returns Handlers for the metrics summary, daily token series, and paginated
 * token-usage rows; admin variants are selected per call.
 */
export const useUsageService = () => {
  const { request } = useApiClient()

  /**
   * Fetches the metrics summary and normalizes token counts for display.
   *
   * @param isAdmin When `true`, reads platform-wide totals and HTTP metrics
   * instead of the signed-in user's totals.
   * @returns Sanitized metrics summary.
   */
  const getMetricsSummary = async (isAdmin = false): Promise<MetricsSummary> => {
    const response = await request<MetricsSummaryResponseDto>('/api/v1/metrics/summary')
    return normalizeMetricsSummary(response, isAdmin ? 'platform' : 'user')
  }

  /**
   * Fetches the daily token-usage time series used by the analytics chart.
   *
   * @param isAdmin When `true`, calls the admin analytics endpoint for
   * platform-wide data; otherwise the user-scoped endpoint.
   * @returns Daily usage buckets and totals for the chart range.
   */
  const getDailyTokenUsage = async (isAdmin = false): Promise<DailyTokenUsageResponse> => {
    const endpoint = isAdmin
      ? '/api/v1/admin/analytics/tokens/daily'
      : '/api/v1/analytics/tokens/daily'
    return await request<DailyTokenUsageResponse>(endpoint)
  }

  /**
   * Fetches one cursor-paginated page of token-usage rows.
   *
   * @param filter Search, provider/agent, date-range, and cursor filter state.
   * @param isAdmin When `true`, calls the admin usage endpoint and allows the
   * `user_id` filter.
   * @returns The page rows plus the cursor needed to request the next page.
   */
  const getTokenUsagePage = async (
    filter: TokenUsageFilterQuery,
    isAdmin = false
  ): Promise<TokenUsageResponse> => {
    const endpoint = isAdmin ? '/api/v1/admin/usage/tokens' : '/api/v1/usage/tokens'
    const query = buildTokenUsageQueryParams(filter, isAdmin)
    return await request<TokenUsageResponse>(endpoint, { query })
  }

  return {
    getMetricsSummary,
    getDailyTokenUsage,
    getTokenUsagePage,
  }
}
