import { describe, it, expect } from 'vitest';
import { extractDocHeadings, headingText, slugifyHeading } from '../src/data/docsToc';

describe('Documentation table of contents', () => {
  it('derives stable, readable ids from heading text', () => {
    expect(slugifyHeading('1. Create a local configuration')).toBe('1-create-a-local-configuration');
    expect(slugifyHeading('Résumé files and personal data')).toBe('resume-files-and-personal-data');
    expect(slugifyHeading('Data & security')).toBe('data-security');
  });

  it('strips inline markup and decodes entities for link labels', () => {
    expect(headingText('Review <code>sources</code> &amp; claims')).toBe('Review sources & claims');
  });

  it('adds missing ids and preserves existing ones', () => {
    const source = '<div><h2>First step</h2><h2 id="kept">Second step</h2><h3>Not in the toc</h3></div>';
    const { html, headings } = extractDocHeadings(source);

    expect(headings).toEqual([
      { id: 'first-step', text: 'First step' },
      { id: 'kept', text: 'Second step' },
    ]);
    expect(html).toContain('<h2 id="first-step">First step</h2>');
    expect(html).toContain('<h2 id="kept">Second step</h2>');
    expect(html).not.toContain('<h3 id=');
  });

  it('deduplicates repeated headings', () => {
    const { headings } = extractDocHeadings('<h2>Overview</h2><h2>Overview</h2>');
    expect(headings.map((heading) => heading.id)).toEqual(['overview', 'overview-2']);
  });

  it('leaves markup without second-level headings unchanged', () => {
    const source = '<h1>Title</h1><p>Body</p>';
    const { html, headings } = extractDocHeadings(source);
    expect(html).toBe(source);
    expect(headings).toHaveLength(0);
  });
});
