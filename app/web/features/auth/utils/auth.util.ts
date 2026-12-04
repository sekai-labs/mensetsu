/**
 * Checks whether a route can be visited without authentication.
 *
 * @param path Route path (no query string).
 * @returns True for `/login` and `/register`.
 */
export const isPublicAuthRoute = (path: string): boolean => {
  return path === '/login' || path === '/register'
}


/**
 * Sanitizes post-auth redirect paths to ensure same-origin relative navigation only.
 * Strictly rejects absolute URLs, protocol-relative targets (e.g. //evil.com, ///evil.com),
 * backslashes (including URL-encoded variants), and invalid URI constructs.
 */
export const sanitizeRedirectPath = (targetRedirect?: string | null): string => {
  if (!targetRedirect || typeof targetRedirect !== 'string') {
    return '/dashboard'
  }
  const trimmed = targetRedirect.trim()
  if (!trimmed) {
    return '/dashboard'
  }

  // Reject anything that doesn't start with a single forward slash or has backslashes
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.includes('\\')) {
    return '/dashboard'
  }

  // Check URL-decoded representation against obfuscated slashes/backslashes
  try {
    const decoded = decodeURIComponent(trimmed)
    if (!decoded.startsWith('/') || decoded.startsWith('//') || decoded.includes('\\')) {
      return '/dashboard'
    }
  } catch {
    return '/dashboard'
  }

  // Parse against a fixed synthetic origin to verify no protocol or host escapes occur
  try {
    const dummyBase = 'https://mensetsu.local'
    const parsed = new URL(trimmed, dummyBase)
    if (parsed.origin !== dummyBase || parsed.username || parsed.password) {
      return '/dashboard'
    }
    if (!parsed.pathname.startsWith('/') || parsed.pathname.startsWith('//')) {
      return '/dashboard'
    }
    return `${parsed.pathname}${parsed.search}${parsed.hash}`
  } catch {
    return '/dashboard'
  }
}

/**
 * Computes the navigation target for the global auth middleware.
 *
 * Authenticated users on the landing page go to the dashboard; authenticated
 * users on auth pages are sent to the sanitized redirect target. Other
 * authenticated routes are left alone. Unauthenticated users on public auth
 * routes are left alone; everything else is redirected to `/login` with the
 * current path preserved as an encoded `redirect` query param.
 *
 * @param isAuthenticated Current session state.
 * @param currentPath Current route path.
 * @param targetRedirect Untrusted `redirect` query value, sanitized when used.
 * @returns Path to navigate to, or null when no redirect is needed.
 */
export const resolvePostAuthRedirect = (
  isAuthenticated: boolean,
  currentPath: string,
  targetRedirect?: string | null
): string | null => {
  if (isAuthenticated) {
    if (currentPath === '/') {
      return '/dashboard'
    }
    if (currentPath === '/login' || currentPath === '/register') {
      return sanitizeRedirectPath(targetRedirect)
    }
    return null
  }

  if (isPublicAuthRoute(currentPath)) {
    return null
  }

  return `/login?redirect=${encodeURIComponent(currentPath)}`
}
