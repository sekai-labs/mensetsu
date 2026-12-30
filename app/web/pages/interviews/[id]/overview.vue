<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useWorkspaceShell } from '~/composables/useWorkspaceShell'
import { buildRoleFitLedgerRows } from '~/features/interviews/utils/interview.util'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import type { MatchAnalysisResponse } from '~/features/interviews/models/interview.model'
import { useI18n } from 'vue-i18n'
import AppButton from '~/components/ui/AppButton.vue'
import AppChart, { type ChartSeries } from '~/components/ui/AppChart.vue'
import AppDataTable, { type DataTableColumn } from '~/components/ui/AppDataTable.vue'
import AppFilterBar, { type FilterFieldConfig } from '~/components/ui/AppFilterBar.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import {
  BookOpen,
  Clock,
  CheckCircle2,
  ArrowRight,
  ExternalLink,
  Target,
  RefreshCw,
  Building2,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const { t } = useI18n()
const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceMatch, getWorkspaceCompany, getWorkspaceSources, updateWorkspaceObjective } = useInterviewService()

// Workspace data comes from the layout so this page does not fetch it again.
const workspaceShell = useWorkspaceShell()
const ws = workspaceShell.workspace
const pendingWs = workspaceShell.workspacePending
const errorWs = workspaceShell.workspaceError
const refreshWs = workspaceShell.refreshWorkspace
const { data: match, pending: pendingMatch, error: matchError, refresh: refreshMatch } = await useAsyncData<MatchAnalysisResponse>(
  () => `match-overview-${workspaceId.value}`,
  () => getWorkspaceMatch(workspaceId.value),
  { watch: [workspaceId] },
)
const { data: company, pending: pendingCompany, error: companyError, refresh: refreshCompany } = await useAsyncData(
  () => `company-overview-${workspaceId.value}`,
  () => getWorkspaceCompany(workspaceId.value),
  { watch: [workspaceId] },
)
const { data: sourcePage, pending: pendingSources, error: sourcesError, refresh: refreshSources } = await useAsyncData(
  () => `sources-overview-${workspaceId.value}`,
  () => getWorkspaceSources(workspaceId.value, { limit: 20 }),
  { watch: [workspaceId] },
)

const isForbidden = computed(() => {
  const error = errorWs.value as { statusCode?: number; status?: number } | null
  return error?.statusCode === 403 || error?.status === 403
})
const citations = computed(() => sourcePage.value?.items ?? [])
const evidenceRows = computed(() => match.value ? buildRoleFitLedgerRows(match.value) : [])

const roleFitFilter = ref<'all' | 'supported' | 'gap'>('all')
const roleFitSearch = ref('')
const roleFitSortBy = ref<'default' | 'label' | 'state'>('default')
const roleFitSortDir = ref<'asc' | 'desc'>('asc')
const roleFitPage = ref(1)
const roleFitPageSize = 6

const roleFitCounts = computed(() => {
  const rows = evidenceRows.value
  const supported = rows.filter((r) => r.state === 'supported').length
  const gap = rows.filter((r) => r.state === 'gap').length
  return { all: rows.length, supported, gap }
})

const filteredRoleFitRows = computed(() => {
  let rows = evidenceRows.value
  if (roleFitFilter.value !== 'all') {
    rows = rows.filter((r) => r.state === roleFitFilter.value)
  }
  const q = roleFitSearch.value.trim().toLowerCase()
  if (q) {
    rows = rows.filter(
      (r) =>
        r.label.toLowerCase().includes(q) ||
        r.requirement.toLowerCase().includes(q) ||
        (r.candidateEvidence || '').toLowerCase().includes(q) ||
        (r.assessment || '').toLowerCase().includes(q),
    )
  }
  if (roleFitSortBy.value !== 'default') {
    const dir = roleFitSortDir.value === 'asc' ? 1 : -1
    rows = [...rows].sort((a, b) => {
      if (roleFitSortBy.value === 'label') {
        return a.label.localeCompare(b.label) * dir
      }
      return a.state.localeCompare(b.state) * dir
    })
  }
  return rows
})

