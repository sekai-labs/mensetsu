# Landing App Development Guide

Developing, extending, and verifying the `app/landing` Astro application.

---

## 1. Prerequisites

- **Bun 1.x** (the lockfile is `bun.lock`).
- No local Node runtime is required: the package scripts invoke Astro with `bun --bun`, and nginx serves the production static build.
- If you invoke `astro` directly instead of through the scripts, use Node `>=22.23.4` (the version required by Astro 7).

---

## 2. Local Execution

```bash
cd app/landing

bun install --frozen-lockfile
bun run dev

# Different port
bun run dev -- --port 3002
```

Astro's configured dev port is `3000` (`astro.config.mjs`). From the repository root, `make dev-landing` starts the
same command.

Useful checks:

```bash
bun run check   # Astro/TypeScript diagnostics
bun run test    # focused Vitest suite
bun run build   # static output in dist/
bun run preview # inspect the built site
```

---

## 3. Adding a Documentation Page

1. Create `src/pages/docs/<section>/index.astro`.
2. Import and wrap the content in `DocsLayout`:
   ```astro
   ---
   import DocsLayout from '../../../layouts/DocsLayout.astro';
   import DocsPageHeader from '../../../components/docs/DocsPageHeader.astro';
   ---

   <DocsLayout title="Topic | Mensetsu Documentation" description="...">
     <DocsPageHeader
       title="Topic"
       summary="One-sentence purpose for this reader and task."
       crumbs={[{ label: 'Topic' }]}
     />
     <!-- content -->
   </DocsLayout>
   ```
3. Register the page in `DOCS_SECTIONS` in `src/data/docsNavigation.ts`:
   ```typescript
   {
     id: 'new-topic',
     title: 'New Topic Title',
     description: 'Summary of the new topic.',
     path: '/docs/new-topic',
     badge: 'Optional Badge',
     tags: ['tag1', 'tag2'],
   }
   ```
4. Section headings (`<h2>`) automatically receive stable ids and appear in the "On this page" navigation.
   `DocsPageHeader` renders the breadcrumb, the field-manual register (`section` and `badge` from
   `DOCS_SECTIONS`), and the page `<h1>`; use `<h2>` for sections below it.
5. Add global links in the footer only when the page belongs there; the sidebar and guide index derive from
   `DOCS_SECTIONS`.
6. Keep claims verifiable. Check the Rust route/DTO, proto, migration, or Python module before documenting behavior.

There is no content-collection pipeline. Documentation is Astro-native `.astro` content so it can use the shared
`Callout`, `CodeBlock`, and table styles without a second rendering path.

---

## 4. Testing & Verification

Vitest runs in a Node environment from `test/`:

- `docs-navigation.test.ts`: verifies section order, unique paths, search, and adjacent links.
- `docs-toc.test.ts`: verifies heading ids, deduplication, and table-of-contents extraction.
- `workspace-url.test.ts`: verifies workspace URL normalization and link generation.

```bash
bun run test
bun run check
bun run build
```

Do not run tests or builds concurrently with other active implementation workers in a shared checkout.
