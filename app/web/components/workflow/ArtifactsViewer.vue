<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  FileText,
  HelpCircle,
  ExternalLink,
  ShieldCheck,
  Search,
  Filter,
  Layers,
  ChevronDown,
  ChevronUp,
  CheckCircle,
} from 'lucide-vue-next'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import type { Artifact, ArtifactType } from '~/models/generated/workflows.v1'

const props = defineProps<{
  artifacts: Artifact[]
}>()

const emit = defineEmits<{
  (e: 'select-task', taskId: string): void
  (e: 'select-execution', executionId: string): void
}>()

const filterType = ref<string>('all')
const searchQuery = ref<string>('')
const expandedArtifacts = ref<Record<string, boolean>>({})

/**
 * Toggle the expanded content state of an artifact.
 *
 * @param id Artifact ID.
 */
const toggleExpand = (id: string) => {
  expandedArtifacts.value[id] = !expandedArtifacts.value[id]
}

/**
 * Sorted, unique artifact types present in the provided artifacts, used to
 * populate the type filter.
 */
const artifactTypes = computed(() => {
  const set = new Set<string>()
  for (const a of props.artifacts) {
    if (a.type) {
      set.add(a.type)
    }
  }
  return Array.from(set).sort()
})

/**
 * Artifacts matching the selected type and a case-insensitive search over title
 * and serialized content. Preserves input order.
 */
const filteredArtifacts = computed(() => {
  return props.artifacts.filter((a) => {
    if (filterType.value !== 'all' && a.type !== filterType.value) {
      return false
    }

    if (searchQuery.value.trim()) {
      const q = searchQuery.value.toLowerCase()
      const titleMatch = a.title.toLowerCase().includes(q)
      const contentMatch = JSON.stringify(a.content).toLowerCase().includes(q)
      if (!titleMatch && !contentMatch) return false
    }

    return true
  })
})

/**
 * Presentation config for an artifact type.
 *
 * @param type Artifact type; omitted/unknown values fall back to a generic
 *   artifact config using the raw type string as its label.
 * @returns Badge class, icon component, and human-readable label.
 */
const getTypeConfig = (type?: ArtifactType) => {
  switch (type) {
    case 'research_report':
      return {
        badge: 'np-badge-ink',
        icon: FileText,
        label: 'Research report',
      }
    case 'finding':
      return {
        badge: 'np-badge-teal',
        icon: CheckCircle,
        label: 'Finding',
      }
    case 'evidence':
      return {
        badge: 'np-badge-teal',
        icon: ShieldCheck,
        label: 'Evidence',
      }
    case 'question_set':
      return {
        badge: 'np-badge-ink',
        icon: HelpCircle,
        label: 'Question set',
      }
    case 'recommendation':
      return {
        badge: 'np-badge-amber',
        icon: Layers,
        label: 'Recommendation',
      }
    case 'validation_result':
      return {
        badge: 'np-badge-muted',
        icon: ShieldCheck,
        label: 'Validation result',
      }
    default:
      return {
        badge: 'np-badge-muted',
        icon: FileText,
        label: type || 'Artifact',
      }
  }
}
</script>