const roleFitTotalPages = computed(() => Math.max(1, Math.ceil(filteredRoleFitRows.value.length / roleFitPageSize)))
const paginatedRoleFitRows = computed(() => {
  const safePage = Math.min(roleFitPage.value, roleFitTotalPages.value)
  const start = (safePage - 1) * roleFitPageSize
  return filteredRoleFitRows.value.slice(start, start + roleFitPageSize)
})
const roleFitRangeLabel = computed(() => {
  const total = filteredRoleFitRows.value.length
  if (!total) return '0 of 0'
  const safePage = Math.min(roleFitPage.value, roleFitTotalPages.value)
  const start = (safePage - 1) * roleFitPageSize + 1
  const end = Math.min(safePage * roleFitPageSize, total)
  return `${start}–${end} of ${total}`
})

const toggleRoleFitSort = (column: 'label' | 'state') => {
  if (roleFitSortBy.value === column) {
    roleFitSortDir.value = roleFitSortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    roleFitSortBy.value = column
    roleFitSortDir.value = 'asc'
  }
  roleFitPage.value = 1
}

watch([roleFitFilter, roleFitSearch], () => {
  roleFitPage.value = 1
})

const matchPercent = computed(() => match.value ? Math.round(match.value.overall_match_ratio * 100) : null)
const nextStudyAction = computed(() => {
  const gap = match.value?.gaps?.[0]
  return gap ? { title: gap.skill, detail: gap.recommended_focus } : null
})

const showObjectiveModal = ref(false)
const objectiveInput = ref('')
const isSavingObjective = ref(false)
const objectiveError = ref('')
const objectiveSaved = ref(false)
const objectiveTrigger = ref<HTMLElement | null>(null)
const objectiveInputEl = ref<HTMLTextAreaElement | null>(null)
const savedObjective = computed(() => ws.value?.current_objective ?? '')
const objectiveDirty = computed(() => objectiveInput.value.trim() !== savedObjective.value.trim())

watch(showObjectiveModal, async (open) => {
  if (open) {
    objectiveInput.value = savedObjective.value
    objectiveError.value = ''
    await nextTick()
    objectiveInputEl.value?.focus()
  } else {
    await nextTick()
    objectiveTrigger.value?.focus()
  }
})
watch(workspaceId, () => {
  showObjectiveModal.value = false
  objectiveError.value = ''
})

const closeObjectiveModal = () => { if (!isSavingObjective.value) showObjectiveModal.value = false }

const handleSaveObjective = async () => {
  if (!objectiveDirty.value || !objectiveInput.value.trim()) return
  isSavingObjective.value = true
  objectiveError.value = ''
  objectiveSaved.value = false
  try {
    await updateWorkspaceObjective(workspaceId.value, objectiveInput.value.trim())
    objectiveSaved.value = true
    await refreshWs()
    showObjectiveModal.value = false
  } catch (error: unknown) {
    const apiError = error as { data?: { error?: { message?: string } }; message?: string }
    objectiveError.value = apiError?.data?.error?.message || apiError?.message || 'Could not update the preparation focus. Try again.'
  } finally {
    isSavingObjective.value = false
  }
}

const retryOverview = async () => {
  await Promise.all([refreshWs(), refreshMatch(), refreshCompany(), refreshSources()])
}
const retryResearch = async () => {
  await Promise.all([refreshCompany(), refreshSources()])
}
const retryMatch = async () => {
  await refreshMatch()
}
const sourceCount = computed(() => sourcePage.value?.total_count ?? citations.value.length)

const roleFitColumns = computed<DataTableColumn[]>(() => [
  { key: 'label', label: t('overview.requirement'), sortable: true, width: '30%' },
  { key: 'candidateEvidence', label: t('overview.candidateEvidence'), width: '42%' },
  { key: 'state', label: t('overview.assessment'), sortable: true, width: '28%' },
])

const roleFitFilterFields = computed<FilterFieldConfig[]>(() => [
  {
    key: 'state',
    label: 'Status',
    type: 'chips',
    options: [
      { label: 'All', value: 'all', count: roleFitCounts.value.all },
      { label: 'Supported', value: 'supported', count: roleFitCounts.value.supported },
      { label: 'Study Gaps', value: 'gap', count: roleFitCounts.value.gap },
    ],
  },
])

const roleFitFilterModel = computed<Record<string, string>>({
  get: () => ({ state: roleFitFilter.value }),
  set: (val) => {
    const next = val.state
    roleFitFilter.value = next === 'supported' || next === 'gap' ? next : 'all'
  },
})

