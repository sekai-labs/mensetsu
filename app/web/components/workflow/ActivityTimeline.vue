<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  Clock,
  Play,
  CheckCircle2,
  Bot,
  Wrench,
  GitFork,
  FileText,
  Filter,
} from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'
import type { WorkflowEvent } from '~/models/generated/workflows.v1'

const props = defineProps<{
  events: WorkflowEvent[]
}>()

const emit = defineEmits<{
  (e: 'select-task', taskId: string): void
  (e: 'select-execution', executionId: string): void
  (e: 'select-artifact', artifactId: string): void
}>()

const selectedTypeFilter = ref<string>('all')
const selectedAgentFilter = ref<string>('all')
const searchQuery = ref<string>('')

/**
 * Sorted, unique event types present in the timeline, used to populate the type
 * filter.
 */
const availableTypes = computed(() => {
  const set = new Set<string>()
  for (const ev of props.events) {
    if (ev.type) set.add(ev.type)
  }
  return Array.from(set).sort()
})

/**
 * Sorted, unique agent identifiers found in event payloads (`assigned_agent`,
 * falling back to `agent_id`), used to populate the agent filter.
 */
const availableAgents = computed(() => {
  const set = new Set<string>()
  for (const ev of props.events) {
    const payload = ev.payload as unknown as Record<string, unknown>
    if (typeof payload?.assigned_agent === 'string') {
      set.add(payload.assigned_agent)
    } else if (typeof payload?.agent_id === 'string') {
      set.add(payload.agent_id)
    }
  }
  return Array.from(set).sort()
})

/**
 * Events matching the selected type and agent filters and the free-text search
 * across type, task ID, execution ID, and serialized payload. Preserves input
 * order.
 */
const filteredEvents = computed(() => {
  return props.events.filter((ev) => {
    if (selectedTypeFilter.value !== 'all' && ev.type !== selectedTypeFilter.value) {
      return false
    }

    const payload = ev.payload as unknown as Record<string, unknown>
    const agent = (payload?.assigned_agent || payload?.agent_id) as string | undefined
    if (selectedAgentFilter.value !== 'all' && agent !== selectedAgentFilter.value) {
      return false
    }

    if (searchQuery.value.trim()) {
      const q = searchQuery.value.toLowerCase()
      const matchType = ev.type ? ev.type.toLowerCase().includes(q) : false
      const matchTaskId = ev.task_id?.toLowerCase().includes(q)
      const matchExecId = ev.execution_id?.toLowerCase().includes(q)
      const matchPayload = JSON.stringify(ev.payload).toLowerCase().includes(q)
      if (!matchType && !matchTaskId && !matchExecId && !matchPayload) {
        return false
      }
    }

    return true
  })
})

/**
 * Choose the icon component for an event based on its type prefix.
 *
 * @param type Event type such as `workflow.started` or `tool.completed`.
 * @returns The matching Lucide icon component, defaulting to a clock.
 */
const getEventIcon = (type: string) => {
  if (type.startsWith('workflow.')) return Play
  if (type.startsWith('task.')) return CheckCircle2
  if (type.startsWith('agent.')) return Bot
  if (type.startsWith('tool.')) return Wrench
  if (type.startsWith('delegation.')) return GitFork
  if (type.startsWith('artifact.')) return FileText
  return Clock
}

/**
 * Tone class reflecting the outcome encoded in an event type.
 *
 * @param type Event type string; `failed`, `completed`, and
 *   `retrying`/`blocked` substrings map to rust, teal, and amber tones.
 * @returns The CSS tone class, defaulting to ink.
 */
const getEventTone = (type: string) => {
  if (type.includes('failed')) return 'np-tone-rust'
  if (type.includes('completed')) return 'np-tone-teal'
  if (type.includes('retrying') || type.includes('blocked')) return 'np-tone-amber'
  return 'np-tone-ink'
}

/**
 * Whether an event can navigate to a task or execution detail.
 *
 * @param ev Event to inspect.
 * @returns `true` when the event carries a task or execution ID.
 */
