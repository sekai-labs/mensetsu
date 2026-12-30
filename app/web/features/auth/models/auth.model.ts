import type { Schemas, components } from '@mensetsu/contracts'

export type User = Schemas['UserResponseDto']

export type LoginRequest = Schemas['LoginRequestDto']

export type RegisterRequest = Schemas['RegisterRequestDto']

/**
 * `temp_token` may be omitted when the 2FA challenge was delivered through the
 * HttpOnly cookie fallback supported by `/api/auth/login-2fa`.
 */
export type Login2faRequest = Omit<Schemas['Login2faRequestDto'], 'temp_token'> & {
  temp_token?: string
}

export type AuthResponse = Schemas['LoginResponseDto']

export type TotpSetupResponse = components['schemas']['TotpSetupResponseDto']

export interface TotpVerifyRequest {
  code: string
}

export interface TotpDisableRequest {
  code: string
}

export type OAuthProviderSummaryDto = components['schemas']['OAuthProviderSummaryDto']
export type OAuthIdentityDto = components['schemas']['OAuthIdentityDto']
export type OAuthProviderAdminDto = components['schemas']['OAuthProviderAdminDto']
export type OAuthProviderUpsertRequestDto = components['schemas']['OAuthProviderUpsertRequestDto']
export type OAuthLinkStartResponseDto = components['schemas']['OAuthLinkStartResponseDto']
export type OAuthExchangeRequestDto = components['schemas']['OAuthExchangeRequestDto']
export type OAuthExchangeResponseDto = components['schemas']['OAuthExchangeResponseDto']
