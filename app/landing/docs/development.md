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

1. Create `src/content/docs/docs/<slug>.mdx` with `title` and `description` frontmatter.
2. Add the page to the Starlight `sidebar` array in `astro.config.mjs`.
3. Use Starlight components such as `Aside`, `Steps`, and `Tabs`; headings receive stable ids and appear in the
   "On this page" navigation automatically.
4. Keep claims verifiable. Check the Rust route/DTO, proto, migration, or Python module before documenting behavior.

Starlight owns documentation layout, routing, search, and table-of-contents rendering; no custom docs layout or
navigation data needs updating.

---

## 4. Testing & Verification

Vitest runs in a Node environment from `test/`:

- `workspace-url.test.ts`: verifies workspace URL normalization and link generation.

```bash
bun run test
bun run check
bun run build
```

Do not run tests or builds concurrently with other active implementation workers in a shared checkout.
