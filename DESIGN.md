# Mensetsu Design System

## Product experience
Mensetsu is an evidence-backed technical interview preparation workspace. Candidates compare target role requirements against their résumé, inspect cited company research, follow a prerequisite-ordered study plan, and practice role-specific questions. Operators and developers manage accounts, workflows, and deployments through unified documentation.

## Visual direction
Both the public marketing/docs site (`app/landing`) and the workspace application (`app/web`) share one unified visual language:

- **Light foundation (default across landing, docs, and light workspace):** crisp `#fafafa` canvas, pure `#ffffff` elevated cards with soft shadows, `#f5f4f2` warm neutral soft fills, and `#d9e8f3` sky-mist studio containers (`rounded-[2rem]`–`rounded-[3rem]`) on hero and split-screen auth stages.
- **Workspace dark mode (`app/web` `.dark`):** `#191a1c` canvas, `#232529` card surfaces, `#2c2f34` elevated controls, `#112937` deep studio panel, `#f2f3f5` primary ink, and `#8ab4f8` brand blue. Controlled via a 3-way Appearance selector (`Light / System / Dark`) in the user menu and applied before first paint via `mensetsu.workspace-theme` in `localStorage`.
- **Ink-led actions & disciplined semantics:** primary CTAs are high-contrast full pills (`#262626` charcoal with white text in light mode, `#f2f3f5` alabaster with dark text in dark mode), optionally paired with a circular arrow badge on hero/dashboard anchors. Brand blue (`#185cc0` / `#2b59c3`, soft tint `#e6eefc`) marks active navigation, links, focus rings, and display accents. Cue green (`#2d7a53` / `#dcfae5` / `#04250e` light, `#3fc07a` / `#172a1d` / `#8ce5b2` dark) owns ready, verified, matched, and completed states. Amber (`#b45309`) marks in-progress/caution; crimson (`#c70018` / `#ff6568`) marks study gaps, errors, and destructive actions.

## Shared tokens
- `app/web/assets/css/main.css` owns light and `.dark` CSS custom properties plus shared `.wb-*` primitives.
- `app/landing/src/styles/global.css` mirrors the same light palette (`--rc-*`) for marketing and `/docs`.

| Token (`app/web`) | Light | Dark | Role |
| --- | --- | --- | --- |
| `--bg-canvas` | `#fafafa` | `#191a1c` | Page ground |
| `--bg-panel` | `#ffffff` | `#232529` | Cards, floating rail, popovers |
| `--bg-elevated` | `#f5f4f2` | `#2c2f34` | Soft fills, quotes, hover states |
| `--bg-hero` | `#d9e8f3` | `#112937` | Sculpted hero & split auth studio panel |
| `--bg-active` | `#e6eefc` | `#1f2c47` | Active navigation & selected rows |
| `--border-hairline` | `#ececec` | `rgba(255,255,255,0.08)` | Hairline borders & dividers |
| `--border-strong` | `#d9d9d9` | `rgba(255,255,255,0.16)` | Inputs, outlines, popover borders |
| `--ink-primary` | `#262626` | `#f2f3f5` | Headings & primary copy |
| `--ink-secondary` | `#404040` | `#d4d7dc` | Supporting prose |
| `--ink-muted` | `#595959` | `#9ca3ad` | Labels, metadata, placeholders |
| `--btn-primary-bg` | `#262626` | `#f2f3f5` | Primary pill CTA surface |
| `--brand-blue` / `--accent-teal` | `#185cc0` | `#8ab4f8` | Display accents, active icons, focus ring |
| `--accent-green` | `#2d7a53` | `#3fc07a` | Ready, verified evidence, matched, complete |
| `--accent-amber` | `#b45309` | `#fbbf24` | Processing, pending caution |
| `--accent-coral` | `#c70018` | `#ff6568` | Study gaps, errors, destructive actions |

## Typography & radii
- **Primary & Display:** `Albert Sans` (`400`, `500`, `600`, `700`, `800`), loaded in both `app/landing/src/layouts/Layout.astro` and `app/web/nuxt.config.ts`. Display headlines use tight tracking (`-0.03em` to `-0.04em`) and clear scale contrast; page headers use `clamp(1.6rem, 2.5vw, 2.15rem)` bold.
- **Monospace:** `ui-monospace, "SFMono-Regular", Consolas, monospace` reserved for code blocks, numeric counters, and small uppercase section labels (`tabular-nums`).
- **Radii:** inputs and rows `0.75rem` (`12px`), cards and panels `1rem`–`1.5rem` (`16px`–`24px`), floating sidebar and sculpted hero/auth frames `1.5rem`–`3rem`, buttons and status badges `9999px` (full pills).
- **Elevation:** subtle ambient shadows (`--shadow-low`, `--shadow-float`, `--shadow-media`) paired with hairline borders; motion respects `prefers-reduced-motion`.

## Layout & component patterns
- **Landing & Docs (`app/landing`):** adaptive floating header that morphs into a centered frosted pill on scroll; sculpted `#d9e8f3` sky-mist hero with an illustrative Role Fit preview card and 3-column lower anchor bar; subtle radial-masked architectural grid backdrops on feature/sequence sections; top-lit closing CTA; tinted footer with bold `Mensetsu.` display lockup; unified rounded docs sidebar and callouts.
- **Workspace Shell (`app/web`):** unified `/logo.svg` emblem; `4.25rem` frosted top header with persistent mobile drawer trigger on both `default.vue` and `workspace.vue`; floating rounded `WorkspaceSidebar` (`rounded-3xl`, 4 semantic sections with Lucide icons and visible headings); 50/50 split-screen `auth.vue` with `#d9e8f3` studio panel and elevated white auth card.
- **Data views & states:** every async view keeps explicit loading skeletons, empty guidance, error banners with retry, and WCAG AA contrast across light and dark modes.
