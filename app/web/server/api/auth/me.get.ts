import { sessionManager } from '~/server/utils/session'
import { getBackendApiBase, SESSION_COOKIE_NAME } from '~/server/utils/config'
import { refreshSessionToken } from '~/server/utils/auth-refresh'

export default defineEventHandler(async (event) => {
  const tokenId = getCookie(event, SESSION_COOKIE_NAME)
  if (!tokenId) {
    throw createError({
      statusCode: 401,
      message: 'Not authenticated',
    })
  }

  const session = await sessionManager.getSession(tokenId)
  if (!session) {
    deleteCookie(event, SESSION_COOKIE_NAME, { path: '/' })
    throw createError({
      statusCode: 401,
      message: 'Session expired or invalidated',
    })
  }

  const apiBase = getBackendApiBase()

  try {
    const res = await $fetch<{
      user: {
        id: string
        email: string
        name: string
        role: string
        status?: string
        totp_enabled: boolean
        created_at: string
        updated_at: string
      }
    }>(`${apiBase}/api/v1/auth/me`, {
      headers: {
        Authorization: `Bearer ${session.accessToken}`,
      },
    })

    return res
  } catch (err: unknown) {
    const errorObj = err as { statusCode?: number }
    if (errorObj.statusCode === 401) {
      let newAccessToken: string
      try {
        newAccessToken = await refreshSessionToken(apiBase, tokenId, session)
      } catch (refreshErr: unknown) {
        const refreshObj = refreshErr as { statusCode?: number }
        if (refreshObj.statusCode === 401) {
          await sessionManager.deleteSession(tokenId)
          deleteCookie(event, SESSION_COOKIE_NAME, { path: '/' })
          throw createError({
            statusCode: 401,
            message: 'Session expired',
          })
        }
        throw createError({
          statusCode: 500,
          message: 'Failed to refresh session',
        })
      }

      try {
        return await $fetch<{
          user: {
            id: string
            email: string
            name: string
            role: string
            status?: string
            totp_enabled: boolean
            created_at: string
            updated_at: string
          }
        }>(`${apiBase}/api/v1/auth/me`, {
          headers: {
            Authorization: `Bearer ${newAccessToken}`,
          },
        })
      } catch (retryErr: unknown) {
        const retryObj = retryErr as { statusCode?: number }
        if (retryObj.statusCode === 401) {
          await sessionManager.deleteSession(tokenId)
          deleteCookie(event, SESSION_COOKIE_NAME, { path: '/' })
          throw createError({
            statusCode: 401,
            message: 'Session expired',
          })
        }
        throw createError({
          statusCode: 500,
          message: 'Failed to fetch current user',
        })
      }
    }

    throw createError({
      statusCode: 500,
      message: 'Failed to fetch current user',
    })
  }
})
