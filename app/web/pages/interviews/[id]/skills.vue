<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { getSkillNodeLabel, getSkillNodeStatusCategory } from '~/features/interviews/utils/interview.util'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceKnowledge } = useInterviewService()

const { data: graphData, pending, error, refresh } = await useAsyncData(
  `skills-map-${workspaceId.value}`,
  () => getWorkspaceKnowledge(workspaceId.value)
)

const activeCategory = ref<string>('all')
const statusFilter = ref<'all' | 'matched' | 'in_progress' | 'gap'>('all')
const searchQuery = ref<string>('')

/**
 * Filter options for skills: `'all'` followed by the distinct categories found
 * in the knowledge graph nodes (insertion order).
 */
const categories = computed(() => {
  const set = new Set<string>()
  for (const n of graphData.value?.nodes || []) {
    if (n.category) set.add(n.category)
  }
  return ['all', ...Array.from(set)]
})

/**
 * Aggregate counts across all skill nodes.
 * `inProgress` and `gap` partition nodes that are not `matched`.
 * @returns `{ total, matched, inProgress, gap }` counts.
 */
const stats = computed(() => {
  const nodes = graphData.value?.nodes || []
  let matched = 0
  let inProgress = 0
  let gap = 0
  for (const n of nodes) {
    const cat = getSkillNodeStatusCategory(n)
    if (cat === 'matched') matched++
    else if (cat === 'in_progress') inProgress++
    else gap++
  }
  return { total: nodes.length, matched, inProgress, gap }
})

/**
 * Skill nodes passing the search text, category and status filters.
 * Search is a case-insensitive substring match on the node's display label;
 * category and status must match exactly (or their filter is `all`).
 */
