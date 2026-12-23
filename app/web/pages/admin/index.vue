<script setup lang="ts">
import { computed } from 'vue'
import { Coins, Cpu, SlidersHorizontal, Workflow, ShieldCheck, ArrowRight } from 'lucide-vue-next'
import { useApiClient } from '~/services/api.client'
import { useAdminService } from '~/features/admin/services/admin.service'
import { useUsageService } from '~/features/usage/services/usage.service'
import AppButton from '~/components/ui/AppButton.vue'
import AppTable from '~/components/ui/AppTable.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'

definePageMeta({
  layout: 'admin',
})

const { request } = useApiClient()
const { listPipelines } = useAdminService()
const { getTokenUsagePage } = useUsageService()

interface AdminProvider {
  provider_key: string
  name: string
  is_enabled: boolean
  has_key: boolean
  allowed_models: string[]
}

interface SystemConfigMap {
  MAX_CONCURRENT_AGENTS?: number
  MAX_CONCURRENT_AGENTS_PER_RUN?: number
  LLM_MAX_INFLIGHT?: number
  ACTIVE_SEARCH_PROVIDER?: string
}

const [
  { data: pipelinesData, error: pipelinesError, pending: pipelinesPending, refresh: refreshPipelines },
  { data: providersData, error: providersError, pending: providersPending, refresh: refreshProviders },
  { data: configData, error: configError, pending: configPending, refresh: refreshConfig },
  { data: usageData, error: usageError, pending: usagePending, refresh: refreshUsage },
] = await Promise.all([
  useAsyncData('admin-overview-pipelines', () => listPipelines()),
  useAsyncData('admin-overview-providers', () => request<AdminProvider[]>('/api/v1/admin/providers')),
  useAsyncData('admin-overview-config', () => request<SystemConfigMap>('/api/v1/admin/settings')),
  useAsyncData('admin-overview-usage', () => getTokenUsagePage({ limit: 1 }, true)),
])

const isLoading = computed(() =>
  pipelinesPending.value || providersPending.value || configPending.value || usagePending.value
)
const firstError = computed(() =>
  pipelinesError.value || providersError.value || configError.value || usageError.value
)
const refreshAll = async () => {
  await Promise.all([refreshPipelines(), refreshProviders(), refreshConfig(), refreshUsage()])
}

const enabledProvidersCount = computed(() =>
  (providersData.value || []).filter((p) => p.is_enabled).length
)
const totalProvidersCount = computed(() => (providersData.value || []).length)
const recentPipelines = computed(() => (pipelinesData.value?.pipelines || []).slice(0, 5))
const totalTokens = computed(() => usageData.value?.totals?.total_tokens ?? 0)
const totalRequests = computed(() => usageData.value?.totals?.request_count ?? 0)

const formatNumber = (val: number) => new Intl.NumberFormat().format(val)
</script>

