<script setup lang="ts">
import { computed, markRaw, ref } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import type { NodeTypesObject } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import dagre from '@dagrejs/dagre'
import { ZoomIn, ZoomOut, Maximize2 } from 'lucide-vue-next'
import {
  getSkillNodeLabel,
  getSkillNodeStatusCategory,
} from '~/features/interviews/utils/interview.util'
import KnowledgeNode from '~/components/knowledge/KnowledgeNode.vue'
import type {
  KnowledgeGraphResponse,
  KnowledgeSkillNode,
} from '~/features/interviews/models/interview.model'

const props = defineProps<{
  graphData: KnowledgeGraphResponse | null
  workspaceId: string
}>()

const selectedNode = ref<KnowledgeSkillNode | null>(null)
const nodeTypes = {
  knowledge: markRaw(KnowledgeNode),
} as unknown as NodeTypesObject

const { fitView, zoomIn, zoomOut } = useVueFlow()

/**
 * Lay out knowledge-graph nodes with Dagre and convert its center-based
 * positions to top-left coordinates expected by Vue Flow.
 *
 * @param nodes Nodes to place; each needs a unique `id`.
 * @param edges Directed edges used for ranking.
 * @param direction Dagre rank direction (`'TB'`, `'LR'`, etc.).
 * @param nodeWidth Node width in pixels, used to offset x.
 * @param nodeHeight Node height in pixels, used to offset y.
 * @param nodesep Horizontal separation between nodes at the same rank, in pixels.
 * @param ranksep Separation between ranks, in pixels.
 * @returns A new array of nodes with `position` set; nodes with no computed
 *   Dagre position are placed at the origin.
 */
const layoutDagre = (
  nodes: Array<{ id: string; type: string; data: KnowledgeSkillNode; position: { x: number; y: number } }>,
  edges: Array<{ id: string; source: string; target: string; label?: string }>,
  direction = 'LR',
  nodeWidth = 240,
  nodeHeight = 90,
  nodesep = 90,
  ranksep = 120
) => {
  const dagreGraph = new dagre.graphlib.Graph()
  dagreGraph.setDefaultEdgeLabel(() => ({}))
  dagreGraph.setGraph({ rankdir: direction, nodesep, ranksep })

  for (const node of nodes) {
    dagreGraph.setNode(node.id, { width: nodeWidth, height: nodeHeight })
  }
  for (const edge of edges) {
    dagreGraph.setEdge(edge.source, edge.target)
  }

  dagre.layout(dagreGraph)

  const halfW = nodeWidth / 2
  const halfH = nodeHeight / 2

  return nodes.map((node) => {
    const pos = dagreGraph.node(node.id)
    return {
      ...node,
      position: {
        x: pos ? pos.x - halfW : 0,
        y: pos ? pos.y - halfH : 0,
      },
    }
  })
}

/**
 * Normalize the raw graph payload into Vue Flow elements: canonical node IDs
 * (falling back from `id` to `slug` to `name`), de-duplicated self-loop-free
 * edges resolved through the ID alias map, and Dagre-computed positions.
 * Empty/invalid graph data yields empty `nodes` and `edges` arrays.
 */
const flowElements = computed(() => {
  if (!props.graphData || !props.graphData.nodes?.length) {
    return { nodes: [], edges: [] }
  }

  const rawNodes = props.graphData.nodes
  const nodeKeyMap = new Map<string, string>()
  for (const n of rawNodes) {
    const canonicalId = n.id || n.slug || n.name || ''
    if (n.id) nodeKeyMap.set(n.id.toLowerCase(), canonicalId)
    if (n.slug) nodeKeyMap.set(n.slug.toLowerCase(), canonicalId)
    if (n.name) nodeKeyMap.set(n.name.toLowerCase(), canonicalId)
  }

  const nodes = rawNodes.map((n) => {
    const canonicalId = n.id || n.slug || n.name || ''
    return {
      id: canonicalId,
      type: 'knowledge',
      data: n,
      position: { x: 0, y: 0 },
    }
  })

  const rawEdges = props.graphData.edges || []
  const validEdges: Array<{
    id: string
    source: string
    target: string
    label?: string
    animated: boolean
    style: { stroke: string; strokeWidth: number }
    labelStyle: Record<string, string | number>
    labelBgStyle: Record<string, string | number>
  }> = []

  rawEdges.forEach((e, idx) => {
    const srcKey = (e.source || '').toLowerCase()
    const tgtKey = (e.target || '').toLowerCase()
    const resolvedSrc = nodeKeyMap.get(srcKey) || e.source
    const resolvedTgt = nodeKeyMap.get(tgtKey) || e.target

    if (resolvedSrc && resolvedTgt && resolvedSrc !== resolvedTgt) {
      validEdges.push({
        id: `edge-${idx}-${resolvedSrc}-${resolvedTgt}`,
        source: resolvedSrc,
        target: resolvedTgt,
        label: e.relation,
        animated: false,
        style: { stroke: 'var(--ink-muted)', strokeWidth: 1.5 },
        labelStyle: { fill: 'var(--ink-muted)', fontFamily: 'JetBrains Mono, monospace', fontSize: 10 },
        labelBgStyle: { fill: 'var(--bg-panel)', fillOpacity: 0.92 },
      })
    }
  })

  const layoutedNodes = layoutDagre(nodes, validEdges)
  return { nodes: layoutedNodes, edges: validEdges }
})

/**
 * Select the clicked knowledge node for the detail panel.
 *
 * @param event Vue Flow node-click payload carrying the node's `data`.
 */