const filteredNodes = computed(() => {
  const list = graphData.value?.nodes || []
  return list.filter((n) => {
    const label = getSkillNodeLabel(n).toLowerCase()
    const matchesSearch = !searchQuery.value.trim() || label.includes(searchQuery.value.trim().toLowerCase())
    const matchesCat = activeCategory.value === 'all' || n.category === activeCategory.value
    const statusCat = getSkillNodeStatusCategory(n)
    const matchesStatus = statusFilter.value === 'all' || statusCat === statusFilter.value
    return matchesSearch && matchesCat && matchesStatus
  })
})
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('skills.title') }}</h1>
        <p class="wb-page-lede">Skills from your resume and the role, with evidence and study gaps.</p>
      </div>

      <div class="search-field">
        <label class="sr-only" for="skill-search">{{ $t('skills.searchPlaceholder') }}</label>
        <input
          id="skill-search"
          v-model="searchQuery"
          type="search"
          class="wb-input"
          :placeholder="$t('skills.searchPlaceholder')"
          autocomplete="off"
        >
      </div>
    </header>

    <section v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>Could not load skills</h2>
      <p>{{ error.message || 'Could not load skills.' }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">{{ $t('common.retry') }}</button>
    </section>

    <section v-else-if="pending" class="skills-loading" aria-label="Loading skills" aria-busy="true">
      <div class="wb-skeleton loading-strip" />
      <div class="loading-grid">
        <div v-for="n in 6" :key="n" class="wb-skeleton loading-card" />
      </div>
    </section>

    <template v-else>
      <section class="wb-telemetry-strip tally-strip" aria-label="Skill readiness summary">
        <button
          type="button"
          class="tally-cell"
          :class="{ 'is-active': statusFilter === 'all' }"
          :aria-pressed="statusFilter === 'all'"
          @click="statusFilter = 'all'"
        >
          <span class="wb-telemetry-label">{{ $t('match.filters.all') }}</span>
          <strong>{{ stats.total }}</strong>
        </button>
        <button
          type="button"
          class="tally-cell"
          data-state="matched"
          :class="{ 'is-active': statusFilter === 'matched' }"
          :aria-pressed="statusFilter === 'matched'"
          @click="statusFilter = 'matched'"
        >
          <span class="tally-mark" aria-hidden="true" />
          <span class="wb-telemetry-label">{{ $t('skills.matched') }}</span>
          <strong>{{ stats.matched }}</strong>
        </button>
        <button
          type="button"
          class="tally-cell"
          data-state="in_progress"
          :class="{ 'is-active': statusFilter === 'in_progress' }"
          :aria-pressed="statusFilter === 'in_progress'"
          @click="statusFilter = 'in_progress'"
        >
          <span class="tally-mark" aria-hidden="true" />
          <span class="wb-telemetry-label">{{ $t('skills.inProgress') }}</span>
          <strong>{{ stats.inProgress }}</strong>
        </button>
        <button
          type="button"
          class="tally-cell"
          data-state="gap"
          :class="{ 'is-active': statusFilter === 'gap' }"
          :aria-pressed="statusFilter === 'gap'"
          @click="statusFilter = 'gap'"
        >
          <span class="tally-mark" aria-hidden="true" />
          <span class="wb-telemetry-label">{{ $t('skills.gap') }}</span>
          <strong>{{ stats.gap }}</strong>
        </button>
      </section>

      <section class="category-row" aria-label="Skill categories">
        <span class="row-caption">Categories</span>
        <div class="category-tabs" role="group" aria-label="Filter by skill category">
          <button
            v-for="cat in categories"
            :key="cat"
            type="button"
            class="category-tab"
            :class="{ 'is-active': activeCategory === cat }"
            :aria-pressed="activeCategory === cat"
            @click="activeCategory = cat"
          >
            {{ cat === 'all' ? $t('skills.allCategories') : cat.replace(/_/g, ' ') }}
          </button>
        </div>
        <span class="result-count">{{ filteredNodes.length }} of {{ stats.total }}</span>
      </section>

      <section v-if="!filteredNodes.length" class="wb-state">
        <h2>No skills in this view</h2>
        <p>No skills match the selected category and readiness filter.</p>
      </section>

      <section v-else class="wb-panel" aria-label="Skills">
        <div class="skill-register">
          <article
            v-for="(node, index) in filteredNodes"
            :key="node.id || node.slug || node.name"
            class="skill-row"
            :data-state="getSkillNodeStatusCategory(node)"
          >
            <span class="row-gutter" aria-hidden="true" />
            <span class="row-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
            <div class="skill-main">
              <h2 :title="getSkillNodeLabel(node)">{{ getSkillNodeLabel(node) }}</h2>
              <span class="skill-meta">
                {{ (node.category || 'general').replace(/_/g, ' ') }} · {{ node.importance || 'standard' }}
              </span>
            </div>
            <span class="status-stamp">
              <span class="status-dot" aria-hidden="true" />
              {{ getSkillNodeStatusCategory(node) === 'matched' ? $t('skills.matched') : (getSkillNodeStatusCategory(node) === 'in_progress' ? $t('skills.inProgress') : $t('skills.gap')) }}
            </span>
          </article>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.search-field { width: min(100%, 19rem); flex: none; }

.tally-cell {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-height: 3.1rem;
  padding: 0.6rem 0.9rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  text-align: left;
  cursor: pointer;
}

.tally-cell:last-child { border-right: 0; }
.tally-cell:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.tally-cell.is-active { background: var(--bg-active); color: var(--ink-primary); }
.tally-cell strong { margin-left: auto; font: 650 1.15rem/1 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; color: var(--ink-primary); }

.tally-mark { width: 0.48rem; height: 0.48rem; border-radius: 50%; flex: none; background: var(--accent-teal); }
.tally-cell[data-state="in_progress"] .tally-mark { background: var(--accent-amber); }
.tally-cell[data-state="gap"] .tally-mark { background: var(--accent-coral); }

.category-row {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  flex-wrap: wrap;
}

.row-caption {
  color: var(--ink-muted);
  font: 600 0.65rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.category-tabs {
  display: flex;
  flex-wrap: wrap;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  overflow: hidden;
}

.category-tab {
  min-height: 2.15rem;
  padding: 0.3rem 0.6rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.66rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  cursor: pointer;
}

.category-tab:last-child { border-right: 0; }
.category-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.category-tab.is-active { background: var(--bg-active); color: var(--accent-teal); }

.result-count {
  margin-left: auto;
  color: var(--ink-muted);
  font: 500 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.skill-register {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(22rem, 1fr));
}

.skill-row {
  display: grid;
  grid-template-columns: 3px 1.8rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.7rem;
  padding: 0.75rem 0.9rem 0.75rem 0;
  border-bottom: 1px solid var(--border-hairline);
  border-right: 1px solid var(--border-hairline);
}

.skill-row:hover { background: var(--bg-elevated); }

.row-gutter { align-self: stretch; background: var(--accent-teal); }
.skill-row[data-state="in_progress"] .row-gutter { background: var(--accent-amber); }
.skill-row[data-state="gap"] .row-gutter { background: var(--accent-coral); }

.row-index {
  color: var(--ink-muted);
  font: 600 0.68rem/1 "JetBrains Mono", ui-monospace, monospace;
}

.skill-main { display: grid; gap: 0.15rem; min-width: 0; }
.skill-main h2 { margin: 0; font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }
.skill-meta { font: 400 0.7rem/1.3 "JetBrains Mono", ui-monospace, monospace; color: var(--ink-muted); text-transform: capitalize; }

.status-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.18rem 0.42rem;
  border-radius: 2px;
  border: 1px solid var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font: 600 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  white-space: nowrap;
}

.status-dot { width: 0.36rem; height: 0.36rem; border-radius: 50%; background: currentColor; }

.skill-row[data-state="in_progress"] .status-stamp {
  color: var(--accent-amber);
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
}

.skill-row[data-state="gap"] .status-stamp {
  color: var(--accent-coral);
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
}

.skills-loading { display: grid; gap: 0.75rem; }
.loading-strip { height: 3.1rem; }
.loading-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr)); gap: 0.75rem; }
.loading-card { height: 4.5rem; }

@media (max-width: 850px) {
  .search-field { width: 100%; }
  .tally-cell:nth-child(2) { border-right: 0; }
  .tally-cell:nth-child(-n+2) { border-bottom: 1px solid var(--border-hairline); }
}

@media (max-width: 560px) {
  .tally-cell, .tally-cell:nth-child(2) { border-right: 0; border-bottom: 1px solid var(--border-hairline); min-height: 44px; }
  .tally-cell:last-child { border-bottom: 0; }
  .category-tab { min-height: 44px; }
  .result-count { margin-left: 0; }
  .skill-register { grid-template-columns: minmax(0, 1fr); }
  .skill-row { border-right: 0; }
}
</style>
