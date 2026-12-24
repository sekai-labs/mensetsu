<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { CheckCircle2, AlertCircle, Sparkles, AlertTriangle, ArrowRight } from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceMatch } = useInterviewService()

const { data: match, pending: pendingMatch, error: errorMatch, refresh: refreshMatch } = await useAsyncData(
  `match-analysis-${workspaceId.value}`,
  () => getWorkspaceMatch(workspaceId.value)
)

const activeFilter = ref<'all' | 'strengths' | 'gaps' | 'wording' | 'risks'>('all')
const searchQuery = ref<string>('')

const matchRatio = computed(() => {
  return match.value?.overall_match_ratio ? Math.round(match.value.overall_match_ratio * 100) : 0
})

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

const wordingImprovements = computed(() => {
  const items = match.value?.wording_improvements || []
  return items.filter(
    (w) =>
      Boolean((w.original_text || w.original_bullet || '').trim()) ||
      Boolean((w.suggested_revision || w.improved_bullet || '').trim()) ||
      Boolean((w.rationale || '').trim())
  )
})

const filteredWording = computed(() => {
  const items = wordingImprovements.value
  if (!searchQuery.value.trim()) return items
  const q = searchQuery.value.toLowerCase()
  return items.filter(
    (w) =>
      (w.original_text || w.original_bullet || '').toLowerCase().includes(q) ||
      (w.suggested_revision || w.improved_bullet || '').toLowerCase().includes(q) ||
      (w.rationale || '').toLowerCase().includes(q)
  )
})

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

      <div class="match-pill" :data-state="matchRatio >= 70 ? 'supported' : 'caution'">
        <span class="match-dot" aria-hidden="true" />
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
            <span>{{ $t('match.filters.wording') }} ({{ wordingImprovements.length }})</span>
          </button>
          <button type="button" class="filter-tab" :class="{ 'is-active': activeFilter === 'risks' }" :aria-pressed="activeFilter === 'risks'" @click="activeFilter = 'risks'">
            <AlertTriangle class="filter-icon" aria-hidden="true" />
            <span>{{ $t('match.filters.risks') }} ({{ match?.risks?.length || 0 }})</span>
          </button>
        </div>

        <div class="search-field">
          <label class="sr-only" for="match-search">{{ $t('match.searchPlaceholder') }}</label>
          <AppSearchInput
            id="match-search"
            v-model="searchQuery"
            :placeholder="$t('match.searchPlaceholder')"
          />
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

          <ul v-else class="evidence-register">
            <li v-for="(st, idx) in filteredStrengths" :key="idx" class="evidence-row">
              <div class="row-body">
                <div class="row-top">
                  <h3>{{ st.skill }}</h3>
                  <span class="row-pill is-supported">Match</span>
                </div>
                <div class="quote-block">
                  <span class="quote-label">{{ $t('match.resumeEvidence') }}</span>
                  <blockquote>“{{ st.evidence_quote }}”</blockquote>
                </div>
                <p class="row-note"><span>{{ $t('match.roleRelevance') }}:</span> {{ st.relevance }}</p>
              </div>
            </li>
          </ul>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'gaps'" class="wb-panel" aria-labelledby="gaps-title">
          <div class="wb-section-head">
            <h2 id="gaps-title">{{ $t('match.gapsTitle') }}</h2>
            <span class="ledger-count">{{ filteredGaps.length }} items</span>
          </div>

          <div v-if="!filteredGaps.length" class="state-inline">
            No gaps found.
          </div>

          <ul v-else class="evidence-register">
            <li v-for="(gap, idx) in filteredGaps" :key="idx" class="evidence-row">
              <div class="row-body">
                <div class="row-top">
                  <h3>{{ gap.skill }}</h3>
                  <span class="row-pill is-gap">{{ gap.importance }}</span>
                  <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="row-link">
                    <span>Study plan</span>
                    <ArrowRight class="link-icon" aria-hidden="true" />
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
          </ul>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'wording'" class="wb-panel" aria-labelledby="wording-title">
          <div class="wb-section-head">
            <h2 id="wording-title">{{ $t('match.wordingTitle') }}</h2>
            <span class="ledger-count">{{ filteredWording.length }} entries</span>
          </div>

          <div v-if="!filteredWording.length" class="state-inline">
            No resume wording suggestions.
          </div>

          <ul v-else class="evidence-register">
            <li v-for="(w, idx) in filteredWording" :key="idx" class="evidence-row">
              <div class="wording-body">
                <div class="wording-pair">
                  <div class="wording-cell is-original">
                    <span class="quote-label">{{ $t('match.originalBullet') }}</span>
                    <p>{{ w.original_text || w.original_bullet }}</p>
                  </div>
                  <div class="wording-cell is-suggested">
                    <span class="quote-label">{{ $t('match.suggestedBullet') }}</span>
                    <p>{{ w.suggested_revision || w.improved_bullet }}</p>
                  </div>
                </div>
                <p class="row-note"><span>{{ $t('match.rationale') }}:</span> {{ w.rationale }}</p>
              </div>
            </li>
          </ul>
        </section>

        <section v-show="activeFilter === 'all' || activeFilter === 'risks'" class="wb-panel" aria-labelledby="risks-title">
          <div class="wb-section-head">
            <h2 id="risks-title">{{ $t('match.risksTitle') }}</h2>
            <span class="ledger-count">{{ filteredRisks.length }} items</span>
          </div>

          <div v-if="!filteredRisks.length" class="state-inline">
            No likely interview questions identified.
          </div>

          <ul v-else class="evidence-register">
            <li v-for="(risk, idx) in filteredRisks" :key="idx" class="risk-row">
              <span class="risk-bullet" aria-hidden="true" />
              <p>{{ risk }}</p>
            </li>
          </ul>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.match-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 1rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green-ink);
  font-size: 0.84rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.match-pill strong {
  font-size: 1.05rem;
  font-weight: 800;
}

