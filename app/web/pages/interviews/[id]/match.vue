<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { CheckCircle2, AlertCircle, Sparkles, AlertTriangle, Search } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceMatch } = useInterviewService()

const { data: match, pending: pendingMatch, error: errorMatch, refresh: refreshMatch } = await useAsyncData(
  `match-analysis-${workspaceId.value}`,
  () => getWorkspaceMatch(workspaceId.value)
)

const activeFilter = ref<'all' | 'strengths' | 'gaps' | 'wording' | 'risks'>('all')
const searchQuery = ref<string>('')

/**
 * Overall match ratio as a rounded whole percentage (0–100).
 * The API returns a 0–1 fraction; 0 is shown while data is absent.
 */
const matchRatio = computed(() => {
  return match.value?.overall_match_ratio ? Math.round(match.value.overall_match_ratio * 100) : 0
})

/**
 * Strengths matching the case-insensitive search across skill, evidence quote and relevance.
 * Returns all strengths when the query is blank.
 */
const filteredStrengths = computed(() => {
  const items = match.value?.strengths || []
  if (!searchQuery.value.trim()) return items
  const q = searchQuery.value.toLowerCase()
  return items.filter(
    (s) =>
      s.skill?.toLowerCase().includes(q) ||
      s.evidence_quote?.toLowerCase().includes(q) ||
      s.relevance?.toLowerCase().includes(q)
  )
})

/**
 * Gaps matching the case-insensitive search across skill, requirement quote and
 * recommended focus. Returns all gaps when the query is blank.
 */
const filteredGaps = computed(() => {
  const items = match.value?.gaps || []
  if (!searchQuery.value.trim()) return items
  const q = searchQuery.value.toLowerCase()
  return items.filter(
    (g) =>
      g.skill?.toLowerCase().includes(q) ||
      g.requirement_quote?.toLowerCase().includes(q) ||
      g.recommended_focus?.toLowerCase().includes(q)
  )
})

/**
 * Resume wording suggestions matching the case-insensitive search across the
 * original bullet, improved bullet and rationale. Returns all when the query is blank.
 */
const filteredWording = computed(() => {
  const items = match.value?.wording_improvements || []
  if (!searchQuery.value.trim()) return items
  const q = searchQuery.value.toLowerCase()
  return items.filter(
    (w) =>
      w.original_bullet?.toLowerCase().includes(q) ||
      w.improved_bullet?.toLowerCase().includes(q) ||
      w.rationale?.toLowerCase().includes(q)
  )
})

/**
 * Likely interview questions / risks whose text contains the case-insensitive
 * search query. Returns all risks when the query is blank.
 */
