import type {
  User,
  LoginRequest,
  RegisterRequest,
  Login2faRequest,
  AuthResponse,
  TotpSetupResponse,
  TotpVerifyRequest,
  TotpDisableRequest,
  OAuthProviderSummaryDto,
  OAuthIdentityDto,
  OAuthLinkStartResponseDto,
} from '../models/auth.model'
import { useApiClient } from '~/services/api.client'

/**
 * Composable for authentication state and auth API calls.
 *
 * Shares `auth-user` / `auth-initialized` Nuxt state across the app so every
 * caller observes the same session. `isAuthenticated` is derived from `user`.
 *
 * @returns Reactive auth state and service methods.
 */
export const useAuthService = () => {
  const user = useState<User | null>('auth-user', () => null)
  const isInitialized = useState<boolean>('auth-initialized', () => false)
  /**
   * Whether an authenticated user is currently loaded into shared state.
   *
   * @returns `true` when `user` holds a session user.
   */
  const isAuthenticated = computed(() => !!user.value)
  const { request } = useApiClient()

  /**
   * Fetches the current session user from `/api/auth/me`.
   *
   * On SSR it forwards `cookie`/`authorization` request headers. Only an
   * explicit 401 clears `user` and marks auth initialized; transient network
   * or 5xx failures leave state uninitialized so a later navigation can retry.
   *
   * @returns The authenticated user, or null when unauthenticated/unreachable.
   */
  const fetchCurrentUser = async (): Promise<User | null> => {
    try {
      const headers: Record<string, string> = {}
      if (import.meta.server) {
        const reqHeaders = useRequestHeaders(['cookie', 'authorization'])
        Object.assign(headers, reqHeaders)
      }
      const res = await $fetch<{ user: User }>('/api/auth/me', { headers })
      user.value = res.user
      isInitialized.value = true
      return res.user
    } catch (err: unknown) {
      const errorObj = err as {
        statusCode?: number
        status?: number
        response?: { status?: number }
      }
      const status = errorObj?.statusCode ?? errorObj?.status ?? errorObj?.response?.status
      if (status === 401) {
        user.value = null
        isInitialized.value = true
      }
      return null
    }
  }

  /**
   * Authenticates with email/password.
   *
   * Updates `user` only when the response completes the login; a 2FA challenge
   * leaves the session user untouched for `login2fa`.
   *
   * @param payload Login credentials.
   * @returns Raw auth response (may set `requires_2fa`).
   * @throws API error when credentials are rejected.
   */
  const login = async (payload: LoginRequest): Promise<AuthResponse> => {
    const res = await $fetch<AuthResponse>('/api/auth/login', {
      method: 'POST',
      body: payload,
    })
    if (!res.requires_2fa && res.user) {
      user.value = res.user
    }
    return res
  }

  /**
   * Completes login by verifying a TOTP code from a 2FA challenge.
   *
   * @param payload Pending-token plus TOTP code.
   * @returns Auth response; on success the session `user` is updated.
   * @throws API error when the code or token is invalid.
   */
  const login2fa = async (payload: Login2faRequest): Promise<AuthResponse> => {
    const res = await $fetch<AuthResponse>('/api/auth/login-2fa', {
      method: 'POST',
      body: payload,
    })
    if (res.user) {
      user.value = res.user
    }
    return res
  }

  /**
   * Creates an account and establishes a session when the API returns a user.
   *
   * @param payload Registration fields.
   * @returns Auth response including the created user.
   * @throws API error when registration is rejected (e.g. duplicate email).
   */
  const register = async (payload: RegisterRequest): Promise<AuthResponse> => {
    const res = await $fetch<AuthResponse>('/api/auth/register', {
      method: 'POST',
      body: payload,
    })
    if (res.user) {
      user.value = res.user
    }
    return res
  }

  /**
   * Logs out on the server and always clears the local session `user`.
   * Network failures do not propagate because the finally block clears state.
   */
  const logout = async (): Promise<void> => {
    try {
      await $fetch('/api/auth/logout', { method: 'POST' })
    } finally {
      user.value = null
    }
  }

  /**
   * Starts TOTP enrollment for the current user.
   *
   * @returns Secret/otpauth URI and recovery material needed to confirm setup.
   * @throws API error when the request is unauthorized or enrollment is unavailable.
   */
  const setup2fa = async (): Promise<TotpSetupResponse> => {
    return await $fetch<TotpSetupResponse>('/api/auth/2fa/setup', {
      method: 'POST',
    })
  }

  /**
   * Confirms a TOTP code to finish enrollment.
   *
   * On success flips `user.totp_enabled` to true locally so UI reacts immediately.
   *
   * @param payload TOTP verification payload (secret/token as required by the API).
   * @returns `{ success }` from the server.
   * @throws API error when the code is invalid.
   */
  const verify2fa = async (payload: TotpVerifyRequest): Promise<{ success: boolean }> => {
    const res = await $fetch<{ success: boolean }>('/api/auth/2fa/verify', {
      method: 'POST',
      body: payload,
    })
    if (user.value) {
      user.value.totp_enabled = true
    }
    return res
  }

  /**
   * Disables TOTP for the current user.
   *
   * On success flips `user.totp_enabled` to false locally.
   *
   * @param payload Credentials/code required to authorize disabling 2FA.
   * @returns `{ success }` from the server.
   * @throws API error when verification fails.
   */
  const disable2fa = async (payload: TotpDisableRequest): Promise<{ success: boolean }> => {
    const res = await $fetch<{ success: boolean }>('/api/auth/2fa/disable', {
      method: 'POST',
      body: payload,
    })
    if (user.value) {
      user.value.totp_enabled = false
    }
    return res
  }

  /**
   * Lists OAuth providers available for sign-in.
   * Failures are swallowed and reported as an empty list.
   *
   * @returns Provider summaries, or `[]` when the request fails.
   */
  const fetchPublicOAuthProviders = async (): Promise<OAuthProviderSummaryDto[]> => {
    try {
      return await $fetch<OAuthProviderSummaryDto[]>('/api/auth/oauth/providers')
    } catch {
      return []
    }
  }

  /**
   * Lists OAuth identities linked to the current account.
   * Failures are swallowed and reported as an empty list.
   *
   * @returns Linked identity records, or `[]` when the request fails.
   */
  const fetchLinkedOAuthAccounts = async (): Promise<OAuthIdentityDto[]> => {
    try {
      return await request<OAuthIdentityDto[]>('/api/v1/auth/oauth/accounts')
    } catch {
      return []
    }
  }

  /**
   * Starts OAuth account-linking for a provider.
   *
   * @param providerKey Provider identifier (e.g. `github`, `google`).
   * @returns Authorization URL/state payload the caller should navigate to.
   * @throws API error when linking cannot be initiated.
   */
  const initiateOAuthLink = async (providerKey: string): Promise<OAuthLinkStartResponseDto> => {
    return await $fetch<OAuthLinkStartResponseDto>(
      `/api/auth/oauth/link/${encodeURIComponent(providerKey)}`,
      { method: 'POST' }
    )
  }

  /**
   * Unlinks an OAuth identity from the current account.
   *
   * @param identityId Linked identity id to remove.
   * @throws API error when the unlink request fails.
   */
  const unlinkOAuthAccount = async (identityId: string): Promise<void> => {
    await request(`/api/v1/auth/oauth/accounts/${encodeURIComponent(identityId)}`, {
      method: 'DELETE',
    })
  }

  return {
    user,
    isAuthenticated,
    isInitialized,
    fetchCurrentUser,
    login,
    login2fa,
    register,
    logout,
    setup2fa,
    verify2fa,
    disable2fa,
    fetchPublicOAuthProviders,
    fetchLinkedOAuthAccounts,
    initiateOAuthLink,
    unlinkOAuthAccount,
  }
}
