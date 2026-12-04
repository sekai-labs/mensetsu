<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { buildRoleFitLedgerRows } from '~/features/interviews/utils/interview.util'
import type { WorkspaceResponse, MatchAnalysisResponse } from '~/features/interviews/models/interview.model'
import { useI18n } from 'vue-i18n'
import AppButton from '~/components/ui/AppButton.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import { Building2, Briefcase, BookOpen, Clock, ArrowRight, ExternalLink, Target, Loader2, RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const { t } = useI18n()
const route = useRoute()
/** Current interview workspace id from the route, stringified for data keys, requests and links. */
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

/**
 * True when the workspace loader rejected with HTTP 403.
 * The page then hides actions and replaces the overview with an access-denied state.
 */
const isForbidden = computed(() => {
  const error = errorWs.value as { statusCode?: number; status?: number } | null
  return error?.statusCode === 403 || error?.status === 403
})
/** First page of cited sources for the inspector list; empty while loading or on error. */
const citations = computed(() => sourcePage.value?.items ?? [])
/** Role-fit ledger rows (requirement / evidence / assessment) derived from the match analysis. */
const evidenceRows = computed(() => match.value ? buildRoleFitLedgerRows(match.value) : [])
/**
 * Highlighted next study action from the first identified gap.
 * Null when there are no gaps or the match is unavailable.
 */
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
/** Persisted preparation objective from the workspace, or an empty string when unset. */
const savedObjective = computed(() => ws.value?.current_objective ?? '')
/** True when the edited objective differs from the saved value after trimming whitespace. */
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

/**
 * Closes the objective modal unless a save request is in flight,
 * so an in-progress update cannot be dismissed mid-flight.
 */
const closeObjectiveModal = () => { if (!isSavingObjective.value) showObjectiveModal.value = false }

/**
 * Persists the edited preparation objective for the current workspace.
 * No-op when the input is empty or unchanged. On success sets `objectiveSaved`,
 * refreshes the workspace payload and closes the modal; failures surface the API
 * message in `objectiveError`. `isSavingObjective` always resets.
 */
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

/**
 * Retries every overview loader in parallel: workspace, match, company research
 * and sources. Resolves once all four refreshes settle.
 */
const retryOverview = async () => {
  await Promise.all([refreshWs(), refreshMatch(), refreshCompany(), refreshSources()])
}
/** Retries only the company research and sources loaders shown in the inspector. */
const retryResearch = async () => {
  await Promise.all([refreshCompany(), refreshSources()])
}
/** Retries only the role-fit match loader. */
const retryMatch = async () => {
  await refreshMatch()
}
/** Total source count reported by the API, falling back to the loaded citations length. */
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
        <section class="wb-telemetry-strip" aria-label="Workspace details">
          <div class="wb-telemetry-cell">
            <Building2 class="fact-icon" aria-hidden="true" />
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factCompany') }}</span>
              <strong class="wb-telemetry-value">{{ ws.company_name }}</strong>
            </div>
          </div>
          <div class="wb-telemetry-cell">
            <Briefcase class="fact-icon" aria-hidden="true" />
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factRole') }}</span>
              <strong class="wb-telemetry-value">{{ ws.role_title }}</strong>
            </div>
          </div>
          <div class="wb-telemetry-cell">
            <Clock class="fact-icon" aria-hidden="true" />
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factProgress') }}</span>
              <strong class="wb-telemetry-value">
                {{ ws.progress_percent }}%
                <small class="phase-note">{{ ws.current_phase?.replaceAll('_', ' ') || t('overview.preparing') }}</small>
              </strong>
            </div>
          </div>
          <div class="wb-telemetry-cell">
            <BookOpen class="fact-icon" aria-hidden="true" />
            <div>
              <span class="wb-telemetry-label">{{ t('overview.factSources') }}</span>
              <strong class="wb-telemetry-value">{{ pendingSources ? '…' : sourceCount }}</strong>
            </div>
          </div>
        </section>

        <section class="wb-panel" aria-labelledby="evidence-title">
          <div class="wb-section-head">
            <h2 id="evidence-title">{{ t('overview.evidenceTitle') }}</h2>
            <div v-if="match && !matchError" class="match-stamp">
              <span>{{ t('overview.matchAlignment') }}</span>
              <strong>{{ Math.round(match.overall_match_ratio * 100) }}%</strong>
            </div>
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
          <div v-else class="comparison-table-wrap" role="region" :aria-label="t('overview.evidenceTitle')" tabindex="0">
            <table class="comparison-table">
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
                    <span class="row-gutter" aria-hidden="true" />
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
                    <span class="assessment-mark" :data-state="row.state">
                      <span aria-hidden="true">{{ row.state === 'supported' ? '✓' : '!' }}</span>
                      <span>{{ row.state === 'supported' ? t('overview.supported') : t('overview.studyGap') }}</span>
                    </span>
                    <p v-if="row.assessment" class="assessment-focus">{{ row.assessment }}</p>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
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
            <span class="source-index">[{{ String(index + 1).padStart(2, '0') }}]</span>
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
  grid-template-columns: minmax(0, 1fr) 20rem;
  gap: 1.25rem;
  align-items: start;
}

