<script setup lang="ts">
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useAuthService } from '~/features/auth/services/auth.service'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import { formatDisplayDate } from '~/utils/date'
import { ArrowRight, Coins, FileText, Plus, Sparkles } from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const { t } = useI18n()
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

const recentWorkspaces = computed(() => dashboardData.value?.workspaces ?? [])

const newWorkspaceLabel = computed(() => t('dashboard.newWorkspace').replace(/^\+\s*/, ''))
</script>

<template>
  <div class="rc-dashboard">
    <section class="dashboard-hero" aria-label="Workspace summary">
      <div class="hero-copy">
        <h1>{{ $t('dashboard.title') }}</h1>
        <p class="hero-lede">
          {{ $t('dashboard.welcome', { name: user?.name || user?.email || 'Engineer' }) }}
        </p>

        <dl class="hero-stats" aria-label="Preparation summary">
          <div class="hero-stat">
            <dt>{{ $t('dashboard.activeWorkspaces') }}</dt>
            <dd>{{ stats.total }}</dd>
          </div>
          <div class="hero-stat is-ready">
            <dt>{{ $t('dashboard.completedWorkspaces') }}</dt>
            <dd>{{ stats.ready }}</dd>
          </div>
          <div class="hero-stat is-progress">
            <dt>{{ $t('dashboard.analyzing') }}</dt>
            <dd>{{ stats.active }}</dd>
          </div>
          <div v-if="stats.failed > 0" class="hero-stat is-gap">
            <dt>{{ $t('dashboard.attentionNeeded') }}</dt>
            <dd>{{ stats.failed }}</dd>
          </div>
        </dl>
      </div>

      <NuxtLink to="/interviews/new" class="rc-primary-pill">
        <span>{{ newWorkspaceLabel }}</span>
        <span class="rc-pill-chip" aria-hidden="true">
          <Plus class="chip-icon" />
        </span>
      </NuxtLink>
    </section>

    <section aria-labelledby="active-preparations-title" class="wb-panel">
      <div class="wb-section-head">
        <h2 id="active-preparations-title">{{ $t('dashboard.activePreparations') }}</h2>
        <NuxtLink to="/interviews" class="text-link">
          {{ $t('dashboard.viewAll', { count: stats.total }) }}
        </NuxtLink>
      </div>

      <div v-if="pending" class="loading-list" role="status" aria-busy="true">
        <span class="sr-only">{{ $t('common.loading') }}</span>
        <div v-for="n in 3" :key="n" class="loading-row">
          <span class="wb-skeleton loading-main" />
          <span class="wb-skeleton loading-side" />
        </div>
      </div>

      <div v-else-if="error" class="state-box state-error" role="alert">
        <div>
          <h3>Workspaces could not be loaded.</h3>
          <p>Check that the backend service is reachable, then retry.</p>
        </div>
        <button type="button" class="wb-btn wb-btn-outline" @click="refreshDashboard()">
          {{ $t('common.retry') }}
        </button>
      </div>

      <div v-else-if="!recentWorkspaces.length" class="state-box state-empty">
        <div class="empty-copy">
          <Sparkles class="empty-icon" aria-hidden="true" />
          <div>
            <h3>{{ $t('dashboard.empty') }}</h3>
            <p>Start with your résumé and target role to build a cited research dossier and study plan.</p>
          </div>
        </div>
        <NuxtLink to="/interviews/new" class="wb-btn wb-btn-primary">
          {{ $t('dashboard.createFirst') }}
        </NuxtLink>
      </div>

      <ul v-else class="workspace-list">
        <li
          v-for="ws in recentWorkspaces"
          :key="ws.id"
          class="workspace-row"
        >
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
              <span aria-hidden="true" class="meta-sep">·</span>
              <span class="row-level">{{ ws.seniority || 'Level not specified' }}</span>
              <span aria-hidden="true" class="meta-sep">·</span>
              <time :datetime="ws.created_at">{{ formatDisplayDate(ws.created_at) }}</time>
            </div>
          </div>

          <NuxtLink
            :to="`/interviews/${encodeURIComponent(ws.id)}/overview`"
            class="wb-btn wb-btn-outline row-action"
          >
            <span>{{ $t('dashboard.openWorkspace').replace(/\s*→$/, '') }}</span>
            <ArrowRight class="action-icon" aria-hidden="true" />
          </NuxtLink>
        </li>
      </ul>
    </section>

    <section v-if="user?.role === 'admin'" class="usage-callout" aria-label="Usage and telemetry">
      <div class="usage-callout-copy">
        <span class="usage-icon-wrap" aria-hidden="true">
          <Coins class="usage-icon" />
        </span>
        <div>
          <h3>{{ $t('navigation.items.tokenUsage') }}</h3>
          <p>{{ $t('dashboard.metrics.accountSubtitle') }}</p>
        </div>
      </div>
      <NuxtLink to="/settings?tab=usage" class="wb-btn wb-btn-outline">
        <span>{{ $t('dashboard.metrics.viewDetail') }}</span>
        <ArrowRight class="action-icon" aria-hidden="true" />
      </NuxtLink>
    </section>

    <section v-else class="usage-callout" aria-label="CV Library">
      <div class="usage-callout-copy">
        <span class="usage-icon-wrap" aria-hidden="true">
          <FileText class="usage-icon" />
        </span>
        <div>
          <h3>{{ $t('navigation.items.cvLibrary') }}</h3>
          <p>Keep your base résumé up to date before launching new role analyses.</p>
        </div>
      </div>
      <NuxtLink to="/cvs" class="wb-btn wb-btn-outline">
        <span>{{ $t('navigation.items.cvLibrary') }}</span>
        <ArrowRight class="action-icon" aria-hidden="true" />
      </NuxtLink>
    </section>
  </div>
