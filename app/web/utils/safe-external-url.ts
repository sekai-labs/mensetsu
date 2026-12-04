/**
 * Normalizes an untrusted value into a safe absolute HTTP(S) URL for outbound
 * links, rejecting anything that could escape to another scheme or carry
 * embedded credentials.
 *
 * @param value Candidate from API/UI state; any type is accepted.
 * @returns Canonicalized absolute `http:`/`https:` URL, or an empty string when
 * the value is not a string, is blank, is malformed, has no hostname, or
 * includes a username/password.
 */
export function safeExternalHttpUrl(value: unknown): string {
  if (typeof value !== 'string') return ''
  const candidate = value.trim()
  if (!candidate) return ''

  try {
    const url = new URL(candidate)
    if ((url.protocol !== 'http:' && url.protocol !== 'https:') || !url.hostname || url.username || url.password) {
      return ''
    }
    return url.toString()
  } catch {
    return ''
  }
}