const onNodeClick = (event: { node: { data: KnowledgeSkillNode } }) => {
  selectedNode.value = event.node.data
}
</script>

<template>
  <div class="kg-wrap">
    <VueFlow
      :nodes="flowElements.nodes"
      :edges="flowElements.edges"
      :node-types="nodeTypes"
      :default-viewport="{ zoom: 0.9, x: 50, y: 50 }"
      :min-zoom="0.2"
      :max-zoom="2"
      fit-view-on-init
      class="kg-flow"
      @node-click="onNodeClick"
    />

    <div class="kg-controls">
      <button type="button" class="kg-ctrl-btn" :title="$t('knowledge.zoomIn')" :aria-label="$t('knowledge.zoomIn')" @click="zoomIn()">
        <ZoomIn class="kg-ctrl-icon" aria-hidden="true" />
      </button>
      <button type="button" class="kg-ctrl-btn" :title="$t('knowledge.zoomOut')" :aria-label="$t('knowledge.zoomOut')" @click="zoomOut()">
        <ZoomOut class="kg-ctrl-icon" aria-hidden="true" />
      </button>
      <button type="button" class="kg-ctrl-btn" :title="$t('knowledge.fitView')" :aria-label="$t('knowledge.fitView')" @click="fitView()">
        <Maximize2 class="kg-ctrl-icon" aria-hidden="true" />
      </button>
    </div>

    <div v-if="selectedNode" class="kg-inspector">
      <div class="kg-insp-head">
        <span class="kg-insp-title">{{ getSkillNodeLabel(selectedNode) }}</span>
        <button type="button" class="kg-insp-close" aria-label="Close skill details" @click="selectedNode = null">
          ✕
        </button>
      </div>

      <dl class="kg-insp-meta">
        <div>
          <dt>Category</dt>
          <dd>{{ (selectedNode.category || 'general').replace(/_/g, ' ') }}</dd>
        </div>
        <div>
          <dt>Importance</dt>
          <dd>{{ selectedNode.importance || 'core' }}</dd>
        </div>
        <div>
          <dt>Readiness</dt>
          <dd>
            <span class="kg-insp-badge" :data-state="getSkillNodeStatusCategory(selectedNode)">
              {{ getSkillNodeStatusCategory(selectedNode) === 'matched' ? 'Verified Strength' : (getSkillNodeStatusCategory(selectedNode) === 'in_progress' ? 'In Progress' : 'Target Skill Gap') }}
            </span>
          </dd>
        </div>
      </dl>

      <div class="kg-insp-foot">
        <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="kg-insp-link">
          View Learning Units for this Skill →
        </NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.kg-wrap { position: relative; width: 100%; height: 100%; min-height: 22rem; }
.kg-flow { width: 100%; height: 100%; }

.kg-controls {
  position: absolute;
  top: 0.75rem;
  right: 0.75rem;
  z-index: 10;
  display: flex;
  align-items: center;
  border: 1px solid var(--border-strong, #363e4d);
  border-radius: 3px;
  background: var(--bg-panel, #14171c);
  overflow: hidden;
}

.kg-ctrl-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.15rem;
  height: 2.15rem;
  border: 0;
  border-right: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-muted, #8b949e);
  cursor: pointer;
}
.kg-ctrl-btn:last-child { border-right: 0; }
.kg-ctrl-btn:hover { background: var(--bg-elevated, #1b1f26); color: var(--ink-primary, #e6edf3); }
.kg-ctrl-icon { width: 0.95rem; height: 0.95rem; }

.kg-inspector {
  position: absolute;
  bottom: 0.85rem;
  right: 0.85rem;
  z-index: 10;
  width: min(20rem, calc(100% - 1.7rem));
  border-radius: 3px;
  background: var(--bg-panel, #14171c);
  border: 1px solid var(--border-strong, #363e4d);
  box-shadow: 0 12px 32px rgb(15 23 42 / 0.14);
  padding: 0.85rem 0.95rem;
  display: grid;
  gap: 0.7rem;
}

.kg-insp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.kg-insp-title {
  font: 650 0.82rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  color: var(--ink-primary, #e6edf3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-insp-close {
  border: 0;
  background: transparent;
  color: var(--ink-muted, #8b949e);
  cursor: pointer;
  padding: 0.2rem 0.35rem;
}
.kg-insp-close:hover { color: var(--ink-primary, #e6edf3); }

.kg-insp-meta { display: grid; gap: 0.35rem; margin: 0; font: 500 0.72rem/1.4 "JetBrains Mono", ui-monospace, monospace; }
.kg-insp-meta div { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }
.kg-insp-meta dt { color: var(--ink-muted, #8b949e); }
.kg-insp-meta dd { margin: 0; color: var(--ink-primary, #e6edf3); text-transform: capitalize; }

.kg-insp-badge {
  padding: 0.12rem 0.38rem;
  border-radius: 2px;
  font-size: 0.62rem;
  font-weight: 700;
  text-transform: uppercase;
  border: 1px solid var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
.kg-insp-badge[data-state="matched"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}
.kg-insp-badge[data-state="in_progress"] {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}

.kg-insp-foot { padding-top: 0.5rem; border-top: 1px solid var(--border-hairline, #252a34); }
.kg-insp-link { color: var(--accent-teal, #2dd4bf); font-size: 0.76rem; font-weight: 600; text-decoration: none; }
.kg-insp-link:hover { text-decoration: underline; }
</style>