</template>

<style scoped>
.rc-dashboard {
  display: grid;
  gap: 1.5rem;
  color: var(--ink-primary);
}

.dashboard-hero {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1.5rem;
  padding: clamp(1.35rem, 2.8vw, 2rem);
  border-radius: 1.5rem;
  background: var(--bg-hero);
}

.hero-copy {
  display: grid;
  gap: 0.55rem;
  min-width: 0;
}

.hero-copy h1 {
  margin: 0;
  font-size: clamp(1.6rem, 2.6vw, 2.2rem);
  font-weight: 750;
  letter-spacing: -0.032em;
  line-height: 1.12;
  color: var(--ink-primary);
}

.hero-lede {
  margin: 0;
  max-width: 58ch;
  font-size: 0.94rem;
  line-height: 1.55;
  color: var(--ink-secondary);
}

.hero-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 1.5rem;
  margin: 0.45rem 0 0;
  padding-top: 0.85rem;
  border-top: 1px solid color-mix(in srgb, var(--brand-blue) 18%, transparent);
}

.hero-stat {
  display: flex;
  align-items: baseline;
  gap: 0.45rem;
}

.hero-stat dt {
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--ink-secondary);
}

.hero-stat dd {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 1.05rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}

.hero-stat.is-ready dd { color: var(--accent-green); }
.hero-stat.is-progress dd { color: var(--accent-amber); }
.hero-stat.is-gap dd { color: var(--accent-coral); }

.rc-primary-pill {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.9rem;
  min-height: 3rem;
  padding: 0.3rem 0.35rem 0.3rem 1.25rem;
  border-radius: var(--radius-pill);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  box-shadow: var(--shadow-low);
  text-decoration: none;
  font-size: 0.9rem;
  font-weight: 600;
  white-space: nowrap;
  transition: background-color 180ms var(--ease-smooth), box-shadow 180ms var(--ease-smooth), transform 160ms var(--ease-smooth);
}

.rc-primary-pill:hover {
  background: var(--btn-primary-hover);
  box-shadow: var(--shadow-float);
  transform: translateY(-1px);
}

.rc-pill-chip {
  display: grid;
  place-items: center;
  width: 2.25rem;
  height: 2.25rem;
  border-radius: 9999px;
  background: var(--btn-primary-fg);
  color: var(--btn-primary-bg);
  flex: none;
}

.chip-icon {
  width: 1rem;
  height: 1rem;
}

.stat-number {
  display: block;
  margin-top: 0.35rem;
  font-size: 1.75rem;
  font-weight: 750;
  line-height: 1;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}

.is-ready .stat-number { color: var(--accent-green); }
.is-progress .stat-number { color: var(--accent-amber); }
.is-gap .stat-number { color: var(--accent-coral); }

.text-link {
  color: var(--brand-blue);
  font-size: 0.84rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}

.text-link:hover {
  text-decoration: underline;
}

.workspace-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.workspace-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.1rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  transition: background-color 150ms ease;
}

.workspace-row:last-child {
  border-bottom: 0;
}

.workspace-row:hover {
  background: var(--bg-elevated);
}

.row-main {
  min-width: 0;
  display: grid;
  gap: 0.3rem;
}

.row-title {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.row-company {
  color: var(--ink-primary);
  font-size: 1.02rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  text-decoration: none;
}

.row-company:hover {
  color: var(--brand-blue);
}

.row-meta {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  flex-wrap: wrap;
  color: var(--ink-muted);
  font-size: 0.84rem;
}

.row-role {
  color: var(--ink-secondary);
  font-weight: 500;
}

.row-level {
  text-transform: capitalize;
}

.row-meta time {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  font-variant-numeric: tabular-nums;
}

.meta-sep {
  color: var(--border-strong);
}

.row-action {
  flex: none;
  font-size: 0.82rem;
}

.action-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.loading-list {
  padding: 0.5rem 1.25rem;
}

.loading-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.loading-row:last-child { border-bottom: 0; }
.loading-main { height: 1rem; width: min(100%, 24rem); }
.loading-side { height: 2rem; width: 7rem; border-radius: var(--radius-pill); }

.state-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  margin: 1.25rem;
  padding: 1.25rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.state-box h3 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.state-box p {
  margin: 0.25rem 0 0;
  font-size: 0.84rem;
  color: var(--ink-muted);
}

.state-error {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
}

.state-error h3,
.state-error p {
  color: var(--accent-coral);
}

.empty-copy {
  display: flex;
  align-items: center;
  gap: 0.85rem;
}

.empty-icon {
  width: 1.35rem;
  height: 1.35rem;
  color: var(--brand-blue);
  flex: none;
}

.usage-callout {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 1.1rem 1.25rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
}

.usage-callout-copy {
  display: flex;
  align-items: center;
  gap: 0.9rem;
}

.usage-icon-wrap {
  display: grid;
  place-items: center;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: var(--radius-md);
  background: var(--bg-active);
  color: var(--brand-blue);
  flex: none;
}

.usage-icon {
  width: 1.1rem;
  height: 1.1rem;
}

.usage-callout h3 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.usage-callout p {
  margin: 0.15rem 0 0;
  font-size: 0.84rem;
  color: var(--ink-muted);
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

@media (max-width: 640px) {
  .workspace-row {
    flex-direction: column;
    align-items: flex-start;
  }
  .row-action {
    width: 100%;
  }
  .rc-primary-pill {
    width: 100%;
  }
}
</style>
