<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import {
  Clock,
  RotateCcw,
  Bot,
  CheckCircle2,
  AlertCircle,
  Loader2,
  CircleDot,
  Ban,
  PauseCircle,
  Sparkles,
} from 'lucide-vue-next'
import type { TaskStatus } from '~/models/generated/workflows.v1'

export interface TaskNodeData {
  id: string
  name: string
  task_type?: string
  assigned_agent?: string
  status: TaskStatus
  attempt?: number
  duration_ms?: number
  required?: boolean
  added_in_revision?: number
  error?: string | null
}

const props = defineProps<{
  id: string
  data: TaskNodeData
  selected?: boolean
}>()

/**
 * Badge/border/icon styling for the task status, covering completed, running,
 * failed, retrying, blocked, cancelled/skipped, and the queued/pending default.
 */
const statusConfig = computed(() => {
  const s = props.data.status
  switch (s) {
    case 'completed':
      return {
        badgeClass: 'np-badge np-badge-teal',
        borderClass: 'np-border-teal',
        icon: CheckCircle2,
        iconClass: 'np-icon-teal',
      }
    case 'running':
      return {
        badgeClass: 'np-badge np-badge-amber',
        borderClass: 'np-border-amber',
        icon: Loader2,
        iconClass: 'np-icon-amber np-spin',
      }
    case 'failed':
    case 'timeout':
      return {
        badgeClass: 'np-badge np-badge-rust',
        borderClass: 'np-border-rust',
        icon: AlertCircle,
        iconClass: 'np-icon-rust',
      }
    case 'retrying':
      return {
        badgeClass: 'np-badge np-badge-amber',
        borderClass: 'np-border-amber',
        icon: RotateCcw,
        iconClass: 'np-icon-amber np-spin',
      }
    case 'blocked':
      return {
        badgeClass: 'np-badge np-badge-amber',
        borderClass: 'np-border-amber',
        icon: PauseCircle,
        iconClass: 'np-icon-amber',
      }
    case 'cancelled':
    case 'skipped':
      return {
        badgeClass: 'np-badge',
        borderClass: 'np-border-muted',
        icon: Ban,
        iconClass: 'np-icon-muted',
      }
    case 'queued':
    case 'pending':
    default:
      return {
        badgeClass: 'np-badge',
        borderClass: 'np-border-rule',
        icon: CircleDot,
        iconClass: 'np-icon-muted',
      }
  }
})

/**
 * Whether the task was added after the first revision, used to show a "new"
 * marker.
 */
const isNewInRevision = computed(() => {
  return props.data.added_in_revision && props.data.added_in_revision > 1
})

/**
 * Whether the task is explicitly marked `required: false`, used to label it as
 * optional.
 */
const isOptional = computed(() => {
  return props.data.required === false
})

/**
 * Display duration for the task, or `null` when it has no recorded duration.
 *
 * @returns Whole milliseconds below one second, otherwise seconds with one
 *   decimal (e.g. `1.5s`).
 */
const formattedDuration = computed(() => {
  if (!props.data.duration_ms) return null
  const ms = props.data.duration_ms
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
})
</script>

<template>
  <div
    class="task-node"
    :class="[
      statusConfig.borderClass,
      isOptional ? 'is-optional' : '',
      selected ? 'is-selected' : '',
    ]"
    data-testid="task-node"
    :data-task-id="id"
    :data-status="data.status"
  >
    <Handle type="target" :position="Position.Top" class="np-handle" />

    <div class="task-body">
      <div class="task-top">
        <div class="task-meta">
          <span class="task-type">{{ data.task_type || 'task' }}</span>

          <span
            v-if="isNewInRevision"
            class="rev-badge"
            data-testid="rev-badge"
            :title="`Added dynamically in plan revision ${data.added_in_revision}`"
          >
            <Sparkles class="rev-icon" aria-hidden="true" />
            <span>rev {{ data.added_in_revision }}</span>
          </span>
          <span v-if="isOptional" class="opt-badge">opt</span>
        </div>

        <span
          class="np-badge"
          :class="statusConfig.badgeClass.replace('np-badge', '').trim()"
          data-testid="task-status-badge"
        >
          <component :is="statusConfig.icon" class="np-badge-icon" :class="statusConfig.iconClass" aria-hidden="true" />
          <span class="np-capitalize">{{ data.status }}</span>
        </span>
      </div>

      <div class="task-name">{{ data.name }}</div>

      <div class="task-foot">
        <div class="task-agent">
          <Bot class="agent-icon" aria-hidden="true" />
          <span class="agent-name">{{ data.assigned_agent || 'Unassigned' }}</span>
        </div>

        <div class="task-metrics">
          <span
            v-if="data.attempt && data.attempt > 1"
            class="attempt-badge"
            title="Attempt count"
          >
            <RotateCcw class="attempt-icon" aria-hidden="true" />
            <span>att {{ data.attempt }}</span>
          </span>

          <span v-if="formattedDuration" class="duration">
            <Clock class="duration-icon" aria-hidden="true" />
            <span>{{ formattedDuration }}</span>
          </span>
        </div>
      </div>
    </div>

    <Handle type="source" :position="Position.Bottom" class="np-handle" />
  </div>
</template>

<style scoped>
.task-node {
  width: 16rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  cursor: pointer;
  user-select: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.task-node:hover {
  border-color: var(--border-strong);
}
.task-node.is-optional {
  border-style: dashed;
}
.task-node.is-selected {
  box-shadow: 0 0 0 2px var(--accent-teal);
}
.np-border-teal { border-color: var(--accent-teal); }
.np-border-amber { border-color: var(--accent-amber); }
.np-border-rust { border-color: var(--accent-coral); }
.np-border-muted { border-color: var(--border-strong); }
.np-border-rule { border-color: var(--border-hairline); }
.task-body {
  padding: 0.7rem;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.task-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
}
.task-meta {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
}
.task-type {
  max-width: 6rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.rev-badge,
.opt-badge,
.attempt-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.15rem;
  padding: 0.05rem 0.3rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.625rem/1.4 var(--font-mono);
}
.rev-badge {
  border-color: var(--accent-amber-border);
  color: var(--accent-amber);
}
.rev-icon,
.attempt-icon {
  width: 0.6rem;
  height: 0.6rem;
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
.task-name {
  color: var(--ink-primary);
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.3;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.task-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
  padding-top: 0.45rem;
  border-top: 1px solid var(--border-hairline);
}
.task-agent {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
}
.agent-icon {
  width: 0.8rem;
  height: 0.8rem;
  flex: none;
  color: var(--accent-teal);
}
.agent-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-secondary);
  font: 500 0.6875rem/1.4 var(--font-mono);
}
.task-metrics {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex: none;
}
.attempt-badge {
  border-color: var(--accent-amber-border);
  color: var(--accent-amber);
}
.duration {
  display: flex;
  align-items: center;
  gap: 0.2rem;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.4 var(--font-mono);
}
.duration-icon {
  width: 0.68rem;
  height: 0.68rem;
  color: var(--ink-muted);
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
  .task-node { transition: none; }
}
</style>
