export const getBackendApiBase = (): string => {
  return process.env.NUXT_API_BASE_SERVER || process.env.INTERNAL_API_BASE || 'http://localhost:3000'
}

/**
 * Browser-reachable API origin used for redirects that must reach the Rust API.
 * Empty string keeps redirects same-origin (`/api/v1/...`) when the edge proxy
 * forwards `/api/v1/*` to the API service.
 */
export const getPublicApiBase = (): string => {
  const configured = (process.env.NUXT_API_BASE_PUBLIC || process.env.PUBLIC_API_BASE_URL || '').replace(/\/$/, '')
  if (configured) return configured
  // In local development the API runs on loopback and is reachable directly
  // from the browser; internal hostnames (docker/k8s) must go through the edge
  // proxy via the relative same-origin path instead.
  const backend = getBackendApiBase().replace(/\/$/, '')
  try {
    const { hostname } = new URL(backend)
    if (hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '::1' || hostname === '[::1]') {
      return backend
    }
  } catch {}
  return ''
}

export const SESSION_COOKIE_NAME = 'mensetsu_session_id'
export const OAUTH_REDIRECT_COOKIE_NAME = 'mensetsu_oauth_redirect'
export const TOTP_TEMP_TOKEN_COOKIE_NAME = 'mensetsu_2fa_temp_token'
