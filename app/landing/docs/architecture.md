# Landing & Documentation Architecture

Design, routing, build-time configuration, and isolation properties of `app/landing`.

---

## 1. Architectural Role & Boundary

`app/landing` is an independent **Astro** static application, decoupled from `app/web`:

- `app/web` is the authenticated Nuxt workspace: BFF sessions, SSE streams, workspace pages, and Vue Flow graph views.
- `app/landing` is the public, SEO-oriented landing page and documentation site.
- `app/landing` never imports workspace code and never receives API tokens or session cookies.
- Workspace-root routing is owned by `app/web/pages/index.vue`: authenticated sessions go to `/dashboard`,
  unauthenticated sessions go to `/login`.

The separation keeps the public surface static and cheap while the workspace remains a stateful application.

---

## 2. Build-Time Workspace Handoff

`app/landing/src/data/workspace.ts` resolves the workspace origin from `import.meta.env.PUBLIC_WORKSPACE_URL` and
defaults to `http://localhost:3001`. Astro/Vite inlines public variables during `astro build`.

```typescript
export function getWorkspaceUrl(): string {
  const envUrl = import.meta.env.PUBLIC_WORKSPACE_URL || 'http://localhost:3001';
  return envUrl.replace(/\/+$/, '');
}
```

Consequences:

- A runtime container environment variable does **not** change the built links.
- Change `PUBLIC_WORKSPACE_URL` and rebuild the image (or rebuild the static site) to repoint sign-in and dashboard links.
- `PUBLIC_SITE_URL` is the canonical origin written into Astro metadata.

---

## 3. Rendering and Routing

- `output: 'static'`; every route is prerendered at build time.
- `trailingSlash: 'always'` makes `/docs/setup/` canonical; nginx redirects slashless `/docs/setup` requests with HTTP 308.
- Landing: `/` (`src/pages/index.astro`), composed from the `components/landing/*` sections.
- Documentation: `/docs/` and `/docs/<section>/` under `src/pages/docs/**`, rendered inside `DocsLayout.astro`.
- Navigation data and `canonicalDocPath()` live in `src/data/docsNavigation.ts`; they drive canonical sidebar, breadcrumbs, search, pager, and landing links.
- `DocsLayout.astro` renders the page body once, adds stable ids to section headings (`src/data/docsToc.ts`), and builds the "On this page" navigation from them.
- Interactive behavior is progressive enhancement only: sidebar search filtering, the mobile section toggle, table-of-contents scroll tracking, and code-copy buttons.

---

## 4. Documentation Information Architecture

| Route | Content |
| --- | --- |
| `/docs` | Guide index grouped by candidate, operator, and developer tasks |
| `/docs/prepare` | Create a preparation for one role |
| `/docs/results` | Review match analysis, sources, learning, and practice |
| `/docs/account` | Sign-in, résumé files, and operator privacy questions |
| `/docs/setup` | Prerequisites, secrets, Compose, ports, initial admin |
| `/docs/operations` | Health, logs, backups, upgrades, troubleshooting |
| `/docs/metrics` | User usage views and token routes |
| `/docs/security` | Upload storage, SSRF checks, prompt injection, and PII limits |
| `/docs/auth` | Local sign-in, TOTP, and instance-specific external providers |
| `/docs/workflows` | Workspace preparation runs, events, and diagnosis |
| `/docs/architecture` | Rust API, Python intelligence, gRPC, Redis, SurrealDB, SearXNG |
| `/docs/modules` | Repository map and code ownership |
| `/docs/contributing` | Toolchain, contracts, tests, review flow |

Claims are grounded in the current Rust API, Python worker, protobuf contracts, and migrations. The landing app does
not assert an unimplemented workflow engine or provider feature.

---

## 5. Styling and Design Tokens

- Tailwind CSS v4 through `@tailwindcss/vite`; theme variables and component classes live in `src/styles/global.css`.
- `Literata` for headings, `Source Sans 3` for prose, and `IBM Plex Mono` for labels, code, and identifiers.
- Warm paper surfaces (`#f5f1e8`), graphite ink (`#202923`), rust accent (`#9a4033`), and restrained hairline rules.
- The static build is light-only; there is no theme toggle or dark-mode shipping path.
- No gradients, glass effects, glow, or decorative animation. Motion is limited to the disclosure panel and is disabled under `prefers-reduced-motion`.
