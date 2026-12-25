<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { X, GitBranch, Calendar, Layers, ArrowRight } from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { KnowledgeSkillNode } from '~/features/interviews/models/interview.model'
import { getSkillNodeLabel, getSkillNodeStatusCategory } from '~/features/interviews/utils/interview.util'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceKnowledge } = useInterviewService()

const { data: graphData, pending, error, refresh } = await useAsyncData(
  () => `skills-map-${workspaceId.value}`,
  () => getWorkspaceKnowledge(workspaceId.value),
  { watch: [workspaceId] }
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

const selectedSkill = ref<KnowledgeSkillNode | null>(null)
const isSkillDrawerOpen = computed(() => selectedSkill.value !== null)

const openSkillDetail = (node: KnowledgeSkillNode) => {
  selectedSkill.value = node
}

const closeSkillDetail = () => {
  selectedSkill.value = null
}

const handleSkillKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape' && isSkillDrawerOpen.value) {
    closeSkillDetail()
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleSkillKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleSkillKeydown)
})

const findSkillNodeByRef = (refName: string): KnowledgeSkillNode | null => {
  const norm = refName.trim().toLowerCase()
  return (
    (graphData.value?.nodes || []).find(
      (n) =>
        n.name.toLowerCase() === norm ||
        n.slug.toLowerCase() === norm ||
        n.id.toLowerCase() === norm,
    ) || null
  )
}

const getSkillConnections = (node: KnowledgeSkillNode) => {
  const edges = graphData.value?.edges || []
  const nodeName = node.name.toLowerCase()
  const nodeSlug = node.slug.toLowerCase()
  const matchesNode = (val: string) => {
    const v = val.trim().toLowerCase()
    return v === nodeName || v === nodeSlug || v === node.id.toLowerCase()
  }

  const prerequisites: { label: string; relation: string; node: KnowledgeSkillNode | null }[] = []
  const dependentsAndRelated: { label: string; relation: string; node: KnowledgeSkillNode | null }[] = []

  for (const edge of edges) {
    if (matchesNode(edge.target)) {
      prerequisites.push({
        label: edge.source,
        relation: edge.relation,
        node: findSkillNodeByRef(edge.source),
      })
    } else if (matchesNode(edge.source)) {
      dependentsAndRelated.push({
        label: edge.target,
        relation: edge.relation,
        node: findSkillNodeByRef(edge.target),
      })
    }
  }
  return { prerequisites, dependentsAndRelated }
}

const selectedSkillConnections = computed(() => {
  if (!selectedSkill.value) return { prerequisites: [], dependentsAndRelated: [] }
  return getSkillConnections(selectedSkill.value)
})