const roleFitChartSeries = computed<ChartSeries[]>(() => [
  {
    id: 'role-fit-breakdown',
    label: 'Requirements',
    color: 'var(--brand-blue)',
    data: [
      {
        label: t('overview.supported'),
        value: roleFitCounts.value.supported,
        color: 'var(--accent-green)',
        meta: roleFitCounts.value.all
          ? `${Math.round((roleFitCounts.value.supported / roleFitCounts.value.all) * 100)}%`
          : '0%',
      },
      {
        label: t('overview.studyGap'),
        value: roleFitCounts.value.gap,
        color: 'var(--accent-amber)',
        meta: roleFitCounts.value.all
          ? `${Math.round((roleFitCounts.value.gap / roleFitCounts.value.all) * 100)}%`
          : '0%',
      },
    ],
  },
])
</script>

<template>
  <div class="overview-flow">
    <section v-if="isForbidden" class="wb-state wb-state-error" role="alert">
      <h2>{{ t('overview.accessDenied') }}</h2>
      <p>{{ t('overview.noDataOrActions') }}</p>
      <NuxtLink to="/interviews" class="text-link">{{ t('overview.returnToWorkspaces') }}</NuxtLink>
    </section>

    <section v-else-if="errorWs" class="wb-state wb-state-error" role="alert">
      <h2>{{ t('overview.failedToLoad') }}</h2>
      <p>{{ t('overview.retryMessage') }}</p>
      <AppButton variant="outline" size="sm" @click="retryOverview">
        <RefreshCw class="btn-icon" aria-hidden="true" />
        <span>{{ t('common.retry') }}</span>
      </AppButton>
    </section>

    <section v-else-if="pendingWs" class="overview-loading" aria-label="Loading workspace overview" aria-busy="true">
      <div class="wb-skeleton loading-line w-1/3" />
      <div class="wb-skeleton loading-register" />
      <div class="wb-skeleton loading-line w-1/2" />
    </section>

    <template v-else-if="ws">
      <section class="overview-hero" aria-label="Workspace readiness">
        <div class="hero-main">
          <div class="hero-title-row">
            <StatusBadge :status="ws.status || 'pending'" size="sm" :show-dot="true" />
            <button
              ref="objectiveTrigger"
              type="button"
              class="hero-focus-btn"
              aria-haspopup="dialog"
              @click="showObjectiveModal = true"
            >
              <Target class="btn-icon" aria-hidden="true" />
              <span>{{ t('overview.updateFocus') }}</span>
            </button>
          </div>

          <h1>{{ t('overview.title', { company: ws.company_name || t('overview.companyFallback') }) }}</h1>
          <p class="hero-subtitle">{{ t('overview.subtitle', { role: ws.role_title || t('overview.roleFallback') }) }}</p>

          <dl class="hero-metrics" aria-label="Workspace details">
            <div class="hero-metric">
              <dt>{{ t('overview.matchAlignment') }}</dt>
              <dd>{{ pendingMatch ? '…' : matchPercent != null ? `${matchPercent}%` : '—' }}</dd>
            </div>
            <div class="hero-metric">
              <dt>{{ t('overview.factProgress') }}</dt>
              <dd>
                {{ ws.progress_percent }}%
                <small class="phase-note">{{ ws.current_phase?.replaceAll('_', ' ') || t('overview.preparing') }}</small>
              </dd>
            </div>
            <div class="hero-metric">
              <dt>{{ t('overview.factSources') }}</dt>
              <dd>{{ pendingSources ? '…' : sourceCount }}</dd>
            </div>
          </dl>
        </div>

        <div class="hero-next-card">
          <template v-if="nextStudyAction">
            <strong class="next-title">{{ nextStudyAction.title }}</strong>
            <p class="next-detail">{{ nextStudyAction.detail }}</p>
            <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="wb-btn wb-btn-primary next-cta">
              <span>{{ t('navigation.items.learning') }}</span>
              <ArrowRight class="btn-icon" aria-hidden="true" />
            </NuxtLink>
          </template>
          <template v-else>
            <strong class="next-title">{{ t('overview.prepareNext') }}</strong>
            <p class="next-detail">{{ t('overview.studyActionUnavailable') }}</p>
            <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/questions`" class="wb-btn wb-btn-primary next-cta">
              <span>{{ t('navigation.items.questions') }}</span>
              <ArrowRight class="btn-icon" aria-hidden="true" />
            </NuxtLink>
          </template>
        </div>
      </section>

      <section v-if="objectiveSaved" class="wb-state wb-state-success" role="status">
        {{ t('overview.focusSaved') }}
      </section>

      <section class="wb-panel" aria-labelledby="evidence-title">
        <div class="wb-section-head">
          <div>
            <h2 id="evidence-title">{{ t('overview.evidenceTitle') }}</h2>
            <p class="section-subcopy">Filter, sort, and inspect how your resume aligns with role requirements.</p>
          </div>
          <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/match`" class="text-link">
            View full comparison →
          </NuxtLink>
        </div>

        <div v-if="pendingMatch" class="comparison-loading" :aria-label="t('overview.loadingAnalysis')" aria-busy="true">
          <div v-for="n in 3" :key="n" class="wb-skeleton loading-row" />
        </div>
        <div v-else-if="matchError" class="state-inline" role="alert">
          <span>{{ t('overview.matchUnavailable') }}</span>
          <button type="button" class="text-link" @click="retryMatch">{{ t('common.retry') }}</button>
        </div>
        <div v-else-if="!evidenceRows.length" class="state-inline">
          <span>{{ t('overview.analysisNotReady') }}</span>
        </div>
        <template v-else>
          <AppChart
            title="Role fit distribution"
            type="horizontal-bar"
            :allow-type-toggle="false"
            :show-legend="false"
            embedded
            :hbar-max="roleFitCounts.all || 1"
            :series="roleFitChartSeries"
          />

          <AppFilterBar
            v-model="roleFitFilterModel"
            v-model:search="roleFitSearch"
            :filters="roleFitFilterFields"
            search-placeholder="Filter requirements or evidence…"
            :result-count="filteredRoleFitRows.length"
            result-label="requirements"
            embedded
          />

          <AppDataTable
            :columns="roleFitColumns"
            :rows="filteredRoleFitRows"
            row-key="id"
            :aria-label="t('overview.evidenceTitle')"
            client-sort
            embedded
            v-model:page="roleFitPage"
            :page-size="roleFitPageSize"
            empty-title="No matching requirements"
            empty-text="No role-fit entries match your current filter."
          >
            <template #cell-label="{ row }">
              <div class="req-copy">
                <strong class="evidence-code">{{ row.label }}</strong>
                <span class="requirement-detail">{{ row.requirement }}</span>
              </div>
            </template>

            <template #cell-candidateEvidence="{ row }">
              <span v-if="row.candidateEvidence" class="evidence-text">{{ row.candidateEvidence }}</span>
              <span v-else class="evidence-missing">{{ t('overview.noCandidateEvidence') }}</span>
            </template>

            <template #cell-state="{ row }">
              <div class="assessment-top">
                <span class="assessment-pill" :data-state="row.state">
                  <span aria-hidden="true">{{ row.state === 'supported' ? '✓' : '!' }}</span>
                  <span>{{ row.state === 'supported' ? t('overview.supported') : t('overview.studyGap') }}</span>
                </span>
                <NuxtLink
                  v-if="row.state === 'gap'"
                  :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`"
                  class="gap-study-link"
                >
                  Study →
                </NuxtLink>
              </div>
              <p v-if="row.assessment" class="assessment-focus">{{ row.assessment }}</p>
            </template>
          </AppDataTable>
        </template>
      </section>

      <section class="wb-panel" aria-labelledby="research-title">
        <div class="wb-section-head">
          <div class="research-head-copy">
            <h2 id="research-title">{{ t('overview.companyResearch') }}</h2>
            <span class="register-count">{{ sourceCount }}</span>
          </div>
          <div class="research-head-links">
            <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/company`" class="text-link">
              Company dossier →
            </NuxtLink>
            <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/sources`" class="text-link">
              {{ t('overview.openSourceRegister') }} →
            </NuxtLink>
          </div>
        </div>

        <div v-if="company?.overview" class="company-brief-strip">
          <Building2 class="btn-icon brief-icon" aria-hidden="true" />
          <p class="company-brief-text">{{ company.overview }}</p>
        </div>

        <div v-if="pendingCompany || pendingSources" class="register-loading" aria-busy="true">
          <div v-for="n in 3" :key="n" class="wb-skeleton loading-row" />
        </div>
        <div v-else-if="companyError || sourcesError" class="state-inline" role="alert">
          <span>{{ t('overview.researchUnavailable') }}</span>
          <button type="button" class="text-link" @click="retryResearch()">{{ t('common.retry') }}</button>
        </div>
        <div v-else-if="!citations.length" class="state-inline">
          {{ t('overview.noCitations') }}
        </div>
        <ul v-else class="source-list">
          <li v-for="source in citations" :key="source.id || source.source_url" class="source-row">
            <a
              v-if="safeExternalHttpUrl(source.source_url)"
              :href="safeExternalHttpUrl(source.source_url)"
              target="_blank"
              rel="noopener noreferrer"
              class="source-link"
            >
              <strong>
                {{ source.title }}
                <ExternalLink class="ext-icon" aria-hidden="true" />
              </strong>
              <span>
                {{ source.domain || source.source_url }}
                <template v-if="source.confidence != null"> · {{ Math.round(source.confidence * 100) }}%</template>
              </span>
            </a>
          </li>
        </ul>
      </section>
    </template>

    <div
      v-if="!isForbidden && showObjectiveModal"
      class="objective-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="objective-dialog-title"
      aria-describedby="objective-dialog-description"
      @click.self="closeObjectiveModal"
      @keydown.esc="closeObjectiveModal"
    >
      <form class="objective-sheet" @submit.prevent="handleSaveObjective">
        <h2 id="objective-dialog-title">{{ t('overview.updateModalTitle') }}</h2>
        <p id="objective-dialog-description">{{ t('overview.updateModalDesc') }}</p>
        <label for="workspace-objective">{{ t('overview.objectiveLabel') }}</label>
        <textarea
          id="workspace-objective"
          ref="objectiveInputEl"
          v-model="objectiveInput"
          rows="4"
          class="wb-textarea"
          :disabled="isSavingObjective"
        />
        <p v-if="objectiveError" class="state-error-text" role="alert">{{ objectiveError }}</p>
        <div class="form-actions">
          <AppButton variant="outline" size="sm" type="button" :disabled="isSavingObjective" @click="closeObjectiveModal">
            {{ t('common.cancel') }}
          </AppButton>
          <AppButton variant="primary" size="sm" type="submit" :disabled="!objectiveDirty || !objectiveInput.trim() || isSavingObjective" :loading="isSavingObjective">
            <span>{{ isSavingObjective ? t('common.loading') : t('common.save') }}</span>
          </AppButton>
        </div>
      </form>
    </div>
  </div>
</template>

<style scoped>
.overview-flow {
  display: grid;
  gap: 1.5rem;
  min-width: 0;
}

.overview-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(17rem, 22rem);
  gap: 1.5rem;
  align-items: center;
  padding: clamp(1.35rem, 2.8vw, 2rem);
  border-radius: 1.5rem;
  background: var(--bg-hero);
}

.hero-main {
  display: grid;
  gap: 0.55rem;
  min-width: 0;
}

.hero-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
}

.hero-focus-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.65rem;
  border: 1px solid color-mix(in srgb, var(--brand-blue) 22%, transparent);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}

.hero-focus-btn:hover {
  border-color: var(--brand-blue);
  color: var(--brand-blue);
}

.hero-main h1 {
  margin: 0;
  font-size: clamp(1.55rem, 2.5vw, 2.15rem);
  font-weight: 750;
  letter-spacing: -0.032em;
  line-height: 1.12;
  color: var(--ink-primary);
}

.hero-subtitle {
  margin: 0;
  font-size: 0.94rem;
  line-height: 1.55;
  color: var(--ink-secondary);
}

.hero-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 2rem;
  margin: 0.4rem 0 0;
  padding-top: 0.85rem;
  border-top: 1px solid color-mix(in srgb, var(--brand-blue) 18%, transparent);
}

.hero-metric dt {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--ink-secondary);
}

.hero-metric dd {
  margin: 0.15rem 0 0;
  font-family: var(--font-mono);
  font-size: 1.15rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}

.hero-next-card {
  padding: 1.15rem 1.25rem;
  border-radius: 1.1rem;
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
  display: grid;
  gap: 0.55rem;
}

.research-head-copy {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
}

.research-head-links {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1rem;
}

.company-brief-strip {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.brief-icon {
  margin-top: 0.15rem;
  color: var(--brand-blue);
}

.source-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.source-row {
  padding: 0.85rem 1.25rem;
  border-top: 1px solid var(--border-hairline);
}

.source-row:first-child {
  border-top: 0;
}

@media (max-width: 960px) {
  .overview-hero {
    grid-template-columns: minmax(0, 1fr);
  }
}

.heading-actions {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  flex-wrap: wrap;
}

.btn-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.overview-kpis {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.9rem;
}

.kpi-icon-wrap {
  display: grid;
  place-items: center;
  width: 2.35rem;
  height: 2.35rem;
  border-radius: var(--radius-md);
  flex: none;
}

.kpi-icon-wrap.is-green {
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.kpi-icon-wrap.is-blue {
  background: var(--bg-active);
  color: var(--brand-blue);
}

.fact-icon {
  width: 1.05rem;
  height: 1.05rem;
}

.phase-note {
  font-size: 0.76rem;
  font-weight: 500;
  color: var(--ink-muted);
  margin-left: 0.3rem;
}

.comparison-table-wrap {
  overflow-x: auto;
}

.comparison-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 0.875rem;
  line-height: 1.55;
}

.comparison-table thead th {
  padding: 0.75rem 1.15rem;
  background: var(--bg-elevated);
  border-bottom: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.ledger-row {
  border-bottom: 1px solid var(--border-hairline);
  transition: background-color 140ms ease;
}

.ledger-row:last-child { border-bottom: 0; }
.ledger-row:hover { background: var(--bg-elevated); }

.req-cell,
.evidence-cell,
.assessment-cell {
  padding: 1rem 1.15rem;
  vertical-align: top;
}

.req-copy {
  display: grid;
  gap: 0.2rem;
  min-width: 0;
}

.evidence-code {
  display: block;
  font-weight: 700;
  font-size: 0.92rem;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

.requirement-detail {
  display: block;
  font-size: 0.8rem;
  font-weight: 400;
  color: var(--ink-muted);
  line-height: 1.45;
}

.evidence-text {
  color: var(--ink-secondary);
}

.mobile-col-label {
  display: none;
  margin-bottom: 0.25rem;
  font-family: var(--font-mono);
  font-size: 0.65rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.assessment-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.65rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green-ink);
  font-size: 0.74rem;
  font-weight: 700;
  white-space: nowrap;
}

.assessment-pill[data-state="gap"] {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.assessment-focus {
  margin: 0.45rem 0 0;
  font-size: 0.8rem;
  line-height: 1.45;
  color: var(--ink-secondary);
}

.overview-inspector {
  position: sticky;
  top: 5.25rem;
  max-height: calc(100dvh - 6.25rem);
  overflow-y: auto;
  overscroll-behavior: contain;
  padding-right: 0.2rem;
  display: grid;
  gap: 1rem;
  align-content: start;
}

.section-subcopy {
  margin: 0.2rem 0 0;
  font-size: 0.8rem;
  color: var(--ink-muted);
}

.rolefit-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1.15rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
}

.rolefit-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.rf-filter-btn {
  padding: 0.35rem 0.75rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 140ms ease;
}

.rf-filter-btn:hover {
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.rf-filter-btn.is-active {
  border-color: var(--brand-blue);
  background: var(--bg-active);
  color: var(--brand-blue);
}

.rf-filter-btn.is-supported.is-active {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green-ink);
}

.rf-filter-btn.is-gap.is-active {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.rolefit-search {
  min-width: min(100%, 15rem);
  flex: 0 1 18rem;
}

.sort-header-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-transform: inherit;
  letter-spacing: inherit;
  cursor: pointer;
}

.sort-header-btn:hover {
  color: var(--ink-primary);
}

.sort-icon {
  width: 0.75rem;
  height: 0.75rem;
  opacity: 0.7;
}

.evidence-missing {
  color: var(--ink-muted);
  font-style: italic;
  font-size: 0.84rem;
}

.assessment-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.gap-study-link {
  color: var(--brand-blue);
  font-size: 0.76rem;
  font-weight: 650;
  text-decoration: none;
}

.gap-study-link:hover {
  text-decoration: underline;
}

.rolefit-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.75rem 1.15rem;
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-panel);
}

.pagination-info {
  font-size: 0.78rem;
  color: var(--ink-muted);
  font-variant-numeric: tabular-nums;
}

.pagination-controls {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
}

.page-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-primary);
  cursor: pointer;
}

.page-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.page-indicator {
  font-family: var(--font-mono);
  font-size: 0.74rem;
  color: var(--ink-secondary);
  font-variant-numeric: tabular-nums;
}

.company-brief-card {
  padding: 0.8rem 0.9rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  display: grid;
  gap: 0.45rem;
}

.company-brief-head {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.company-brief-text {
  margin: 0;
  font-size: 0.8rem;
  line-height: 1.5;
  color: var(--ink-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.inspector-section {
  padding: 1.2rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
  display: grid;
  gap: 0.85rem;
}

.inspector-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.inspector-head h2 {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--ink-muted);
}

.register-count {
  padding: 0.15rem 0.5rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.source-register {
  margin: 0;
  padding: 0 0.25rem 0 0;
  list-style: none;
  display: grid;
  gap: 0.75rem;
  max-height: 20rem;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.source-register li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.65rem;
  align-items: start;
  padding-top: 0.75rem;
  border-top: 1px solid var(--border-hairline);
}

.source-register li:first-child {
  padding-top: 0;
  border-top: 0;
}

.source-index {
  display: grid;
  place-items: center;
  width: 1.65rem;
  height: 1.65rem;
  border-radius: 9999px;
  background: var(--bg-active);
  color: var(--brand-blue);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
}

.source-link {
  display: grid;
  gap: 0.2rem;
  color: var(--ink-primary);
  text-decoration: none;
}

.source-link strong {
  display: inline-flex;
  align-items: baseline;
  gap: 0.35rem;
  font-size: 0.84rem;
  font-weight: 650;
  line-height: 1.4;
}

.source-link:hover strong {
  color: var(--brand-blue);
}

.ext-icon {
  width: 0.75rem;
  height: 0.75rem;
  flex: none;
  color: var(--ink-muted);
}

.source-link span {
  font-size: 0.74rem;
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.register-footer {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  color: var(--brand-blue);
  font-size: 0.82rem;
  font-weight: 650;
  text-decoration: none;
}

.register-footer:hover { text-decoration: underline; }

.next-title {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
}

.next-detail {
  margin: 0;
  font-size: 0.85rem;
  line-height: 1.55;
  color: var(--ink-secondary);
}

.next-cta {
  width: 100%;
  justify-content: center;
}

.state-inline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 1.1rem 1.25rem;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.text-link {
  color: var(--brand-blue);
  font-size: 0.84rem;
  font-weight: 600;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  text-decoration: none;
}

.text-link:hover { text-decoration: underline; }

.overview-loading,
.comparison-loading,
.register-loading {
  display: grid;
  gap: 0.65rem;
  padding: 1rem;
}

.loading-line { height: 0.9rem; }
.loading-register { height: 9rem; }
.loading-row { height: 2.75rem; }

.objective-overlay {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 1rem;
  background: rgba(15, 23, 42, 0.48);
  backdrop-filter: blur(4px);
}

.objective-sheet {
  width: min(100%, 34rem);
  display: grid;
  gap: 0.9rem;
  padding: 1.5rem;
  border-radius: var(--radius-xl);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-media);
}

.objective-sheet h2 {
  margin: 0;
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--ink-primary);
}

.objective-sheet p {
  margin: 0;
  font-size: 0.875rem;
  line-height: 1.5;
  color: var(--ink-muted);
}

.objective-sheet label {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--ink-secondary);
}

.state-error-text {
  color: var(--accent-coral);
  font-size: 0.82rem;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.65rem;
  margin-top: 0.25rem;
}

@media (max-width: 1180px) {
  .overview-split { grid-template-columns: minmax(0, 1fr); }
  .overview-inspector { position: static; grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 720px) {
  .overview-kpis { grid-template-columns: minmax(0, 1fr); }
  .overview-inspector { grid-template-columns: minmax(0, 1fr); }
  .comparison-table thead { display: none; }
  .comparison-table, .comparison-table tbody, .ledger-row { display: block; width: 100%; }
  .ledger-row { padding: 0.75rem 0; }
  .req-cell, .evidence-cell, .assessment-cell { display: block; padding: 0.35rem 1rem; }
  .mobile-col-label { display: block; }
}
</style>
