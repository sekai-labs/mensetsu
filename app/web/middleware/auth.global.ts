import { resolvePostAuthRedirect } from '~/features/auth/utils/auth.util'
import { useAuthService } from '~/features/auth/services/auth.service'

/**
 * Global navigation guard that bootstraps the session once and enforces auth
 * routing: unauthenticated users are sent to `/login` with a `redirect` query,
 * authenticated users are kept off `/`, `/login`, and `/register`, and
 * non-admins are blocked from `/admin/**`.
 *
 * Fetches the current user when the auth store has not initialized yet, then
 * delegates the public/private decision to {@link resolvePostAuthRedirect}.
 *
 * @param to Route being navigated to; `to.query.redirect` carries the intended
 * post-login destination.
 * @returns A `navigateTo` redirect result when the guard must divert, otherwise
 * `undefined` to allow navigation.
 */
export default defineNuxtRouteMiddleware(async (to) => {
  const { user, isAuthenticated, isInitialized, fetchCurrentUser } = useAuthService()

  if (!isInitialized.value) {
    await fetchCurrentUser()
  }

  const redirectTarget = resolvePostAuthRedirect(isAuthenticated.value, to.path, to.query.redirect as string | undefined)

  if (redirectTarget) {
    return navigateTo(redirectTarget)
  }

  if ((to.path === '/admin' || to.path.startsWith('/admin/')) && user.value?.role !== 'admin') {
    return navigateTo('/dashboard')
  }
})
