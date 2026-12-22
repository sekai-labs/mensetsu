import { resolveDemoAuthRequest, resolveDemoBackendRequest } from '~/server/utils/demo-fixtures'

const DEMO_LOGGED_OUT_COOKIE = 'mensetsu_demo_logged_out'

export default defineEventHandler(async (event) => {
  const pathname = (event.path.split('?')[0] ?? '')
  const isAuthPath = pathname === '/api/auth' || pathname.startsWith('/api/auth/')
  const isBackendPath = pathname === '/api/backend' || pathname.startsWith('/api/backend/')

  if (!isAuthPath && !isBackendPath) return

  const demoMode = useRuntimeConfig(event).public.demoMode
  if (String(demoMode) !== 'true') return

  const method = event.method.toUpperCase()
  const query = getQuery(event) as Record<string, unknown>
  let body: unknown
  if (method !== 'GET' && method !== 'HEAD') {
    body = await readBody(event).catch(() => undefined)
  }

  const response = isAuthPath
    ? resolveDemoAuthRequest(method, pathname.replace(/^\/api\//, ''))
    : resolveDemoBackendRequest(method, pathname.replace(/^\/api\/backend/, ''), query, body)

  if (isAuthPath) {
    const authPath = pathname.replace(/^\/api\//, '')
    const signedOut = getCookie(event, DEMO_LOGGED_OUT_COOKIE) === '1'
    if (authPath === 'auth/me' && method === 'GET' && signedOut) {
      throw createError({
        statusCode: 401,
        message: 'Demo mode: signed out',
        data: { error: { message: 'Demo mode: signed out' } },
      })
    }
    if (authPath === 'auth/logout' && method === 'POST') {
      setCookie(event, DEMO_LOGGED_OUT_COOKIE, '1', {
        path: '/',
        httpOnly: true,
        sameSite: 'lax',
      })
    }
    if (
      (authPath === 'auth/login' || authPath === 'auth/register' || authPath === 'auth/login-2fa') &&
      method === 'POST'
    ) {
      deleteCookie(event, DEMO_LOGGED_OUT_COOKIE, { path: '/' })
    }
  }

  if (!response) {
    throw createError({
      statusCode: 404,
      message: `Demo mode: no fixture for ${method} ${pathname}`,
      data: { error: { message: `Demo mode: no fixture for ${method} ${pathname}` } },
    })
  }

  if (response.status) {
    setResponseStatus(event, response.status)
  }
  for (const [name, value] of Object.entries(response.headers ?? {})) {
    setResponseHeader(event, name, value)
  }

  return response.body
})
