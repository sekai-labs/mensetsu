# Mensetsu Web

Nuxt 4 web client for the Mensetsu workspace.

## Review / demo mode

Demo mode renders the real pages against deterministic in-memory fixtures instead of the backend. It is opt-in and off unless the public runtime flag is explicitly enabled.

```bash
NUXT_PUBLIC_DEMO_MODE=true bun run dev
# production review build
NUXT_PUBLIC_DEMO_MODE=true bun run build
```

The flag is exposed as `runtimeConfig.public.demoMode` (boolean, default `false`). When enabled:

- `server/middleware/demo.ts` intercepts `/api/auth/**` and `/api/backend/**` before any route handler or proxy runs.
- Fixtures in `server/utils/demo-fixtures.ts` serve one coherent workspace (`ws_demo`) and workflow run (`run_demo`): auth, workspaces, match/company/sources/claims, learning path, questions, skills/knowledge graph, workflow runs (graph, agents, tasks, artifacts, logs, events), CVs, profile/settings, usage metrics, and admin pipelines.
- Unknown demo endpoints return `404`; the real backend is never contacted while the flag is on.
- Both event streams (`/api/backend/workflows/runs/run_demo/events` and `/api/backend/workspaces/ws_demo/events`) return a finite `text/event-stream` response so `EventSource` does not hang.
- Demo sessions are cookie-backed: `POST /api/auth/logout` records a `mensetsu_demo_logged_out` cookie so `/api/auth/me` returns `401` and the real login/register pages render; a demo login or registration clears it.
- A fixed `Sample data` chip is shown so captures are not mistaken for production data.

The flag must never be enabled by default. With the flag unset, every demo branch is inert and production auth/proxy paths are unchanged.

## Scripts

```bash
bun run dev        # development server
bun run build      # production build
bun run test       # vitest suite
bunx nuxt typecheck
```