<template>
  <div class="artifacts">
    <div class="artifacts-toolbar">
      <div class="artifacts-filter">
        <Filter class="toolbar-icon" aria-hidden="true" />
        <select v-model="filterType" class="filter-control">
          <option value="all">All artifact types ({{ artifacts.length }})</option>
          <option v-for="t in artifactTypes" :key="t" :value="t">{{ t }}</option>
        </select>
      </div>

      <div class="artifacts-search">
        <input
          v-model="searchQuery"
          type="text"
          placeholder="Search artifacts..."
          class="search-input"
          aria-label="Search artifacts"
        />
        <Search class="search-icon" aria-hidden="true" />
      </div>
    </div>

    <div v-if="filteredArtifacts.length === 0" class="artifacts-empty">
      No artifacts match your filters.
    </div>

    <div v-else class="artifact-list">
      <article
        v-for="art in filteredArtifacts"
        :key="art.id"
        class="artifact-card"
        data-testid="artifact-card"
        :data-artifact-type="art.type"
      >
        <header class="artifact-head">
          <div class="artifact-heading">
            <div class="artifact-badges">
              <span class="artifact-badge" :class="getTypeConfig(art.type).badge">
                <component :is="getTypeConfig(art.type).icon" class="badge-icon" aria-hidden="true" />
                <span>{{ getTypeConfig(art.type).label }}</span>
              </span>
              <span class="artifact-id">{{ art.id }}</span>
            </div>
            <h3 class="artifact-title">{{ art.title }}</h3>
          </div>

          <div class="artifact-actions">
            <button
              v-if="art.task_id"
              type="button"
              class="artifact-link"
              @click="emit('select-task', art.task_id)"
            >
              <span>Task: {{ art.task_id }}</span>
            </button>
            <button
              v-if="art.agent_execution_id"
              type="button"
              class="artifact-link"
              data-testid="artifact-agent-link"
              @click="emit('select-execution', art.agent_execution_id)"
            >
              <span>Agent: {{ art.agent_execution_id }}</span>
            </button>
            <button
              type="button"
              class="artifact-expand"
              :aria-expanded="Boolean(expandedArtifacts[art.id])"
              aria-label="Toggle artifact content"
              @click="toggleExpand(art.id)"
            >
              <ChevronUp v-if="expandedArtifacts[art.id]" class="expand-icon" aria-hidden="true" />
              <ChevronDown v-else class="expand-icon" aria-hidden="true" />
            </button>
          </div>
        </header>

        <div v-if="art.type === 'evidence' && art.evidence" class="evidence-block">
          <div class="evidence-meta">
            <a
              v-if="safeExternalHttpUrl(art.evidence.source_url)"
              :href="safeExternalHttpUrl(art.evidence.source_url)"
              target="_blank"
              rel="noopener noreferrer"
              class="evidence-source"
            >
              <span>{{ art.evidence.title || art.evidence.source_url }}</span>
              <ExternalLink class="external-icon" aria-hidden="true" />
            </a>
            <div class="evidence-facts">
              <span v-if="art.evidence.confidence !== undefined">Confidence: {{ Math.round(art.evidence.confidence * 100) }}%</span>
              <span>Retrieved: {{ art.evidence.retrieved_at }}</span>
            </div>
          </div>

          <blockquote class="evidence-quote">"{{ art.evidence.snippet }}"</blockquote>
        </div>

        <div v-if="expandedArtifacts[art.id]" class="artifact-content">
          <pre class="artifact-pre">{{ JSON.stringify(art.content, null, 2) }}</pre>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.artifacts {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.artifacts-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.artifacts-filter {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}
.toolbar-icon,
.search-icon {
  width: 0.8rem;
  height: 0.8rem;
  color: var(--ink-muted);
}
.filter-control,
.search-input {
  min-height: 2rem;
  padding: 0.25rem 0.55rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font: 500 0.75rem/1.4 var(--font-mono);
}
.search-input {
  width: 100%;
  padding-left: 1.9rem;
}
.search-input::placeholder {
  color: var(--ink-muted);
}
.artifacts-search {
  position: relative;
  width: 100%;
  max-width: 16rem;
}
.search-icon {
  position: absolute;
  left: 0.55rem;
  top: 50%;
  transform: translateY(-50%);
  pointer-events: none;
}
.artifacts-empty {
  padding: 2.5rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  text-align: center;
  color: var(--ink-muted);
  font: 500 0.75rem/1.5 var(--font-mono);
}
.artifact-list {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}
.artifact-card {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  overflow: hidden;
}
.artifact-card:hover {
  border-color: var(--border-strong);
}
.artifact-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.6rem;
  padding: 0.7rem 0.85rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-chrome);
}
.artifact-heading {
  min-width: 0;
}
.artifact-badges {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}
.artifact-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.08rem 0.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.65rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.np-badge-ink { border-color: var(--border-strong); color: var(--ink-primary); }
.np-badge-teal { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.np-badge-amber { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.np-badge-muted { border-color: var(--border-hairline); color: var(--ink-muted); }
.badge-icon {
  width: 0.68rem;
  height: 0.68rem;
  flex: none;
}
.artifact-id {
  color: var(--ink-muted);
  font: 500 0.6875rem/1.5 var(--font-mono);
}
.artifact-title {
  margin: 0.25rem 0 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-primary);
  font-size: 0.875rem;
  font-weight: 600;
}
.artifact-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: none;
}
.artifact-link {
  border: 0;
  background: transparent;
  color: var(--accent-teal);
  font: 600 0.6875rem/1.4 var(--font-mono);
  cursor: pointer;
}
.artifact-link:hover {
  text-decoration: underline;
}
.artifact-expand {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.9rem;
  height: 1.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-muted);
  cursor: pointer;
}
.artifact-expand:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}
.expand-icon {
  width: 0.85rem;
  height: 0.85rem;
}
.evidence-block {
  padding: 0.7rem 0.85rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.evidence-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.5 var(--font-mono);
}
.evidence-source {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  max-width: 28rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--accent-teal);
  font-weight: 600;
  text-decoration: none;
}
.evidence-source:hover {
  text-decoration: underline;
}
.external-icon {
  width: 0.68rem;
  height: 0.68rem;
  flex: none;
}
.evidence-facts {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  flex: none;
}
.evidence-quote {
  margin: 0;
  padding: 0.55rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-family: var(--font-sans);
  font-size: 0.8125rem;
  line-height: 1.55;
}
.artifact-content {
  padding: 0.7rem 0.85rem;
  background: var(--bg-terminal);
  border-top: 1px solid var(--border-hairline);
  color: var(--ink-primary);
  overflow-x: auto;
  max-height: 24rem;
}
.artifact-pre {
  margin: 0;
  font: 500 0.75rem/1.55 var(--font-mono);
  white-space: pre-wrap;
}
@media (min-width: 640px) {
  .artifacts-search {
    width: 16rem;
  }
}
</style>
