<script setup lang="ts">
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useAuthService } from '~/features/auth/services/auth.service'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import MetricsSummaryCard from '~/components/usage/MetricsSummaryCard.vue'
import { formatDisplayDate } from '~/utils/date'
import {
  PlusCircle,
  Layers,
  FileText,
  Briefcase,
  Workflow,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const { user } = useAuthService()
const { listWorkspacesPage, getWorkspaceStats } = useInterviewService()
const { data: dashboardData, pending, error, refresh: refreshDashboard } = await useAsyncData(
  'dashboard-workspaces',
  async () => {
    const [page, workspaceStats] = await Promise.all([
      listWorkspacesPage({ limit: 5 }),
      getWorkspaceStats(),
    ])
    return { workspaces: page.items, workspaceStats }
  }
)

/**
 * Aggregated workspace counts derived from `dashboardData.workspaceStats`.
 *
 * `active` combines the `pending` and `processing` status buckets.
 * Missing stats degrade to zero.
 *
 * @returns Counts of total, ready, active, and failed workspaces.
 */
const stats = computed(() => {
  const workspaceStats = dashboardData.value?.workspaceStats
  const byStatus = workspaceStats?.by_status ?? {}
  return {
    total: workspaceStats?.total ?? 0,
    ready: byStatus.ready ?? 0,
    active: (byStatus.pending ?? 0) + (byStatus.processing ?? 0),
    failed: byStatus.failed ?? 0,
  }
})

/**
 * Most recent workspaces from the dashboard payload.
 *
 * @returns Up to five workspace summaries, or an empty array before load.
 */
const recentWorkspaces = computed(() => dashboardData.value?.workspaces ?? [])

const shortcuts = [
  { to: '/interviews', icon: Layers, label: 'dashboard.shortcuts.workspaces', detail: 'dashboard.shortcuts.workspacesDesc' },
  { to: '/cvs', icon: FileText, label: 'dashboard.shortcuts.cvLibrary', detail: 'dashboard.shortcuts.cvLibraryDesc' },
  { to: '/applications', icon: Briefcase, label: 'dashboard.shortcuts.applications', detail: 'dashboard.shortcuts.applicationsDesc' },
  { to: '/workflows', icon: Workflow, label: 'dashboard.shortcuts.workflowRuns', detail: 'dashboard.shortcuts.workflowRunsDesc' },
] as const
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('dashboard.title') }}</h1>
        <p class="page-lede">
          {{ $t('dashboard.welcome', { name: user?.name || user?.email || 'Engineer' }) }}
        </p>
      </div>

      <NuxtLink to="/interviews/new" class="primary-action">
        <PlusCircle class="action-icon" aria-hidden="true" />
        <span>{{ $t('dashboard.newWorkspace') }}</span>
      </NuxtLink>
    </header>

    <nav class="index-register" aria-label="Quick links">
      <p class="margin-label">{{ $t('dashboard.shortcuts.workspaces') }}</p>
      <ol>
        <li v-for="(shortcut, index) in shortcuts" :key="shortcut.to">
          <span class="row-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <NuxtLink :to="shortcut.to" class="index-link">
            <component :is="shortcut.icon" class="row-icon" aria-hidden="true" />
            <span class="index-copy">
              <strong>{{ $t(shortcut.label) }}</strong>
              <span>{{ $t(shortcut.detail) }}</span>
            </span>
          </NuxtLink>
        </li>
      </ol>
    </nav>

    <section class="summary-register" aria-labelledby="workspace-summary-title">
      <div class="section-heading">
        <div>
          <h2 id="workspace-summary-title">{{ $t('dashboard.activePreparations') }}</h2>
        </div>
      </div>
      <dl class="summary-grid">
        <div class="summary-cell">
          <dt>{{ $t('dashboard.activeWorkspaces') }}</dt>
          <dd>{{ stats.total }}</dd>
        </div>
        <div class="summary-cell is-verified">
          <dt>{{ $t('dashboard.completedWorkspaces') }}</dt>
          <dd>{{ stats.ready }}</dd>
        </div>
        <div class="summary-cell is-progress">
          <dt>{{ $t('dashboard.analyzing') }}</dt>
          <dd>{{ stats.active }}</dd>
        </div>
        <div class="summary-cell is-gap">
          <dt>{{ $t('dashboard.attentionNeeded') }}</dt>
          <dd>{{ stats.failed }}</dd>
        </div>
      </dl>
    </section>

    <section aria-labelledby="active-preparations-title" class="workspace-register">
      <div class="section-heading">
        <div>
          <h2 id="active-preparations-title">{{ $t('dashboard.activePreparations') }}</h2>
        </div>
        <NuxtLink to="/interviews" class="text-link">
          {{ $t('dashboard.viewAll', { count: stats.total }) }}
        </NuxtLink>
      </div>

      <div v-if="pending" class="loading-register" role="status" aria-busy="true">
        <span class="sr-only">{{ $t('common.loading') }}</span>
        <div v-for="n in 3" :key="n" class="loading-row">
          <span class="loading-line loading-index"></span>
          <span class="loading-line loading-main"></span>
          <span class="loading-line loading-side"></span>
        </div>
      </div>

      <div v-else-if="error" class="state-message state-error" role="alert">
        <div>
          <h3>Workspaces could not be loaded.</h3>
          <p>Check that the backend service is reachable, then retry.</p>
        </div>
        <button type="button" class="text-button" @click="refreshDashboard()">
          {{ $t('common.retry') }}
        </button>
      </div>

      <div v-else-if="!recentWorkspaces.length" class="state-message state-empty">
        <p>{{ $t('dashboard.empty') }}</p>
        <NuxtLink to="/interviews/new" class="text-link">
          {{ $t('dashboard.createFirst') }}
        </NuxtLink>
      </div>

      <ol v-else class="workspace-rows">
        <li
          v-for="(ws, index) in recentWorkspaces"
          :key="ws.id"
          class="workspace-row"
        >
          <span class="row-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="row-main">
            <div class="row-title">
              <NuxtLink
                :to="`/interviews/${encodeURIComponent(ws.id)}/overview`"
                class="row-company"
              >
                {{ ws.company_name }}
              </NuxtLink>
              <StatusBadge :status="ws.status" size="xs" />
            </div>
            <div class="row-meta">
              <span class="row-role">{{ ws.role_title }}</span>
              <span aria-hidden="true" class="meta-sep">/</span>
              <span class="row-level">{{ ws.seniority || 'Level not specified' }}</span>
              <span aria-hidden="true" class="meta-sep">/</span>
              <time :datetime="ws.created_at">{{ formatDisplayDate(ws.created_at) }}</time>
            </div>
          </div>
          <NuxtLink
            :to="`/interviews/${encodeURIComponent(ws.id)}/overview`"
            class="row-action"
          >
            {{ $t('dashboard.openWorkspace') }}
          </NuxtLink>
        </li>
      </ol>
    </section>

    <section class="metrics-register" aria-label="Usage metrics">
      <MetricsSummaryCard />
    </section>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.25rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 {
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.page-lede {
  max-width: 62ch;
  margin-top: 0.35rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
}
.primary-action {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  flex: none;
  min-height: 2.35rem;
  padding: 0.45rem 0.85rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  text-decoration: none;
  font-size: 0.8rem;
  font-weight: 650;
}
.primary-action:hover {
  filter: brightness(1.06);
}
.action-icon { width: 0.95rem; height: 0.95rem; flex: none; }
.margin-label {
  margin-bottom: 0.45rem;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.2 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.section-heading { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; }
.section-heading h2 { font-size: 1rem; line-height: 1.25; font-weight: 600; letter-spacing: -0.01em; color: var(--ink-primary); }
.index-register, .summary-register, .workspace-register { min-width: 0; }
.index-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 0.95rem;
}
.index-register ol {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-canvas);
}
.index-register li {
  display: grid;
  grid-template-columns: 1.6rem minmax(0, 1fr);
  gap: 0.4rem;
  align-items: start;
  padding: 0.65rem 0.75rem;
  border-right: 1px solid var(--border-hairline);
}
.index-register li:last-child { border-right: 0; }
.row-index {
  color: var(--ink-muted);
  font: 600 0.72rem/1.4 var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.index-link {
  display: grid;
  grid-template-columns: 1rem minmax(0, 1fr);
  gap: 0.5rem;
  align-items: start;
  color: var(--ink-primary);
  text-decoration: none;
}
.index-link:hover strong {
  text-decoration: underline;
  text-underline-offset: 3px;
  color: var(--accent-teal);
}
.row-icon { width: 0.95rem; height: 0.95rem; margin-top: 0.12rem; color: var(--accent-teal); }
.index-copy { display: grid; gap: 0.2rem; min-width: 0; }
.index-copy strong { font-size: 0.8125rem; font-weight: 600; color: var(--ink-primary); }
.index-copy span { color: var(--ink-muted); font-size: 0.75rem; line-height: 1.4; }
.summary-grid {
  margin: 0.55rem 0 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  overflow: hidden;
}
.summary-cell {
  display: grid;
  gap: 0.3rem;
  padding: 0.85rem 1rem;
  border-right: 1px solid var(--border-hairline);
}
.summary-cell:last-child { border-right: 0; }
.summary-cell dt {
  color: var(--ink-muted);
  font: 500 0.6875rem/1.3 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.summary-cell dd {
  margin: 0;
  font-size: 1.45rem;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}
.summary-cell.is-verified dd { color: var(--accent-teal); }
.summary-cell.is-progress dd { color: var(--accent-amber); }
.summary-cell.is-gap dd { color: var(--accent-coral); }
.workspace-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 1rem 0;
}
.workspace-register > .section-heading {
  padding-bottom: 0.7rem;
  border-bottom: 1px solid var(--border-hairline);
}
.workspace-rows { margin: 0; padding: 0; list-style: none; }
.workspace-row {
  display: grid;
  grid-template-columns: 2.25rem minmax(0, 1fr) auto;
  gap: 0.75rem;
  align-items: center;
  padding: 0.8rem 0.25rem;
  border-bottom: 1px solid var(--border-hairline);
}
.workspace-row:hover { background: var(--bg-elevated); }
.workspace-row:last-child { border-bottom: 0; }
.row-index { align-self: start; padding-top: 0.2rem; }
.row-main { min-width: 0; display: grid; gap: 0.22rem; }
.row-title { display: flex; align-items: center; gap: 0.5rem; min-width: 0; flex-wrap: wrap; }
.row-company {
  color: var(--ink-primary);
  font-size: 0.92rem;
  font-weight: 600;
  text-decoration: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}
.row-company:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
  color: var(--accent-teal);
}
.row-meta {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
  color: var(--ink-muted);
  font-size: 0.75rem;
  min-width: 0;
}
.row-role { color: var(--ink-secondary); font-weight: 500; }
.row-level { text-transform: capitalize; }
.row-meta time { font-family: var(--font-mono); font-size: 0.6875rem; font-variant-numeric: tabular-nums; }
.meta-sep { color: var(--border-strong); }
.row-action {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex: none;
  padding: 0.35rem 0.6rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}
