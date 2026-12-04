/**
 * Error thrown for every failed API request, preserving the HTTP status and
 * any structured error payload so callers can branch on status without parsing
 * message text.
 */
export class ApiError extends Error {
  statusCode: number
  data?: unknown

  /**
   * @param message Human-readable description of the failure.
   * @param statusCode HTTP status reported by the backend/proxy; defaults to
   * `500` when no status can be recovered.
   * @param data Raw error payload from the response body, when available.
   */
  constructor(message: string, statusCode = 500, data?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.statusCode = statusCode
    this.data = data
  }
}

/**
 * Creates a thin fetch wrapper bound to the same-origin `/api/backend` proxy.
 *
 * @returns An object exposing `request`; the wrapper is stateless, so a single
 * instance can be reused across calls in one component/service.
 */
export const useApiClient = () => {
  /**
   * Sends a JSON request through the backend proxy and normalizes failures into
   * {@link ApiError}.
   *
   * On the server, the incoming request's `cookie` and `authorization` headers
   * are forwarded so SSR fetches keep the user's session. Successful responses
   * resolve with the parsed body; any non-2xx response or network failure
   * rejects.
   *
   * @template T Expected response payload type; no runtime validation is done.
   * @param path API path, either versioned (`/api/v1/...`) or relative to the
   * backend root; leading slashes are normalized.
   * @param options Request method (defaults to `GET`), JSON body, query params,
   * and extra headers merged with forwarded auth headers.
   * @returns Parsed response body cast to `T`.
   * @throws {ApiError} With the recovered status code, structured payload, and
   * the most specific message found in the error response.
   */
  const request = async <T>(
    path: string,
    options: {
      method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
      body?: unknown
      query?: Record<string, unknown>
      headers?: Record<string, string>
    } = {}
  ): Promise<T> => {

    const backendPath = path.startsWith('/api/v1/') ? path.replace('/api/v1/', '') : path.replace(/^\//, '')
    const url = `/api/backend/${backendPath}`

    try {
      const fetchHeaders: Record<string, string> = {
        ...(options.headers || {}),
      }
      if (import.meta.server) {
        const reqHeaders = useRequestHeaders(['cookie', 'authorization'])
        Object.assign(fetchHeaders, reqHeaders)
      }

      const res = await $fetch.raw(url, {
        method: options.method || 'GET',
        body: options.body as Record<string, unknown> | undefined,
        query: options.query,
        headers: fetchHeaders,
      })
      return res._data as unknown as T
    } catch (err: unknown) {
      if (err && typeof err === 'object') {
        const errorResponse = 'response' in err && err.response && typeof err.response === 'object'
          ? err.response as { status?: number; _data?: unknown }
          : undefined
        const statusCode = (('statusCode' in err ? err.statusCode : undefined) ||
          ('status' in err ? err.status : undefined) ||
          errorResponse?.status ||
          500) as number
        let message = 'An unexpected API error occurred'
        let data: unknown = undefined

        /**
         * Recursively searches a nested error payload for a specific,
         * non-generic message.
         *
         * @param value Candidate payload; only objects are inspected.
         * @returns The first `message` string not in the generic-message
         * denylist, or `undefined` when none is found.
         */
        const findUsefulMessage = (value: unknown): string | undefined => {
          if (!value || typeof value !== 'object') {
            return undefined
          }

          const errorData = value as Record<string, unknown>
          for (const key of ['error', 'data']) {
            const nestedMessage = findUsefulMessage(errorData[key])
            if (nestedMessage) {
              return nestedMessage
            }
          }

          if (typeof errorData.message === 'string' &&
            !['An unexpected API error occurred', 'Proxy request failed', 'Forbidden'].includes(errorData.message)) {
            return errorData.message
          }

          return undefined
        }

        const errorData = ('data' in err && err.data) || errorResponse?._data
        if (errorData) {
          data = errorData
          const dataMessage = findUsefulMessage(errorData)
          if (dataMessage) {
            message = dataMessage
          }
        } else if ('message' in err && typeof err.message === 'string' &&
          !['An unexpected API error occurred', 'Proxy request failed', 'Forbidden'].includes(err.message)) {
          message = err.message
        }

        if (statusCode === 403 && message === 'An unexpected API error occurred') {
          message = 'You do not have permission to access this resource.'
        }

        throw new ApiError(message, statusCode, data)
      }

      throw new ApiError('Network connection failed', 500)
    }
  }

  return { request }
}