const filteredRisks = computed(() => {
  const items = match.value?.risks || []
  if (!searchQuery.value.trim()) return items
  const q = searchQuery.value.toLowerCase()
  return items.filter((r) => r.toLowerCase().includes(q))
})
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('match.title') }}</h1>
        <p class="wb-page-lede">{{ $t('match.subtitle') }}</p>
      </div>

      <div class="match-stamp" :data-state="matchRatio >= 70 ? 'supported' : 'caution'">
        <span>{{ $t('overview.matchAlignment') }}</span>
        <strong>{{ matchRatio }}%</strong>
      </div>
    </header>

    <section v-if="errorMatch" class="wb-state wb-state-error" role="alert">
      <h2>Could not load role fit</h2>
      <p>{{ errorMatch.message || String(errorMatch) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refreshMatch()">{{ $t('common.retry') }}</button>
    </section>

    <section v-else-if="pendingMatch" class="analysis-loading" aria-label="Loading role fit" aria-busy="true">
      <div class="wb-skeleton loading-line w-1/3" />
      <div class="wb-skeleton loading-register" />
      <div class="wb-skeleton loading-line w-1/2" />
      <div class="wb-skeleton loading-register short" />
    </section>

    <template v-else>
      <section class="filter-bar" aria-label="Role-fit filters">
        <div class="filter-tabs" role="group" aria-label="Filter results">
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'all' }" :aria-pressed="activeFilter === 'all'" @click="activeFilter = 'all'">
            {{ $t('match.filters.all') }}
          </button>
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'strengths' }" :aria-pressed="activeFilter === 'strengths'" @click="activeFilter = 'strengths'">
            <CheckCircle2 class="filter-icon" aria-hidden="true" />
            <span>{{ $t('match.filters.strengths') }} ({{ match?.strengths?.length || 0 }})</span>
          </button>
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'gaps' }" :aria-pressed="activeFilter === 'gaps'" @click="activeFilter = 'gaps'">
            <AlertCircle class="filter-icon" aria-hidden="true" />
            <span>{{ $t('match.filters.gaps') }} ({{ match?.gaps?.length || 0 }})</span>
          </button>
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'wording' }" :aria-pressed="activeFilter === 'wording'" @click="activeFilter = 'wording'">
            <Sparkles class="filter-icon" aria-hidden="true" />
            <span>{{ $t('match.filters.wording') }} ({{ match?.wording_improvements?.length || 0 }})</span>
          </button>
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'risks' }" :aria-pressed="activeFilter === 'risks'" @click="activeFilter = 'risks'">
            <AlertTriangle class="filter-icon" aria-hidden="true" />
            <span>{{ $t('match.filters.risks') }} ({{ match?.risks?.length || 0 }})</span>
          </button>
        </div>

        <div class="search-field">
          <label class="sr-only" for="match-search">{{ $t('match.searchPlaceholder') }}</label>
          <div class="search-input-wrap">
            <Search class="search-icon" aria-hidden="true" />
            <input
              id="match-search"
              v-model="searchQuery"
              type="search"
              :placeholder="$t('match.searchPlaceholder')"
              class="wb-input search-input"
              autocomplete="off"
            >
          </div>
        </div>
      </section>

      <div class="ledger-stack" role="region" aria-label="Role-fit results">
        <section v-show="activeFilter === 'all' || activeFilter === 'strengths'" class="wb-panel" aria-labelledby="strengths-title">
          <div class="wb-section-head">
            <h2 id="strengths-title">{{ $t('match.verifiedMatchesTitle') }}</h2>
            <span class="ledger-count">{{ filteredStrengths.length }} matches</span>
          </div>

          <div v-if="!filteredStrengths.length" class="state-inline">
            No matching strengths found.
          </div>

          <ol v-else class="evidence-register">
            <li v-for="(st, idx) in filteredStrengths" :key="idx" class="evidence-row" data-state="supported">
              <span class="row-gutter" aria-hidden="true" />
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <div class="row-body">
                <div class="row-top">
                  <h3>{{ st.skill }}</h3>
                  <span class="row-stamp is-supported">Match</span>
                </div>
                <div class="quote-block">
                  <span class="quote-label">{{ $t('match.resumeEvidence') }}</span>
                  <blockquote>“{{ st.evidence_quote }}”</blockquote>
                </div>
                <p class="row-note"><span>{{ $t('match.roleRelevance') }}:</span> {{ st.relevance }}</p>
              </div>
            </li>
          </ol>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'gaps'" class="wb-panel" aria-labelledby="gaps-title">
          <div class="wb-section-head">
            <h2 id="gaps-title">{{ $t('match.gapsTitle') }}</h2>
            <span class="ledger-count">{{ filteredGaps.length }} items</span>
          </div>

          <div v-if="!filteredGaps.length" class="state-inline">
            No gaps found.
          </div>

          <ol v-else class="evidence-register">
            <li v-for="(gap, idx) in filteredGaps" :key="idx" class="evidence-row" data-state="gap">
              <span class="row-gutter" aria-hidden="true" />
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <div class="row-body">
                <div class="row-top">
                  <h3>{{ gap.skill }}</h3>
                  <span class="row-stamp is-gap" :data-mandatory="gap.importance === 'required' ? 'true' : 'false'">{{ gap.importance }}</span>
                  <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="row-link">
                    Study plan →
                  </NuxtLink>
                </div>
                <div class="quote-block">
                  <span class="quote-label">{{ $t('match.jobRequirement') }}</span>
                  <blockquote>“{{ gap.requirement_quote }}”</blockquote>
                </div>
                <p class="strategy-note">
                  <span>{{ $t('match.preparationStrategy') }}:</span> {{ gap.recommended_focus }}
                </p>
              </div>
            </li>
          </ol>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'wording'" class="wb-panel" aria-labelledby="wording-title">
          <div class="wb-section-head">
            <h2 id="wording-title">{{ $t('match.wordingTitle') }}</h2>
            <span class="ledger-count">{{ filteredWording.length }} entries</span>
          </div>

          <div v-if="!filteredWording.length" class="state-inline">
            No resume wording suggestions.
          </div>

          <ol v-else class="evidence-register">
            <li v-for="(w, idx) in filteredWording" :key="idx" class="wording-row">
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <div class="wording-body">
                <div class="wording-pair">
                  <div class="wording-cell is-original">
                    <span class="quote-label">{{ $t('match.originalBullet') }}</span>
                    <p>{{ w.original_bullet }}</p>
                  </div>
                  <div class="wording-cell is-suggested">
                    <span class="quote-label">{{ $t('match.suggestedBullet') }}</span>
                    <p>{{ w.improved_bullet }}</p>
                  </div>
                </div>
                <p class="row-note"><span>{{ $t('match.rationale') }}:</span> {{ w.rationale }}</p>
              </div>
            </li>
          </ol>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'risks'" class="wb-panel" aria-labelledby="risks-title">
          <div class="wb-section-head">
            <h2 id="risks-title">{{ $t('match.risksTitle') }}</h2>
            <span class="ledger-count">{{ filteredRisks.length }} items</span>
          </div>

          <div v-if="!filteredRisks.length" class="state-inline">
            No likely interview questions identified.
          </div>

          <ol v-else class="evidence-register">
            <li v-for="(risk, idx) in filteredRisks" :key="idx" class="risk-row">
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <p>{{ risk }}</p>
            </li>
          </ol>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.match-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  padding: 0.45rem 0.7rem;
  border-radius: 3px;
  border: 1px solid var(--accent-teal-border);
  background: var(--accent-teal-dim);
  font: 600 0.7rem/1 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
  color: var(--accent-teal);
}

