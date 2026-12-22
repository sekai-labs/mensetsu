/**
 * Derives compact uppercase initials for an avatar fallback.
 *
 * Uses the first letters of the first two whitespace-separated name parts; a
 * single name part yields its first two characters, and a missing name falls
 * back to the first two characters of the email.
 *
 * @param name Display name; blank or missing values are ignored.
 * @param email Optional fallback source when no usable name is present.
 * @returns One or two uppercase characters, or `"U"` when no input is usable.
 */
export function getUserInitials(
  name?: string | null,
  email?: string | null
): string {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean)
  if (parts.length > 1) {
    const first = Array.from(parts[0] ?? '')[0] ?? ''
    const last = Array.from(parts[1] ?? '')[0] ?? ''
    return `${first}${last}`.toUpperCase()
  }
  if (parts.length === 1) {
    return Array.from(parts[0] ?? '')
      .slice(0, 2)
      .join('')
      .toUpperCase()
  }
  if (email) {
    return Array.from(email)
      .slice(0, 2)
      .join('')
      .toUpperCase()
  }
  return 'U'
}