const formatSkillDate = (raw?: string | null): string => {
  if (!raw) return 'Not recorded'
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return raw
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const getSkillDescription = (node: KnowledgeSkillNode): string => {
  if (node.description?.trim()) return node.description.trim()
  const status = getSkillNodeStatusCategory(node)
  const cat = (node.category || 'general').replace(/_/g, ' ')
  const imp = node.importance || 'standard'
  if (status === 'matched') {
    return `${getSkillNodeLabel(node)} is a ${imp} ${cat} skill supported by your resume evidence. Review edge cases and system trade-offs before interviews.`
  }
  if (status === 'in_progress') {
    return `${getSkillNodeLabel(node)} is a ${imp} ${cat} skill currently in progress. Deepen hands-on examples and failure modes.`
  }
  return `${getSkillNodeLabel(node)} is a ${imp} ${cat} skill identified as a study gap for this role. Prioritize its prerequisites and core concepts.`
}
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
        <AppSearchInput
          id="skill-search"
          v-model="searchQuery"
          :placeholder="$t('skills.searchPlaceholder')"
        />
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
          <button
            v-for="(node, index) in filteredNodes"
            :key="node.id || node.slug || node.name"
            type="button"
            class="skill-row"
            :class="{ 'is-selected': selectedSkill?.slug === node.slug }"
            :data-state="getSkillNodeStatusCategory(node)"
            @click="openSkillDetail(node)"
          >
            <span class="row-gutter" aria-hidden="true" />
            <span class="row-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
            <div class="skill-main">
              <h2 :title="getSkillNodeLabel(node)">{{ getSkillNodeLabel(node) }}</h2>
              <span class="skill-meta">
                {{ (node.category || 'general').replace(/_/g, ' ') }} · {{ node.importance || 'standard' }}
                <template v-if="getSkillConnections(node).prerequisites.length + getSkillConnections(node).dependentsAndRelated.length > 0">
                  · {{ getSkillConnections(node).prerequisites.length + getSkillConnections(node).dependentsAndRelated.length }} links
                </template>
              </span>
            </div>
            <div class="skill-row-right">
              <span class="status-stamp">
                <span class="status-dot" aria-hidden="true" />
                {{ getSkillNodeStatusCategory(node) === 'matched' ? $t('skills.matched') : (getSkillNodeStatusCategory(node) === 'in_progress' ? $t('skills.inProgress') : $t('skills.gap')) }}
              </span>
              <ArrowRight class="row-chevron" aria-hidden="true" />
            </div>
          </button>
        </div>
      </section>
    </template>

    <Teleport to="body">
      <Transition name="skill-backdrop">
        <div
          v-if="isSkillDrawerOpen"
          class="skill-drawer-backdrop"
          aria-hidden="true"
          @click="closeSkillDetail"
        />
      </Transition>
      <Transition name="skill-slide-left">
        <aside
          v-if="selectedSkill"
          class="skill-detail-drawer"
          role="dialog"
          aria-modal="true"
          :aria-label="getSkillNodeLabel(selectedSkill)"
        >
          <header class="drawer-head">
            <div class="drawer-title-group">
              <span class="drawer-kicker">{{ (selectedSkill.category || 'general').replace(/_/g, ' ') }}</span>
              <h2>{{ getSkillNodeLabel(selectedSkill) }}</h2>
            </div>
            <button type="button" class="drawer-close-btn" aria-label="Close skill details" @click="closeSkillDetail">
              <X class="btn-icon" aria-hidden="true" />
            </button>
          </header>

          <div class="drawer-body">
            <div class="drawer-badges" :data-state="getSkillNodeStatusCategory(selectedSkill)">
              <span class="status-stamp">
                <span class="status-dot" aria-hidden="true" />
                {{ getSkillNodeStatusCategory(selectedSkill) === 'matched' ? $t('skills.matched') : (getSkillNodeStatusCategory(selectedSkill) === 'in_progress' ? $t('skills.inProgress') : $t('skills.gap')) }}
              </span>
              <span class="meta-pill">Importance: {{ selectedSkill.importance || 'standard' }}</span>
              <span class="meta-pill">
                <Layers class="meta-icon" aria-hidden="true" />
                {{ (selectedSkill.category || 'general').replace(/_/g, ' ') }}
              </span>
            </div>

            <section class="drawer-section">
              <h3>Detailed Description</h3>
              <p class="drawer-description">{{ getSkillDescription(selectedSkill) }}</p>
            </section>

            <section class="drawer-section drawer-dates">
              <div class="date-cell">
                <span class="date-label">
                  <Calendar class="meta-icon" aria-hidden="true" />
                  Created
                </span>
                <strong>{{ formatSkillDate(selectedSkill.created_at) }}</strong>
              </div>
              <div class="date-cell">
                <span class="date-label">
                  <Calendar class="meta-icon" aria-hidden="true" />
                  Updated
                </span>
                <strong>{{ formatSkillDate(selectedSkill.updated_at) }}</strong>
              </div>
            </section>

            <section class="drawer-section">
              <h3>
                <GitBranch class="meta-icon" aria-hidden="true" />
                Dependencies (Prerequisites)
              </h3>
              <ul v-if="selectedSkillConnections.prerequisites.length" class="relation-list">
                <li v-for="(rel, rIdx) in selectedSkillConnections.prerequisites" :key="`pre-${rIdx}`">
                  <button
                    v-if="rel.node"
                    type="button"
                    class="relation-chip is-clickable"
                    @click="openSkillDetail(rel.node)"
                  >
                    <span>{{ rel.label }}</span>
                    <small>{{ rel.relation.replace(/_/g, ' ') }}</small>
                  </button>
                  <span v-else class="relation-chip">
                    <span>{{ rel.label }}</span>
                    <small>{{ rel.relation.replace(/_/g, ' ') }}</small>
                  </span>
                </li>
              </ul>
              <p v-else class="drawer-empty">No upstream prerequisites recorded.</p>
            </section>

            <section class="drawer-section">
              <h3>
                <GitBranch class="meta-icon" aria-hidden="true" />
                Related &amp; Dependent Skills
              </h3>
              <ul v-if="selectedSkillConnections.dependentsAndRelated.length" class="relation-list">
                <li v-for="(rel, rIdx) in selectedSkillConnections.dependentsAndRelated" :key="`rel-${rIdx}`">
                  <button
                    v-if="rel.node"
                    type="button"
                    class="relation-chip is-clickable"
                    @click="openSkillDetail(rel.node)"
                  >
                    <span>{{ rel.label }}</span>
                    <small>{{ rel.relation.replace(/_/g, ' ') }}</small>
                  </button>
                  <span v-else class="relation-chip">
                    <span>{{ rel.label }}</span>
                    <small>{{ rel.relation.replace(/_/g, ' ') }}</small>
                  </span>
                </li>
              </ul>
              <p v-else class="drawer-empty">No related or downstream skills recorded.</p>
            </section>
          </div>
        </aside>
      </Transition>
    </Teleport>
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
  width: 100%;
  padding: 0.8rem 0.9rem 0.8rem 0;
  border: 0;
  border-bottom: 1px solid var(--border-hairline);
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color 140ms ease;
}

