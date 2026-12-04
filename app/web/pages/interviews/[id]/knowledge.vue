<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and request. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceKnowledge } = useInterviewService()

const { data: graphData, pending, error, refresh } = await useAsyncData(
  `knowledge-graph-${workspaceId.value}`,
  () => getWorkspaceKnowledge(workspaceId.value)
)

/** Number of nodes in the knowledge graph; 0 while loading or when the graph is empty. */
const graphNodeCount = computed(() => graphData.value?.nodes?.length ?? 0)
/** Number of edges in the knowledge graph; 0 while loading or when the graph is empty. */
const graphEdgeCount = computed(() => graphData.value?.edges?.length ?? 0)
</script>

<template>
  <div class="wb-page graph-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('knowledge.title') }}</h1>
        <p class="wb-page-lede">{{ $t('knowledge.subtitle') }}</p>
      </div>

      <div class="graph-facts">
        <div class="fact-cell">
          <span>Skills</span>
          <strong>{{ graphData ? graphNodeCount : '—' }}</strong>
        </div>
        <div class="fact-cell">
          <span>Prerequisites</span>
          <strong>{{ graphData ? graphEdgeCount : '—' }}</strong>
        </div>
      </div>
    </header>

    <section class="wb-panel graph-key" aria-label="Readiness key">
      <span class="key-caption">Readiness key</span>
      <span class="key-item" data-state="matched"><span class="key-mark" aria-hidden="true" />{{ $t('knowledge.matchedCompetency') }}</span>
      <span class="key-item" data-state="in_progress"><span class="key-mark" aria-hidden="true" />{{ $t('knowledge.inProgress') }}</span>
      <span class="key-item" data-state="gap"><span class="key-mark" aria-hidden="true" />{{ $t('knowledge.skillGap') }}</span>
      <span class="key-note">Select a skill to see its category, importance, and readiness.</span>
    </section>

    <section v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>Could not load the knowledge graph</h2>
      <p>{{ error.message || 'Could not load the knowledge graph.' }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">{{ $t('common.retry') }}</button>
    </section>

    <section v-else-if="pending" class="wb-panel loading-frame" aria-label="Loading knowledge graph" aria-busy="true">
      <div class="wb-skeleton loading-heading" />
      <div class="wb-skeleton loading-canvas" />
    </section>

    <section v-else-if="graphNodeCount === 0" class="wb-state graph-empty">
      <p>{{ $t('knowledge.empty') }}</p>
    </section>

    <section v-else class="wb-panel graph-frame" role="region" aria-label="Knowledge graph">
      <div class="wb-section-head">
        <h2>Skill relationships</h2>
        <span class="frame-note">Pan and zoom. Arrows show prerequisite links.</span>
      </div>

      <div class="graph-canvas">
        <ClientOnly>
          <KnowledgeGraph :graph-data="graphData" :workspace-id="workspaceId" />
          <template #fallback>
            <div class="graph-fallback" role="status" aria-live="polite">
              <p class="fallback-title">Loading knowledge graph…</p>
              <p class="fallback-meta">{{ graphNodeCount }} skills · {{ graphEdgeCount }} prerequisite links</p>
            </div>
          </template>
        </ClientOnly>
      </div>
    </section>
  </div>
</template>

<style scoped>
.graph-page {
  grid-template-rows: auto auto minmax(0, 1fr);
  height: calc(100vh - 8.5rem);
  min-height: 36rem;
}

.graph-facts {
  display: flex;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  flex: none;
}

.fact-cell {
  display: grid;
  gap: 0.15rem;
  padding: 0.45rem 0.75rem;
  border-right: 1px solid var(--border-hairline);
  min-width: 6.5rem;
}

.fact-cell:last-child { border-right: 0; }
.fact-cell span { color: var(--ink-muted); font: 600 0.6rem/1.2 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.fact-cell strong { color: var(--ink-primary); font: 650 1.15rem/1 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }

.graph-key {
  display: flex;
  align-items: center;
  gap: 1.1rem;
  flex-wrap: wrap;
  padding: 0.65rem 0.9rem;
}

.key-caption { color: var(--ink-muted); font: 600 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.key-item { display: inline-flex; align-items: center; gap: 0.4rem; color: var(--ink-secondary); font-size: 0.78rem; }
.key-mark { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--accent-teal); }
.key-item[data-state="in_progress"] .key-mark { background: var(--accent-amber); }
.key-item[data-state="gap"] .key-mark { background: var(--accent-coral); }
.key-note { margin-left: auto; color: var(--ink-muted); font: 500 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace; }

.graph-frame {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  min-height: 0;
  overflow: hidden;
}

.frame-note { color: var(--ink-muted); font: 500 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace; }

.graph-canvas {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 26rem;
  background: var(--bg-canvas);
  background-image: radial-gradient(var(--border-hairline) 1px, transparent 1px);
  background-size: 20px 20px;
}

.loading-frame { padding: 1rem; display: grid; gap: 0.75rem; }
.loading-heading { height: 0.9rem; width: 12rem; }
.loading-canvas { height: 22rem; }
.graph-empty { display: grid; place-items: center; min-height: 18rem; text-align: center; }
.graph-fallback { position: absolute; inset: 0; display: grid; place-content: center; justify-items: center; gap: 0.35rem; text-align: center; }
.fallback-title { margin: 0; font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); }
.fallback-meta { margin: 0; color: var(--ink-muted); font: 500 0.72rem/1.4 "JetBrains Mono", ui-monospace, monospace; }

@media (max-width: 760px) {
  .graph-page { height: auto; min-height: 0; grid-template-rows: auto auto auto; }
  .graph-canvas { height: 26rem; min-height: 26rem; }
  .key-note { margin-left: 0; flex-basis: 100%; }
}

@media (max-width: 560px) {
  .graph-facts { width: 100%; }
  .fact-cell { flex: 1; }
  .graph-canvas { height: 22rem; min-height: 22rem; }
}
</style>