.overview-main {
  display: grid;
  gap: 1.15rem;
  min-width: 0;
}

.heading-actions {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.btn-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.fact-icon {
  width: 1rem;
  height: 1rem;
  color: var(--accent-teal);
  flex: none;
}

.phase-note {
  font: 400 0.72rem/1 "JetBrains Mono", ui-monospace, monospace;
  color: var(--ink-muted);
  margin-left: 0.25rem;
}

.match-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.25rem 0.55rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong);
  background: var(--bg-panel);
  font: 600 0.7rem/1 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
  color: var(--ink-secondary);
}

.match-stamp strong {
  font-size: 0.875rem;
  color: var(--accent-teal);
}

.comparison-table-wrap {
  overflow-x: auto;
}

.comparison-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 0.8125rem;
  line-height: 1.5;
}

.comparison-table thead th {
  padding: 0.55rem 0.9rem;
  background: var(--bg-canvas);
  border-bottom: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font: 600 0.65rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.ledger-row {
  border-bottom: 1px solid var(--border-hairline);
  transition: background-color 140ms ease;
}

.ledger-row:last-child {
  border-bottom: 0;
}

.ledger-row:hover {
  background: var(--bg-elevated);
}

.req-cell {
  position: relative;
  display: flex;
  align-items: stretch;
  gap: 0.75rem;
  padding: 0.75rem 0.9rem 0.75rem 0;
  font-weight: 500;
  vertical-align: top;
}

.row-gutter {
  width: 3px;
  flex: none;
  background: var(--accent-teal);
}

.ledger-row[data-state="gap"] .row-gutter {
  background: var(--accent-coral);
}

.req-copy {
  display: grid;
  gap: 0.2rem;
  min-width: 0;
}

.evidence-code {
  display: block;
  font-weight: 600;
  font-size: 0.84rem;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

.requirement-detail {
  display: block;
  font-size: 0.76rem;
  color: var(--ink-muted);
  line-height: 1.4;
}

.evidence-cell,
.assessment-cell {
  padding: 0.75rem 0.9rem;
  vertical-align: top;
}

.evidence-text {
  color: var(--ink-secondary);
}

.mobile-col-label {
  display: none;
  margin-bottom: 0.2rem;
  font: 600 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.assessment-mark {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font: 600 0.7rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  white-space: nowrap;
  color: var(--accent-teal);
}

.assessment-mark[data-state="gap"] {
  color: var(--accent-coral);
}

.assessment-focus {
  margin: 0.3rem 0 0;
  font-size: 0.76rem;
  line-height: 1.45;
  color: var(--ink-secondary);
}

.overview-inspector {
  position: sticky;
  top: 4rem;
  display: grid;
  gap: 1rem;
  background: var(--bg-panel);
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
}

.inspector-section {
  padding: 0.95rem 1rem;
  display: grid;
  gap: 0.75rem;
}

.inspector-section + .inspector-section {
  border-top: 1px solid var(--border-hairline);
}

.inspector-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.inspector-head h2 {
  margin: 0;
  font: 600 0.68rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ink-muted);
}

.register-count {
  padding: 0.1rem 0.35rem;
  border-radius: 2px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-hairline);
  color: var(--ink-secondary);
  font: 600 0.65rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.source-register {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 0.6rem;
}

.source-register li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.55rem;
  align-items: start;
  padding-top: 0.6rem;
  border-top: 1px solid var(--border-hairline);
}

.source-register li:first-child {
  padding-top: 0;
  border-top: 0;
}

.source-index {
  color: var(--accent-teal);
  font: 600 0.7rem/1.45 "JetBrains Mono", ui-monospace, monospace;
}

.source-link {
  display: grid;
  gap: 0.18rem;
  color: var(--ink-primary);
  text-decoration: none;
}

.source-link strong {
  display: inline-flex;
  align-items: baseline;
  gap: 0.35rem;
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.4;
}

.source-link:hover strong {
  color: var(--accent-teal);
  text-decoration: underline;
}

.ext-icon {
  width: 0.72rem;
  height: 0.72rem;
  flex: none;
  color: var(--ink-muted);
}

.source-link span {
  font: 400 0.66rem/1.35 "JetBrains Mono", ui-monospace, monospace;
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.register-footer {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  color: var(--accent-teal);
  font-size: 0.76rem;
  font-weight: 600;
  text-decoration: none;
}

.register-footer:hover {
  text-decoration: underline;
}

.next-title {
  margin: 0;
  font-size: 0.9375rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.next-detail {
  margin: 0;
  font-size: 0.8rem;
  line-height: 1.5;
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
  padding: 0.9rem 1rem;
  color: var(--ink-muted);
  font-size: 0.8125rem;
}

.text-link {
  color: var(--accent-teal);
  font-size: 0.8rem;
  font-weight: 600;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  text-decoration: underline;
}

.overview-loading,
.comparison-loading,
.register-loading {
  display: grid;
  gap: 0.6rem;
  padding: 0.85rem;
}

.loading-line { height: 0.85rem; }
.loading-register { height: 9rem; }
.loading-row { height: 2.75rem; }

.objective-overlay {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 1rem;
  background: rgba(7, 9, 12, 0.72);
}

.objective-sheet {
  width: min(100%, 32rem);
  display: grid;
  gap: 0.8rem;
  padding: 1.25rem;
  border-radius: 3px;
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  box-shadow: 0 20px 48px rgb(15 23 42 / 0.16);
}

.objective-sheet h2 {
  margin: 0;
  font-size: 1.1rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.objective-sheet p {
  margin: 0;
  font-size: 0.8125rem;
  line-height: 1.5;
  color: var(--ink-muted);
}

.objective-sheet label {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--ink-secondary);
}

.state-error-text {
  color: var(--accent-coral);
  font-size: 0.78rem;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.6rem;
  margin-top: 0.25rem;
}

@media (max-width: 1180px) {
  .overview-split {
    grid-template-columns: minmax(0, 1fr);
  }
  .overview-inspector {
    position: static;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .inspector-section + .inspector-section {
    border-top: 0;
    border-left: 1px solid var(--border-hairline);
  }
}

@media (max-width: 720px) {
  .overview-inspector {
    grid-template-columns: minmax(0, 1fr);
  }
  .inspector-section + .inspector-section {
    border-left: 0;
    border-top: 1px solid var(--border-hairline);
  }
  .comparison-table thead {
    display: none;
  }
  .comparison-table,
  .comparison-table tbody,
  .ledger-row {
    display: block;
    width: 100%;
  }
  .ledger-row {
    padding: 0.85rem 0.85rem;
  }
  .req-cell,
  .evidence-cell,
  .assessment-cell {
    display: block;
    width: 100%;
    padding: 0;
  }
  .req-cell {
    display: flex;
    padding-bottom: 0.5rem;
  }
  .evidence-cell {
    padding-left: 0.9rem;
    padding-bottom: 0.5rem;
  }
  .assessment-cell {
    padding-left: 0.9rem;
  }
  .mobile-col-label {
    display: block;
  }
}
</style>