.skill-row:hover,
.skill-row.is-selected { background: var(--bg-elevated); }

.skill-row-right {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.row-chevron {
  width: 0.9rem;
  height: 0.9rem;
  color: var(--ink-muted);
  transition: transform 140ms ease, color 140ms ease;
}

.skill-row:hover .row-chevron {
  color: var(--brand-blue);
  transform: translateX(2px);
}

.skill-drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 70;
  background: rgba(15, 23, 42, 0.46);
  backdrop-filter: blur(3px);
}

.skill-detail-drawer {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  z-index: 75;
  width: min(92vw, 30rem);
  display: flex;
  flex-direction: column;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-strong);
  box-shadow: var(--shadow-media);
}

.drawer-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 1.25rem 1.35rem;
  border-bottom: 1px solid var(--border-hairline);
}

.drawer-title-group {
  display: grid;
  gap: 0.25rem;
}

.drawer-kicker {
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--accent-teal);
}

.drawer-head h2 {
  margin: 0;
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--ink-primary);
}

.drawer-close-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.1rem;
  height: 2.1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
  cursor: pointer;
}

.drawer-close-btn:hover {
  color: var(--ink-primary);
  border-color: var(--border-strong);
}

.btn-icon {
  width: 1rem;
  height: 1rem;
}

.drawer-body {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 1.25rem 1.35rem;
  display: grid;
  gap: 1.25rem;
  align-content: start;
}

.drawer-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.drawer-badges[data-state="in_progress"] .status-stamp {
  color: var(--accent-amber);
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
}

.drawer-badges[data-state="gap"] .status-stamp {
  color: var(--accent-coral);
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
}

.meta-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.2rem 0.55rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  color: var(--ink-secondary);
  text-transform: capitalize;
}

.meta-icon {
  width: 0.8rem;
  height: 0.8rem;
}

.drawer-section {
  display: grid;
  gap: 0.5rem;
}

.drawer-section h3 {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ink-muted);
}

.drawer-description {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.6;
  color: var(--ink-secondary);
}

.drawer-dates {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.75rem;
  padding: 0.85rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
}

.date-cell {
  display: grid;
  gap: 0.25rem;
}

.date-label {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.72rem;
  color: var(--ink-muted);
}

.date-cell strong {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--ink-primary);
}

.relation-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.relation-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.4rem 0.7rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-primary);
  font-size: 0.8rem;
  font-weight: 600;
}

.relation-chip small {
  font-family: var(--font-mono);
  font-size: 0.65rem;
  color: var(--ink-muted);
  text-transform: uppercase;
}

.relation-chip.is-clickable {
  cursor: pointer;
  transition: border-color 140ms ease, background-color 140ms ease;
}

.relation-chip.is-clickable:hover {
  border-color: var(--brand-blue);
  background: var(--bg-active);
}

.drawer-empty {
  margin: 0;
  font-size: 0.82rem;
  color: var(--ink-muted);
}

.skill-backdrop-enter-active,
.skill-backdrop-leave-active {
  transition: opacity 200ms ease;
}

.skill-backdrop-enter-from,
.skill-backdrop-leave-to {
  opacity: 0;
}

.skill-slide-left-enter-active,
.skill-slide-left-leave-active {
  transition: transform 240ms cubic-bezier(0.22, 1, 0.36, 1);
}

.skill-slide-left-enter-from,
.skill-slide-left-leave-to {
  transform: translateX(-100%);
}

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