const hasSelectableTarget = (ev: WorkflowEvent): boolean => Boolean(ev.task_id || ev.execution_id)

/**
 * Emit a task or execution selection for a clicked event, preferring the task
 * when both IDs are present.
 *
 * @param ev Clicked event.
 */
const handleEventClick = (ev: WorkflowEvent) => {
  if (ev.task_id) {
    emit('select-task', ev.task_id)
  } else if (ev.execution_id) {
    emit('select-execution', ev.execution_id)
  }
}
</script>

<template>
  <div class="timeline">
    <div class="timeline-toolbar">
      <div class="timeline-filters">
        <label class="filter-field">
          <Filter class="filter-icon" aria-hidden="true" />
          <span class="sr-only">Filter by event type</span>
          <select v-model="selectedTypeFilter" class="filter-control">
            <option value="all">All types ({{ events.length }})</option>
            <option v-for="t in availableTypes" :key="t" :value="t">{{ t }}</option>
          </select>
        </label>

        <label v-if="availableAgents.length > 0" class="filter-field">
          <Bot class="filter-icon" aria-hidden="true" />
          <span class="sr-only">Filter by agent</span>
          <select v-model="selectedAgentFilter" class="filter-control">
            <option value="all">All agents</option>
            <option v-for="a in availableAgents" :key="a" :value="a">{{ a }}</option>
          </select>
        </label>
      </div>

      <div class="timeline-search">
        <AppSearchInput
          v-model="searchQuery"
          size="sm"
          placeholder="Filter activity..."
          aria-label="Filter activity"
        />
      </div>
    </div>

    <div class="timeline-layout">
      <div class="timeline-register">
        <div v-if="filteredEvents.length === 0" class="timeline-empty">
          No activity matches your filters.
        </div>

        <div
          v-for="ev in filteredEvents"
          :key="ev.event_id || ev.seq"
          class="timeline-row"
          :class="hasSelectableTarget(ev) ? 'is-selectable' : ''"
          :data-seq="ev.seq"
          data-testid="timeline-event"
          :role="hasSelectableTarget(ev) ? 'button' : undefined"
          :tabindex="hasSelectableTarget(ev) ? 0 : undefined"
          :aria-label="hasSelectableTarget(ev) ? `View event ${ev.seq}: ${ev.type}` : undefined"
          @click="handleEventClick(ev)"
          @keydown.enter.prevent="handleEventClick(ev)"
          @keydown.space.prevent="handleEventClick(ev)"
        >
          <div class="timeline-seq">
            <span>#{{ ev.seq }}</span>
            <span class="timeline-time">{{ ev.ts ? ev.ts.slice(11, 19) : '' }}</span>
          </div>

          <div class="timeline-mark" :class="getEventTone(ev.type || '')">
            <component :is="getEventIcon(ev.type || '')" class="timeline-mark-icon" aria-hidden="true" />
          </div>

          <div class="timeline-main">
            <div class="timeline-head">
              <span class="timeline-type">{{ ev.type }}</span>
              <span v-if="ev.task_id" class="timeline-ref">task: {{ ev.task_id }}</span>
              <span v-if="ev.execution_id" class="timeline-ref">exec: {{ ev.execution_id }}</span>
            </div>
            <div class="timeline-payload">{{ JSON.stringify(ev.payload) }}</div>
          </div>
        </div>
      </div>

      <aside class="timeline-legend" aria-label="Timeline definitions">
        <div class="legend-heading">Timeline definitions</div>
        <div class="legend-items">
          <div class="legend-entry">
            <span class="legend-line is-teal" aria-hidden="true" />
            <div>
              <strong>Completed</strong>
              <p>Task, tool, or workflow step finished successfully.</p>
            </div>
          </div>
          <div class="legend-entry">
            <span class="legend-line is-ink" aria-hidden="true" />
            <div>
              <strong>Lifecycle / Active</strong>
              <p>Workflow started, agent assigned, or artifact emitted.</p>
            </div>
          </div>
          <div class="legend-entry">
            <span class="legend-line is-amber" aria-hidden="true" />
            <div>
              <strong>Retrying / Blocked</strong>
              <p>Transient retry or dependency wait in progress.</p>
            </div>
          </div>
          <div class="legend-entry">
            <span class="legend-line is-rust" aria-hidden="true" />
            <div>
              <strong>Failed</strong>
              <p>Step or tool execution terminated with an error.</p>
            </div>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.timeline {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.timeline-layout {
  display: grid;
  gap: 0.85rem;
  align-items: start;
}
@media (min-width: 56rem) {
  .timeline-layout {
    grid-template-columns: minmax(0, 1fr) 15rem;
  }
}
.timeline-legend {
  position: sticky;
  top: 1rem;
  padding: 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  display: grid;
  gap: 0.65rem;
}
.legend-heading {
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink-muted);
}
.legend-items {
  display: grid;
  gap: 0.55rem;
}
.legend-entry {
  display: grid;
  grid-template-columns: 0.9rem minmax(0, 1fr);
  gap: 0.5rem;
  align-items: start;
}
.legend-entry strong {
  display: block;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink-primary);
}
.legend-entry p {
  margin: 0.1rem 0 0;
  font-size: 0.72rem;
  line-height: 1.4;
  color: var(--ink-muted);
}
.legend-line {
  width: 0.9rem;
  height: 0.22rem;
  border-radius: 9999px;
  margin-top: 0.42rem;
}
.legend-line.is-teal { background: var(--accent-teal); }
.legend-line.is-ink { background: var(--ink-muted); }
.legend-line.is-amber { background: var(--accent-amber); }
.legend-line.is-rust { background: var(--accent-coral); }
.timeline-toolbar {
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
.timeline-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}
.filter-field {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--ink-muted);
}
.filter-icon {
  width: 0.8rem;
  height: 0.8rem;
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
.search-input::placeholder {
  color: var(--ink-muted);
}
.timeline-search {
  position: relative;
  width: 100%;
  max-width: 16rem;
}
.search-input {
  width: 100%;
  padding-left: 1.9rem;
}
.search-icon {
  position: absolute;
  left: 0.55rem;
  top: 50%;
  width: 0.75rem;
  height: 0.75rem;
  transform: translateY(-50%);
  color: var(--ink-muted);
  pointer-events: none;
}
.timeline-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  overflow: hidden;
}
.timeline-empty {
  padding: 2rem 1rem;
  text-align: center;
  color: var(--ink-muted);
  font: 500 0.75rem/1.5 var(--font-mono);
}
.timeline-row {
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  padding: 0.65rem 0.75rem;
  border-top: 1px solid var(--border-hairline);
}
.timeline-row:first-child {
  border-top: 0;
}
.timeline-row.is-selectable {
  cursor: pointer;
}
.timeline-row.is-selectable:hover {
  background: var(--bg-elevated);
}
.timeline-row:focus-visible {
  outline: 2px solid var(--accent-teal);
  outline-offset: -2px;
}
.timeline-seq {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  flex: none;
  width: 3.5rem;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.4 var(--font-mono);
}
.timeline-time {
  font-size: 0.65rem;
}
.timeline-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.55rem;
  height: 1.55rem;
  flex: none;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
}
.np-tone-rust { border-color: var(--accent-coral-border); color: var(--accent-coral); }
.np-tone-teal { border-color: var(--accent-teal-border); color: var(--accent-teal); }
.np-tone-amber { border-color: var(--accent-amber-border); color: var(--accent-amber); }
.np-tone-ink { border-color: var(--border-strong); color: var(--ink-primary); }
.timeline-mark-icon {
  width: 0.8rem;
  height: 0.8rem;
}
.timeline-main {
  flex: 1;
  min-width: 0;
}
.timeline-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.timeline-type {
  color: var(--ink-primary);
  font: 600 0.75rem/1.4 var(--font-mono);
}
.timeline-ref {
  color: var(--ink-secondary);
  font: 500 0.6875rem/1.4 var(--font-mono);
}
.timeline-payload {
  margin-top: 0.2rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.5 var(--font-mono);
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
@media (min-width: 640px) {
  .timeline-search {
    width: 16rem;
  }
}
</style>