<template>
  <div class="admin-overview">
    <header class="page-head">
      <div>
        <h1>Admin Dashboard</h1>
        <p class="page-subtitle">Platform telemetry, model providers, guardrails, and pipeline operations.</p>
      </div>
      <div class="head-actions">
        <AppButton to="/admin/users" variant="outline" size="sm">Users &amp; access</AppButton>
        <AppButton to="/admin/settings" variant="outline" size="sm">System &amp; guardrails</AppButton>
        <AppButton to="/admin/models" variant="primary" size="sm">Configure models</AppButton>
      </div>
    </header>

    <div v-if="firstError" class="admin-error-banner" role="alert">
      <div>
        <strong>Some platform telemetry could not be loaded.</strong>
        <p>{{ firstError.message || 'Check backend connectivity and try again.' }}</p>
      </div>
      <AppButton variant="outline" size="sm" @click="refreshAll">Retry</AppButton>
    </div>

    <section class="kpi-grid" aria-label="Platform summary">
      <NuxtLink to="/admin/tokens" class="kpi-card">
        <div class="kpi-top">
          <span class="kpi-label">Org token usage</span>
          <Coins class="kpi-icon" aria-hidden="true" />
        </div>
        <strong class="kpi-value">{{ usagePending ? '—' : formatNumber(totalTokens) }}</strong>
        <span class="kpi-meta">{{ usagePending ? 'Loading…' : `${formatNumber(totalRequests)} logged requests` }}</span>
      </NuxtLink>

      <NuxtLink to="/admin/models" class="kpi-card">
        <div class="kpi-top">
          <span class="kpi-label">LLM providers</span>
          <Cpu class="kpi-icon" aria-hidden="true" />
        </div>
        <strong class="kpi-value">{{ providersPending ? '—' : `${enabledProvidersCount} / ${totalProvidersCount}` }}</strong>
        <span class="kpi-meta">Enabled model providers</span>
      </NuxtLink>

      <NuxtLink to="/admin/settings" class="kpi-card">
        <div class="kpi-top">
          <span class="kpi-label">Guardrails</span>
          <SlidersHorizontal class="kpi-icon" aria-hidden="true" />
        </div>
        <strong class="kpi-value">{{ configPending ? '—' : `${configData?.LLM_MAX_INFLIGHT ?? '-'} inflight` }}</strong>
        <span class="kpi-meta">
          {{ configData?.MAX_CONCURRENT_AGENTS ?? '-' }} global / {{ configData?.MAX_CONCURRENT_AGENTS_PER_RUN ?? '-' }} per-run agents
        </span>
      </NuxtLink>

      <NuxtLink to="/admin/pipelines" class="kpi-card">
        <div class="kpi-top">
          <span class="kpi-label">Search provider</span>
          <ShieldCheck class="kpi-icon" aria-hidden="true" />
        </div>
        <strong class="kpi-value is-mono">{{ configPending ? '—' : (configData?.ACTIVE_SEARCH_PROVIDER || 'searxng') }}</strong>
        <span class="kpi-meta">Active research engine</span>
      </NuxtLink>
    </section>

    <section class="recent-section" aria-labelledby="recent-pipelines-title">
      <div class="section-head">
        <div>
          <h2 id="recent-pipelines-title">Recent pipelines</h2>
          <p>Latest candidate workspace research pipelines across the platform.</p>
        </div>
        <AppButton to="/admin/pipelines" variant="ghost" size="sm">
          <span>View all</span>
          <ArrowRight class="btn-icon" aria-hidden="true" />
        </AppButton>
      </div>

      <div v-if="isLoading && recentPipelines.length === 0" class="empty-box" role="status">
        <span>Loading recent pipelines…</span>
      </div>

      <div v-else-if="recentPipelines.length === 0" class="empty-box">
        <Workflow class="empty-icon" aria-hidden="true" />
        <span>No pipeline runs recorded yet.</span>
      </div>

      <AppTable v-else aria-label="Recent pipelines">
        <table>
          <thead>
            <tr>
              <th scope="col">Company</th>
              <th scope="col">Role</th>
              <th scope="col">Status</th>
              <th scope="col">Phase</th>
              <th scope="col" class="is-numeric">Progress</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in recentPipelines" :key="p.workspace_id">
              <td class="font-semibold">{{ p.company_name }}</td>
              <td>{{ p.role_title }}</td>
              <td><StatusBadge :status="p.status" size="xs" :show-dot="true" /></td>
              <td class="is-mono">{{ p.current_phase }}</td>
              <td class="is-numeric">{{ p.progress_percent }}%</td>
              <td>
                <AppButton :to="`/admin/pipelines/${encodeURIComponent(p.workspace_id)}`" variant="outline" size="xs">
                  Inspect
                </AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </AppTable>
    </section>
  </div>
</template>

<style scoped>
.admin-overview {
  display: grid;
  gap: 1.5rem;
}

.admin-error-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 0.9rem 1.1rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-md);
  background: var(--accent-coral-dim);
  color: var(--ink-primary);
}

.admin-error-banner p {
  margin: 0.2rem 0 0;
  font-size: 0.84rem;
  color: var(--ink-secondary);
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.page-head h1 {
  margin: 0;
  font-size: 1.5rem;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.page-subtitle {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(13.5rem, 1fr));
  gap: 0.85rem;
}

.kpi-card {
  display: grid;
  gap: 0.35rem;
  padding: 1rem 1.1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  text-decoration: none;
  color: inherit;
  transition: border-color 140ms ease, background-color 140ms ease;
}

.kpi-card:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}

.kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.kpi-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink-muted);
}

.kpi-icon {
  width: 0.95rem;
  height: 0.95rem;
  color: var(--brand-blue);
}

.kpi-value {
  font-size: 1.35rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}

.kpi-value.is-mono {
  font-family: var(--font-mono);
  font-size: 1.1rem;
}

.kpi-meta {
  font-size: 0.75rem;
  color: var(--ink-muted);
}

.recent-section {
  display: grid;
  gap: 0.85rem;
}

.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
}

.section-head h2 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 650;
}

.section-head p {
  margin: 0.2rem 0 0;
  color: var(--ink-muted);
  font-size: 0.82rem;
}

.btn-icon {
  width: 0.85rem;
  height: 0.85rem;
}

.is-mono {
  font-family: var(--font-mono);
  font-size: 0.76rem;
}

.empty-box {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 1.25rem;
  border: 1px dashed var(--border-hairline);
  border-radius: var(--radius-md);
  color: var(--ink-muted);
  font-size: 0.85rem;
}

.empty-icon {
  width: 1rem;
  height: 1rem;
}
</style>