.match-dot {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 50%;
  background: var(--accent-green);
}

.match-pill[data-state="caution"] {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}

.match-pill[data-state="caution"] .match-dot {
  background: var(--accent-amber);
}

.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.filter-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2.4rem;
  padding: 0.4rem 0.9rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 150ms ease, color 150ms ease, border-color 150ms ease;
}

.filter-tab:hover {
  background: var(--bg-elevated);
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.filter-tab.is-active {
  background: var(--btn-primary-bg);
  border-color: transparent;
  color: var(--btn-primary-fg);
}

.filter-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.search-field {
  width: min(100%, 20rem);
}

.search-input-wrap {
  position: relative;
}

.search-icon {
  position: absolute;
  left: 0.85rem;
  top: 50%;
  transform: translateY(-50%);
  width: 0.95rem;
  height: 0.95rem;
  color: var(--ink-muted);
  pointer-events: none;
}

.search-input {
  padding-left: 2.35rem;
  border-radius: var(--radius-pill);
}

.ledger-stack {
  display: grid;
  gap: 1.25rem;
}

.ledger-count {
  padding: 0.18rem 0.6rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-size: 0.75rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.evidence-register {
  margin: 0;
  padding: 0;
  list-style: none;
}

.evidence-row {
  padding: 1.15rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.evidence-row:last-child,
.risk-row:last-child {
  border-bottom: 0;
}

.row-body,
.wording-body {
  display: grid;
  gap: 0.7rem;
  min-width: 0;
}

.row-top {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.row-top h3 {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
}

.row-pill {
  padding: 0.2rem 0.65rem;
  border-radius: var(--radius-pill);
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: capitalize;
}

.row-pill.is-supported {
  background: var(--accent-green-dim);
  border: 1px solid var(--accent-green-border);
  color: var(--accent-green-ink);
}

.row-pill.is-gap {
  background: var(--accent-coral-dim);
  border: 1px solid var(--accent-coral-border);
  color: var(--accent-coral);
}

.row-link {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--brand-blue);
  font-size: 0.82rem;
  font-weight: 650;
  text-decoration: none;
}

.row-link:hover { text-decoration: underline; }
.link-icon { width: 0.85rem; height: 0.85rem; }

.quote-block {
  display: grid;
  gap: 0.3rem;
  padding: 0.8rem 1rem;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
}

.quote-label {
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.66rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.quote-block blockquote {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.875rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.row-note {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.84rem;
  line-height: 1.55;
}

.row-note span {
  color: var(--ink-primary);
  font-weight: 650;
}

.strategy-note {
  margin: 0;
  padding: 0.75rem 1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--ink-primary);
  font-size: 0.84rem;
  line-height: 1.55;
}

.strategy-note span {
  color: var(--accent-amber);
  font-weight: 700;
}

.wording-pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.85rem;
}

.wording-cell {
  display: grid;
  gap: 0.35rem;
  padding: 0.85rem 1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
}

.wording-cell.is-original p {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.84rem;
  line-height: 1.55;
  text-decoration: line-through;
}

.wording-cell.is-suggested {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
}

.wording-cell.is-suggested .quote-label {
  color: var(--accent-green-ink);
}

.wording-cell.is-suggested p {
  margin: 0;
  color: var(--accent-green-ink);
  font-size: 0.86rem;
  font-weight: 500;
  line-height: 1.55;
}

.risk-row {
  display: flex;
  align-items: flex-start;
  gap: 0.75rem;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.risk-bullet {
  width: 0.5rem;
  height: 0.5rem;
  margin-top: 0.5rem;
  border-radius: 9999px;
  background: var(--brand-blue);
  flex: none;
}

.risk-row p {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.9rem;
  line-height: 1.55;
}

.state-inline {
  padding: 1.25rem;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.analysis-loading { display: grid; gap: 0.85rem; }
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
