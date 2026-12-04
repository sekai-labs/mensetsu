export interface DocHeading {
  id: string;
  text: string;
}

const NAMED_ENTITIES: Record<string, string> = {
  amp: '&',
  apos: "'",
  gt: '>',
  lt: '<',
  nbsp: ' ',
  quot: '"',
};

function decodeEntities(value: string): string {
  return value.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (match, entity: string) => {
    if (entity.startsWith('#x') || entity.startsWith('#X')) {
      const code = Number.parseInt(entity.slice(2), 16);
      return Number.isFinite(code) ? String.fromCodePoint(code) : match;
    }
    if (entity.startsWith('#')) {
      const code = Number.parseInt(entity.slice(1), 10);
      return Number.isFinite(code) ? String.fromCodePoint(code) : match;
    }
    return NAMED_ENTITIES[entity.toLowerCase()] ?? match;
  });
}

export function headingText(html: string): string {
  return decodeEntities(html.replace(/<[^>]*>/g, ' '))
    .replace(/\s+/g, ' ')
    .trim();
}

export function slugifyHeading(text: string): string {
  return text
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/['’]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64) || 'section';
}

/**
 * Adds stable ids to second-level headings and returns them for a table of
 * contents. Existing ids are preserved so hand-written deep links keep working.
 */
export function extractDocHeadings(html: string): { html: string; headings: DocHeading[] } {
  const headings: DocHeading[] = [];
  const used = new Map<string, number>();
  let result = '';
  let cursor = 0;
  const pattern = /<h2\b([^>]*)>([\s\S]*?)<\/h2>/gi;
  let match: RegExpExecArray | null;

  const uniqueId = (base: string): string => {
    const count = used.get(base) ?? 0;
    used.set(base, count + 1);
    return count === 0 ? base : `${base}-${count + 1}`;
  };

  while ((match = pattern.exec(html)) !== null) {
    const [full, rawAttributes, innerHtml] = match;
    const text = headingText(innerHtml);
    if (!text) continue;

    const existing = /\bid\s*=\s*(?:"([^"]*)"|'([^']*)')/i.exec(rawAttributes);
    const existingId = existing?.[1] ?? existing?.[2];
    let attributes = rawAttributes;
    let id: string;

    if (existingId) {
      id = existingId;
      used.set(existingId, (used.get(existingId) ?? 0) + 1);
    } else {
      id = uniqueId(slugifyHeading(text));
      attributes = ` id="${id}"${rawAttributes}`;
    }

    headings.push({ id, text });
    result += html.slice(cursor, match.index) + `<h2${attributes}>${innerHtml}</h2>`;
    cursor = match.index + full.length;
  }

  if (cursor === 0) return { html, headings: [] };
  return { html: result + html.slice(cursor), headings };
}
