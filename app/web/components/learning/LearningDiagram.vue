<script setup lang="ts">
import { computed } from 'vue'
import type { VisualDiagram } from '~/features/interviews/models/interview.model'

const props = defineProps<{
  diagram: VisualDiagram
}>()

const nodes = computed<Array<Record<string, unknown>>>(() => {
  const raw = props.diagram.data?.nodes
  return Array.isArray(raw) ? (raw as Array<Record<string, unknown>>) : []
})

const edges = computed<Array<Record<string, unknown>>>(() => {
  const raw = props.diagram.data?.edges
  return Array.isArray(raw) ? (raw as Array<Record<string, unknown>>) : []
})

const rows = computed<Array<Record<string, unknown>>>(() => {
  const raw = props.diagram.data?.rows
  return Array.isArray(raw) ? (raw as Array<Record<string, unknown>>) : []
})

const columns = computed<string[]>(() => {
  const raw = props.diagram.data?.columns
  if (Array.isArray(raw)) return raw.map(String)
  if (rows.value.length) return Object.keys(rows.value[0])
  return []
})
</script>

<template>
  <figure class="diagram-box">
    <div v-if="diagram.diagram_type === 'comparison_matrix' && rows.length" class="matrix-wrap">
      <table class="matrix-table">
        <thead>
          <tr>
            <th v-for="col in columns" :key="col" scope="col">{{ col }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, rIdx) in rows" :key="rIdx">
            <td v-for="col in columns" :key="col">{{ row[col] ?? '-' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else-if="nodes.length" class="flow-grid">
      <div v-for="(node, nIdx) in nodes" :key="String(node.id || nIdx)" class="flow-node">
        <span class="flow-idx">{{ String(nIdx + 1).padStart(2, '0') }}</span>
        <div class="flow-body">
          <strong>{{ node.label || node.name || node.id }}</strong>
          <span v-if="node.description || node.role">{{ node.description || node.role }}</span>
        </div>
      </div>

      <ul v-if="edges.length" class="flow-edges">
        <li v-for="(edge, eIdx) in edges" :key="eIdx">
          <span>{{ edge.source || edge.from }}</span>
          <span aria-hidden="true">→</span>
          <span>{{ edge.target || edge.to }}</span>
          <em v-if="edge.label">({{ edge.label }})</em>
        </li>
      </ul>
    </div>

    <pre v-else class="raw-diagram">{{ JSON.stringify(diagram.data, null, 2) }}</pre>

    <figcaption v-if="diagram.caption" class="diagram-caption">
      {{ diagram.caption }}
    </figcaption>
  </figure>
</template>

<style scoped>
.diagram-box {
  margin: 0;
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.75rem;
}
.matrix-wrap { overflow-x: auto; }
.matrix-table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
.matrix-table th, .matrix-table td {
  padding: 0.5rem 0.65rem;
  border: 1px solid var(--border-hairline);
  text-align: left;
}
.matrix-table th { background: var(--bg-panel); font-weight: 700; color: var(--ink-primary); }
.flow-grid { display: grid; gap: 0.55rem; }
.flow-node {
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
}
.flow-idx { font-family: var(--font-mono); font-size: 0.72rem; font-weight: 700; color: var(--brand-blue); }
.flow-body { display: grid; gap: 0.15rem; font-size: 0.84rem; }
.flow-body span { color: var(--ink-secondary); font-size: 0.8rem; }
.flow-edges { list-style: none; margin: 0.25rem 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.45rem; font-size: 0.76rem; color: var(--ink-muted); }
.flow-edges li { display: inline-flex; gap: 0.3rem; padding: 0.2rem 0.5rem; border-radius: var(--radius-pill); background: var(--bg-panel); border: 1px solid var(--border-hairline); }
.raw-diagram { margin: 0; font-size: 0.76rem; overflow-x: auto; color: var(--ink-secondary); }
.diagram-caption { font-size: 0.78rem; color: var(--ink-muted); font-style: italic; }
</style>