.row-action:hover {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.loading-register { border-top: 1px solid var(--border-hairline); }
.loading-row {
  display: grid;
  grid-template-columns: 2.25rem minmax(0, 1fr) 6rem;
  gap: 0.85rem;
  align-items: center;
  padding: 0.95rem 0.1rem;
  border-bottom: 1px solid var(--border-hairline);
}
.loading-line {
  height: 0.75rem;
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%);
  background-size: 200% 100%;
  animation: loading-sweep 1.4s ease-in-out infinite;
}
.loading-index { width: 1.4rem; }
.loading-main { width: min(100%, 26rem); }
.loading-side { width: 5rem; justify-self: end; }
.state-message {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  margin: 0.75rem 0;
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.84rem;
}
.state-message h3 { color: var(--ink-primary); font-size: 0.92rem; font-weight: 600; margin-bottom: 0.3rem; }
.state-error {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
.state-error h3 { color: var(--accent-coral); }
.text-link {
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  white-space: nowrap;
}
.text-button {
  border: 0;
  background: none;
  padding: 0;
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.metrics-register :deep(section) {
  border-radius: var(--radius-md);
  border-color: var(--border-hairline);
  box-shadow: none;
  background: var(--bg-panel);
}
.notebook-page :focus-visible {
  outline: 2px solid var(--accent-teal);
  outline-offset: 2px;
}
@keyframes loading-sweep { to { background-position: -200% 0; } }
@media (max-width: 900px) {
  .index-register ol { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .index-register li:nth-child(2n) { border-right: 0; }
  .index-register li:nth-child(-n+2) { border-bottom: 1px solid var(--border-hairline); }
}
@media (max-width: 700px) {
  .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .summary-cell:nth-child(2) { border-right: 0; }
  .summary-cell:nth-child(-n+2) { border-bottom: 1px solid var(--border-hairline); }
  .workspace-row { grid-template-columns: 2rem minmax(0, 1fr); gap: 0.55rem; }
  .row-action { grid-column: 2; justify-self: start; padding-left: 0; min-height: 2.5rem; }
}
@media (max-width: 560px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .page-heading h1 { font-size: 1.35rem; }
  .primary-action { min-height: 44px; }
  .index-register ol { grid-template-columns: minmax(0, 1fr); }
  .index-register li { border-right: 0; border-bottom: 1px solid var(--border-hairline); min-height: 44px; }
  .index-register li:last-child { border-bottom: 0; }
  .summary-grid { grid-template-columns: minmax(0, 1fr); }
  .summary-cell { border-right: 0; border-bottom: 1px solid var(--border-hairline); }
  .summary-cell:last-child { border-bottom: 0; }
  .workspace-row { grid-template-columns: 1.6rem minmax(0, 1fr); padding: 0.7rem 0.1rem; }
  .row-action { min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .loading-line { animation: none; } }
</style>
