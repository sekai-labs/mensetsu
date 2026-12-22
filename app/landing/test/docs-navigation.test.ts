import { describe, it, expect } from 'vitest';
import {
  DOCS_SECTIONS,
  ALL_DOC_ITEMS,
  canonicalDocPath,
  getItemByPath,
  getSectionByPath,
  getAdjacentItems,
  searchDocs,
} from '../src/data/docsNavigation';

describe('Documentation Navigation & Sitemap (Astro)', () => {
  it('groups documentation by reader task', () => {
    expect(DOCS_SECTIONS.map((s) => s.title)).toEqual([
      'For candidates',
      'Run an instance',
      'Developer reference',
    ]);
  });

  it('contains the user guides and supporting references', () => {
    expect(ALL_DOC_ITEMS.map((item) => item.path)).toEqual([
      '/docs',
      '/docs/prepare',
      '/docs/results',
      '/docs/account',
      '/docs/setup',
      '/docs/operations',
      '/docs/metrics',
      '/docs/security',
      '/docs/auth',
      '/docs/workflows',
      '/docs/architecture',
      '/docs/modules',
      '/docs/contributing',
    ]);
  });

  it('does not duplicate routes or ids', () => {
    const paths = ALL_DOC_ITEMS.map((item) => item.path);
    const ids = ALL_DOC_ITEMS.map((item) => item.id);
    expect(new Set(paths).size).toBe(paths.length);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('resolves items by exact path or trailing slash', () => {
    expect(getItemByPath('/docs/auth/')?.id).toBe('auth');
    expect(getItemByPath('/docs/modules/')?.title).toBe('Repository map');
  });

  it('resolves the reader path for every guide', () => {
    for (const item of ALL_DOC_ITEMS) {
      const section = getSectionByPath(item.path);
      expect(section?.items).toContain(item);
    }
    expect(getSectionByPath('/docs/prepare/')?.title).toBe('For candidates');
    expect(getSectionByPath('/docs/not-a-guide')).toBeUndefined();
  });

  it('emits canonical trailing-slash routes from slashless navigation paths', () => {
    expect(canonicalDocPath('/docs')).toBe('/docs/');
    expect(canonicalDocPath('/docs/workflows/')).toBe('/docs/workflows/');
  });

  it('keeps previous and next links within the reader path', () => {
    expect(getAdjacentItems('/docs').prev).toBeUndefined();
    expect(getAdjacentItems('/docs').next?.id).toBe('prepare');

    const authAdj = getAdjacentItems('/docs/auth');
    expect(authAdj.prev?.id).toBe('security');
    expect(authAdj.next).toBeUndefined();

    const lastAdj = getAdjacentItems('/docs/contributing');
    expect(lastAdj.prev?.id).toBe('modules');
    expect(lastAdj.next).toBeUndefined();
  });

  it('searches documentation across titles, descriptions, and tags', () => {
    expect(searchDocs('oauth')[0].id).toBe('auth');
    expect(searchDocs('ssrf').some((item) => item.id === 'security')).toBe(true);
    expect(searchDocs('token usage')[0].id).toBe('metrics');
    expect(searchDocs('backup')[0].id).toBe('operations');
    expect(searchDocs('module tree')[0].id).toBe('modules');
    expect(searchDocs('nonexistent_random_token_123')).toHaveLength(0);
  });
});
