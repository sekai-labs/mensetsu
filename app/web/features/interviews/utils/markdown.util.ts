import DOMPurify from 'isomorphic-dompurify'
import { marked } from 'marked'

marked.setOptions({
  gfm: true,
  breaks: true,
})

/**
 * Escapes characters that are unsafe in HTML text/attribute contexts.
 *
 * @param value Raw text.
 * @returns Text with `& < > " '` replaced by entities.
 */
const escapeHtml = (value: string): string =>
  value.replace(/[&<>"']/g, (char) => {
    switch (char) {
      case '&':
        return '&amp;'
      case '<':
        return '&lt;'
      case '>':
        return '&gt;'
      case '"':
        return '&quot;'
      case "'":
        return '&#39;'
      default:
        return char
    }
  })

/**
 * Renders trusted-lite Markdown to sanitized HTML.
 *
 * Parses with GFM + hard line breaks, then sanitizes through DOMPurify using the
 * HTML profile. Empty/non-string input yields `''`; parse failures are logged
 * and fall back to HTML-escaped plain text.
 *
 * @param content Markdown source (may be null/undefined).
 * @returns Sanitized HTML safe for `v-html`.
 */
export function renderMarkdown(content: string | null | undefined): string {
  if (!content || typeof content !== 'string') {
    return ''
  }

  try {
    const rawHtml = marked.parse(content) as string
    return DOMPurify.sanitize(rawHtml, { USE_PROFILES: { html: true } })
  } catch (err) {
    console.warn('Failed to parse markdown:', err)
    return escapeHtml(content)
  }
}
