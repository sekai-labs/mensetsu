const DISPLAY_LOCALE = 'en-US'
const DISPLAY_TIME_ZONE = 'UTC'

const dateFormatter = new Intl.DateTimeFormat(DISPLAY_LOCALE, {
  year: 'numeric',
  month: 'numeric',
  day: 'numeric',
  timeZone: DISPLAY_TIME_ZONE,
})

const dateTimeFormatter = new Intl.DateTimeFormat(DISPLAY_LOCALE, {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: DISPLAY_TIME_ZONE,
})

/**
 * Coerces a date input into a valid `Date` for the UTC display formatters.
 *
 * @param value ISO timestamp string or existing `Date`.
 * @returns The parsed date, or `null` when the input is not a valid date.
 */
const toDisplayDate = (value: string | Date): Date | null => {
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

/**
 * Formats a date as a numeric `en-US` calendar date in UTC.
 *
 * @param value ISO timestamp string or `Date`; interpreted in UTC, not the
 * viewer's local zone.
 * @returns e.g. `12/4/2026 UTC`, or an empty string for invalid input.
 */
export const formatDisplayDate = (value: string | Date): string => {
  const date = toDisplayDate(value)
  return date ? `${dateFormatter.format(date)} UTC` : ''
}

/**
 * Formats a date and time as a medium `en-US` date plus short time in UTC.
 *
 * @param value ISO timestamp string or `Date`; rendered in UTC regardless of
 * the viewer's local zone.
 * @returns e.g. `Dec 4, 2026, 2:05 PM UTC`, or an empty string for invalid input.
 */
export const formatDisplayDateTime = (value: string | Date): string => {
  const date = toDisplayDate(value)
  return date ? `${dateTimeFormatter.format(date)} UTC` : ''
}