.match-stamp strong {
  font-size: 1.15rem;
}

.match-stamp[data-state="caution"] {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}

.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem;
  flex-wrap: wrap;
}

.filter-tabs {
  display: flex;
  flex-wrap: wrap;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  overflow: hidden;
}

.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  min-height: 2.25rem;
  padding: 0.3rem 0.65rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.72rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  cursor: pointer;
}

.filter-tab:last-child {
  border-right: 0;
}

.filter-tab:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.filter-tab.is-active {
  background: var(--bg-active);
  color: var(--accent-teal);
}

.filter-icon {
  width: 0.85rem;
  height: 0.85rem;
  flex: none;
}

.search-field {
  width: min(100%, 19rem);
}

.search-input-wrap {
  position: relative;
}

.search-icon {
  position: absolute;
  left: 0.65rem;
  top: 50%;
  transform: translateY(-50%);
  width: 0.85rem;
  height: 0.85rem;
  color: var(--ink-muted);
  pointer-events: none;
}

.search-input {
  padding-left: 2rem;
}

.ledger-stack {
  display: grid;
  gap: 1rem;
}

.ledger-count {
  color: var(--ink-muted);
  font: 500 0.68rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.evidence-register {
  margin: 0;
  padding: 0;
  list-style: none;
}

.evidence-row {
  display: grid;
  grid-template-columns: 3px 2rem minmax(0, 1fr);
  gap: 0.75rem;
  padding: 0.85rem 1rem 0.85rem 0;
  border-bottom: 1px solid var(--border-hairline);
  align-items: stretch;
}

.evidence-row:last-child,
.wording-row:last-child,
.risk-row:last-child {
  border-bottom: 0;
}

.row-gutter {
  background: var(--accent-teal);
}

.evidence-row[data-state="gap"] .row-gutter {
  background: var(--accent-coral);
}

.wording-row,
.risk-row {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
  align-items: start;
}

.row-index {
  color: var(--ink-muted);
  font: 600 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  padding-top: 0.1rem;
}

.row-body,
.wording-body {
  display: grid;
  gap: 0.5rem;
  min-width: 0;
}

.row-top {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  flex-wrap: wrap;
}

.row-top h3 {
  margin: 0;
  font-size: 0.9rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.row-stamp {
  padding: 0.14rem 0.38rem;
  border-radius: 2px;
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.row-stamp.is-supported {
  background: var(--accent-teal-dim);
  border: 1px solid var(--accent-teal-border);
  color: var(--accent-teal);
}

.row-stamp.is-gap {
  background: var(--accent-coral-dim);
  border: 1px solid var(--accent-coral-border);
  color: var(--accent-coral);
}

.row-link {
  margin-left: auto;
  color: var(--accent-teal);
  font-size: 0.76rem;
  font-weight: 600;
  text-decoration: none;
}

.row-link:hover {
  text-decoration: underline;
}

.quote-block {
  display: grid;
  gap: 0.2rem;
  padding: 0.55rem 0.7rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.quote-label {
  color: var(--ink-muted);
  font: 600 0.6rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.quote-block blockquote {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.8125rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.row-note {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.78rem;
  line-height: 1.5;
}

.row-note span {
  color: var(--ink-secondary);
  font-weight: 600;
}

.strategy-note {
  margin: 0;
  padding: 0.55rem 0.7rem;
  border-radius: 2px;
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--ink-primary);
  font-size: 0.78rem;
  line-height: 1.5;
}

.strategy-note span {
  color: var(--accent-amber);
  font-weight: 600;
}

.wording-pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.65rem;
}

.wording-cell {
  display: grid;
  gap: 0.25rem;
  padding: 0.6rem 0.7rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.wording-cell.is-original p {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.78rem;
  line-height: 1.5;
  text-decoration: line-through;
}

.wording-cell.is-suggested {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
}

.wording-cell.is-suggested .quote-label {
  color: var(--accent-teal);
}

.wording-cell.is-suggested p {
  margin: 0;
  color: var(--ink-primary);
  font-size: 0.8rem;
  font-weight: 500;
  line-height: 1.5;
}

.risk-row p {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.8125rem;
  line-height: 1.55;
}

.state-inline {
  padding: 1rem;
  color: var(--ink-muted);
  font-size: 0.8125rem;
}

.analysis-loading {
  display: grid;
  gap: 0.75rem;
}

.loading-line { height: 0.9rem; }
.loading-register { height: 7rem; }
.loading-register.short { height: 4.5rem; }

@media (max-width: 800px) {
  .search-field { width: 100%; }
  .wording-pair { grid-template-columns: minmax(0, 1fr); }
}

@media (max-width: 560px) {
  .filter-tab { min-height: 44px; }
  .row-link { margin-left: 0; }
}
</style>
