<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import { CheckCircle2, AlertCircle, Loader2, CircleDot, Bot } from 'lucide-vue-next'
import type { DelegationGraphNodeData } from '~/models/generated/workflows.v1'

const props = defineProps<{
  id: string
  label?: string
  data: DelegationGraphNodeData
  selected?: boolean
}>()

/**
 * Badge/border/icon styling for the delegation's status (`completed`,
 * `running`, `failed`, or a neutral default).
 */
const statusConfig = computed(() => {
  switch (props.data.status) {
    case 'completed':
      return { badgeClass: 'np-badge-teal', borderClass: 'np-border-teal', icon: CheckCircle2, iconClass: 'np-icon-teal' }
    case 'running':
      return { badgeClass: 'np-badge-amber', borderClass: 'np-border-amber', icon: Loader2, iconClass: 'np-icon-amber np-spin' }
    case 'failed':
      return { badgeClass: 'np-badge-rust', borderClass: 'np-border-rust', icon: AlertCircle, iconClass: 'np-icon-rust' }
    default:
      return { badgeClass: '', borderClass: 'np-border-rule', icon: CircleDot, iconClass: 'np-icon-muted' }
  }
})
</script>

<template>
  <div
    class="delegation-node"
    :class="[statusConfig.borderClass, selected ? 'is-selected' : '']"
    data-testid="delegation-node"
    :data-agent-id="data.agent_id"
  >
    <Handle type="target" :position="Position.Left" class="np-handle" />

    <div class="node-body">
      <div class="node-top">
        <span class="node-kind">
          <Bot class="kind-icon" aria-hidden="true" />
          <span>Agent Node</span>
        </span>
        <span class="np-badge" :class="statusConfig.badgeClass">
          <component :is="statusConfig.icon" class="np-badge-icon" :class="statusConfig.iconClass" aria-hidden="true" />
          <span class="np-capitalize">{{ data.status }}</span>
        </span>
      </div>

      <div class="node-name">{{ label || data.agent_id }}</div>

      <div class="node-foot">Task: {{ data.task_id }}</div>
    </div>

    <Handle type="source" :position="Position.Right" class="np-handle" />
  </div>
</template>

<style scoped>
.delegation-node {
  width: 16rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  cursor: pointer;
  user-select: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.delegation-node:hover {
  border-color: var(--border-strong);
}
.delegation-node.is-selected {
  box-shadow: 0 0 0 2px var(--accent-teal);
}
.np-border-teal { border-color: var(--accent-teal); }
.np-border-amber { border-color: var(--accent-amber); }
.np-border-rust { border-color: var(--accent-coral); }
.np-border-rule { border-color: var(--border-hairline); }
.node-body {
  padding: 0.7rem;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.node-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
}
.node-kind {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  color: var(--accent-teal);
  font: 600 0.6875rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.kind-icon {
  width: 0.75rem;
  height: 0.75rem;
}
.np-badge {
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
.np-badge-teal { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.np-badge-amber { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.np-badge-rust { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.np-badge-icon {
  width: 0.68rem;
  height: 0.68rem;
  flex: none;
}
.np-icon-teal { color: var(--accent-teal); }
.np-icon-amber { color: var(--accent-amber); }
.np-icon-rust { color: var(--accent-coral); }
.np-icon-muted { color: var(--ink-muted); }
.np-capitalize { text-transform: capitalize; }
.np-spin { animation: np-spin 1.2s linear infinite; }
.node-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-primary);
  font: 600 0.78rem/1.3 var(--font-mono);
}
.node-foot {
  padding-top: 0.45rem;
  border-top: 1px solid var(--border-hairline);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-secondary);
  font: 500 0.6875rem/1.4 var(--font-mono);
}
:deep(.np-handle) {
  width: 0.45rem;
  height: 0.45rem;
  background: var(--border-strong);
  border: 1px solid var(--bg-canvas);
}
@keyframes np-spin {
  to { transform: rotate(360deg); }
}
@media (prefers-reduced-motion: reduce) {
  .np-spin { animation: none; }
  .delegation-node { transition: none; }
}
</style>
