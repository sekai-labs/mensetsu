<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import { getSkillNodeLabel, getSkillNodeStatusCategory } from '~/features/interviews/utils/interview.util'
import type { KnowledgeSkillNode } from '~/features/interviews/models/interview.model'

interface Props {
  id: string
  data: KnowledgeSkillNode
  selected?: boolean
}

const props = defineProps<Props>()

/**
 * Human-readable label for the node, derived from its skill data by the
 * interview utilities.
 */
const label = computed(() => getSkillNodeLabel(props.data))
/**
 * Status category (e.g. mastered / gap) used to style the node, derived from
 * the node's skill data.
 */
const statusCategory = computed(() => getSkillNodeStatusCategory(props.data))
</script>

<template>
  <div
    class="kg-node"
    :data-state="statusCategory"
    :class="{ 'is-selected': selected }"
  >
    <Handle type="target" :position="Position.Top" class="kg-handle" />

    <div class="kg-node-head">
      <span class="kg-node-label" :title="label">{{ label }}</span>
      <span class="kg-node-badge">
        {{ statusCategory === 'matched' ? 'MATCH' : (statusCategory === 'in_progress' ? 'PROGRESS' : 'GAP') }}
      </span>
    </div>

    <div class="kg-node-meta">
      <span class="kg-node-cat">{{ (props.data.category || 'general').replace(/_/g, ' ') }}</span>
      <span class="kg-node-imp">{{ props.data.importance || 'core' }}</span>
    </div>

    <Handle type="source" :position="Position.Bottom" class="kg-handle" />
  </div>
</template>

<style scoped>
.kg-node {
  min-width: 12.5rem;
  max-width: 16.5rem;
  padding: 0.65rem 0.8rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-panel, #14171c);
  color: var(--ink-primary, #e6edf3);
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.72rem;
  user-select: none;
  cursor: pointer;
  transition: border-color 140ms ease, background-color 140ms ease;
}

.kg-node[data-state="matched"] { border-color: var(--accent-teal-border, rgba(45, 212, 191, 0.38)); }
.kg-node[data-state="in_progress"] { border-color: var(--accent-amber-border, rgba(251, 191, 36, 0.4)); }
.kg-node[data-state="gap"] { border-color: var(--accent-coral-border, rgba(248, 113, 113, 0.42)); }

.kg-node:hover { background: var(--bg-elevated, #1b1f26); }
.kg-node.is-selected {
  outline: 2px solid var(--accent-teal, #2dd4bf);
  outline-offset: 2px;
}

.kg-node-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.4rem;
}

.kg-node-label {
  font-weight: 700;
  font-size: 0.74rem;
  line-height: 1.25;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-node-badge {
  flex: none;
  padding: 0.1rem 0.32rem;
  border-radius: 2px;
  font-size: 0.58rem;
  font-weight: 700;
  text-transform: uppercase;
}

.kg-node[data-state="matched"] .kg-node-badge {
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}
.kg-node[data-state="in_progress"] .kg-node-badge {
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}
.kg-node[data-state="gap"] .kg-node-badge {
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.kg-node-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-top: 0.35rem;
  border-top: 1px solid var(--border-hairline, #252a34);
  font-size: 0.62rem;
  color: var(--ink-muted, #8b949e);
  text-transform: capitalize;
}

.kg-node-cat { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kg-node-imp { flex: none; }

.kg-handle {
  width: 0.45rem !important;
  height: 0.45rem !important;
  background: var(--accent-teal, #2dd4bf) !important;
  border: 1px solid var(--bg-canvas, #111217) !important;
}
</style>
