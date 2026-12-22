<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { buildRoleFitLedgerRows } from '~/features/interviews/utils/interview.util'
import type { WorkspaceResponse, MatchAnalysisResponse } from '~/features/interviews/models/interview.model'
import { useI18n } from 'vue-i18n'
import AppButton from '~/components/ui/AppButton.vue'
import AppTable from '~/components/ui/AppTable.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import { BookOpen, Clock, CheckCircle2, ArrowRight, ExternalLink, Target, RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const { t } = useI18n()
const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const { getWorkspace, getWorkspaceMatch, getWorkspaceCompany, getWorkspaceSources, updateWorkspaceObjective } = useInterviewService()

const { data: ws, pending: pendingWs, error: errorWs, refresh: refreshWs } = await useAsyncData<WorkspaceResponse>(
  () => `ws-overview-${workspaceId.value}`,
  () => getWorkspace(workspaceId.value),
  { watch: [workspaceId] },
)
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
</script>

<template>
  <div class="overview-split">
    <div class="overview-main">
      <header class="wb-page-header">
        <div>
          <h1>{{ t('overview.title', { company: ws?.company_name || t('overview.companyFallback') }) }}</h1>
          <p class="wb-page-lede">{{ t('overview.subtitle', { role: ws?.role_title || t('overview.roleFallback') }) }}</p>
        </div>

        <div v-if="!isForbidden" class="heading-actions">
          <StatusBadge :status="ws?.status || 'pending'" size="sm" :show-dot="true" />
          <AppButton ref="objectiveTrigger" variant="outline" size="sm" aria-haspopup="dialog" @click="showObjectiveModal = true">
            <Target class="btn-icon" aria-hidden="true" />
            <span>{{ t('overview.updateFocus') }}</span>
          </AppButton>
        </div>
      </header>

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
        <section class="overview-kpis" aria-label="Workspace details">
          <div class="wb-telemetry-cell">
            <span class="kpi-icon-wrap is-green" aria-hidden="true">
              <CheckCircle2 class="fact-icon" />
            </span>
            <div>
              <span class="wb-telemetry-label">{{ t('overview.matchAlignment') }}</span>
              <strong class="wb-telemetry-value">
                {{ pendingMatch ? '…' : matchPercent != null ? `${matchPercent}%` : '—' }}
              </strong>
            </div>
          </div>

          <div class="wb-telemetry-cell">
            <span class="kpi-icon-wrap is-blue" aria-hidden="true">
              <Clock class="fact-icon" />
            </span>
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factProgress') }}</span>
              <strong class="wb-telemetry-value">
                {{ ws.progress_percent }}%
                <small class="phase-note">{{ ws.current_phase?.replaceAll('_', ' ') || t('overview.preparing') }}</small>
              </strong>
            </div>
          </div>

          <div class="wb-telemetry-cell">
            <span class="kpi-icon-wrap is-blue" aria-hidden="true">
              <BookOpen class="fact-icon" />
            </span>
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factSources') }}</span>
              <strong class="wb-telemetry-value">{{ pendingSources ? '…' : sourceCount }}</strong>
            </div>
          </div>
        </section>

        <section class="wb-panel" aria-labelledby="evidence-title">
          <div class="wb-section-head">
            <h2 id="evidence-title">{{ t('overview.evidenceTitle') }}</h2>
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
          <AppTable v-else :aria-label="t('overview.evidenceTitle')" format="3">
            <table>
              <thead>
                <tr>
                  <th scope="col">{{ t('overview.requirement') }}</th>
                  <th scope="col">{{ t('overview.candidateEvidence') }}</th>
                  <th scope="col">{{ t('overview.assessment') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in evidenceRows" :key="row.id" class="ledger-row" :data-state="row.state">
                  <th scope="row" class="req-cell">
                    <div class="req-copy">
                      <strong class="evidence-code">{{ row.label }}</strong>
                      <span class="requirement-detail">{{ row.requirement }}</span>
                    </div>
                  </th>
                  <td class="evidence-cell">
                    <span class="mobile-col-label">{{ t('overview.candidateEvidence') }}</span>
                    <span class="evidence-text">{{ row.candidateEvidence || t('overview.noCandidateEvidence') }}</span>
                  </td>
                  <td class="assessment-cell">
                    <span class="assessment-pill" :data-state="row.state">
                      <span aria-hidden="true">{{ row.state === 'supported' ? '✓' : '!' }}</span>
                      <span>{{ row.state === 'supported' ? t('overview.supported') : t('overview.studyGap') }}</span>
                    </span>
                    <p v-if="row.assessment" class="assessment-focus">{{ row.assessment }}</p>
                  </td>
                </tr>
              </tbody>
            </table>
          </AppTable>
        </section>

        <section v-if="objectiveSaved" class="wb-state wb-state-success" role="status">
          {{ t('overview.focusSaved') }}
        </section>
      </template>
    </div>

    <aside v-if="ws && !isForbidden" class="overview-inspector" aria-label="Sources and next step">
      <section class="inspector-section" aria-labelledby="research-title">
        <div class="inspector-head">
          <h2 id="research-title">{{ t('overview.companyResearch') }}</h2>
          <span class="register-count">{{ sourceCount }}</span>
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
        <ol v-else class="source-register">
          <li v-for="(source, index) in citations.slice(0, 5)" :key="source.id || source.source_url">
            <span class="source-index">{{ String(index + 1).padStart(2, '0') }}</span>
            <a :href="source.source_url" target="_blank" rel="noopener noreferrer" class="source-link">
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
        </ol>

        <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/sources`" class="register-footer">
          <span>{{ t('overview.openSourceRegister') }}</span>
          <ArrowRight class="btn-icon" aria-hidden="true" />
        </NuxtLink>
      </section>

      <section class="inspector-section next-action" aria-labelledby="next-action-title">
        <div class="inspector-head">
          <h2 id="next-action-title">{{ t('overview.nextStudyAction') }}</h2>
        </div>

        <div v-if="pendingMatch" class="wb-skeleton loading-line w-3/4" aria-busy="true" />
        <template v-else-if="nextStudyAction">
          <h3 class="next-title">{{ nextStudyAction.title }}</h3>
          <p class="next-detail">{{ nextStudyAction.detail }}</p>
          <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="wb-btn wb-btn-primary next-cta">
            <span>{{ t('navigation.items.learning') }}</span>
            <ArrowRight class="btn-icon" aria-hidden="true" />
          </NuxtLink>
        </template>
        <template v-else>
          <h3 class="next-title">{{ t('overview.prepareNext') }}</h3>
          <p class="next-detail">{{ t('overview.studyActionUnavailable') }}</p>
          <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/questions`" class="wb-btn wb-btn-primary next-cta">
            <span>{{ t('navigation.items.questions') }}</span>
            <ArrowRight class="btn-icon" aria-hidden="true" />
          </NuxtLink>
        </template>
      </section>
    </aside>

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
.overview-split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 21rem;
  gap: 1.5rem;
  align-items: start;
}

.overview-main {
  display: grid;
  gap: 1.4rem;
  min-width: 0;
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
  display: grid;
  gap: 1rem;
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
  padding: 0;
  list-style: none;
  display: grid;
  gap: 0.75rem;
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
