<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  Terminal,
  Search,
  Pause,
  Play,
  Copy,
  Check,
  ArrowDownToLine,
  Loader2,
} from 'lucide-vue-next'
import type { LogEntry, LogSeverity } from '~/models/generated/workflows.v1'
import { useVirtualList } from '@vueuse/core'

const props = defineProps<{
  logs: LogEntry[]
  isPaused: boolean
  hasMore?: boolean
  isLoadingMore?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:isPaused', val: boolean): void
  (e: 'load-more'): void
}>()

const searchQuery = ref('')
const severityFilter = ref<LogSeverity | 'all'>('all')
const agentFilter = ref<string>('all')
const autoScroll = ref(true)
const copied = ref(false)

/**
 * Sorted, unique execution IDs present in the logs, used to populate the agent
 * filter.
 */
const availableAgents = computed(() => {
  const set = new Set<string>()
  for (const l of props.logs) {
    if (l.execution_id) {
      set.add(l.execution_id)
    }
  }
  return Array.from(set).sort()
})

/**
 * Logs matching the severity and agent filters plus a case-insensitive search
 * over message, component, and execution ID. Preserves input order.
 */
const filteredLogs = computed(() => {
  return props.logs.filter((l) => {
    if (severityFilter.value !== 'all' && l.severity !== severityFilter.value) {
      return false
    }
    if (agentFilter.value !== 'all' && l.execution_id !== agentFilter.value) {
      return false
    }
    if (searchQuery.value.trim()) {
      const q = searchQuery.value.toLowerCase()
      const matchMsg = l.message ? l.message.toLowerCase().includes(q) : false
      const matchComp = l.component ? l.component.toLowerCase().includes(q) : false
      const matchExec = l.execution_id ? l.execution_id.toLowerCase().includes(q) : false
      if (!matchMsg && !matchComp && !matchExec) {
        return false
      }
    }
    return true
  })
})

const { list, containerProps, wrapperProps } = useVirtualList(filteredLogs, {
  itemHeight: 28,
})

/**
 * Copy the filtered logs to the clipboard as `[timestamp] [SEVERITY] [exec]
 * message` lines and briefly flag the copy as done.
 *
 * @returns Promise that resolves after the clipboard write attempt; failures
 *   are swallowed.
 */
const copySelectedLogs = async () => {
  const content = filteredLogs.value
    .map(
      (l) =>
        `[${l.ts || ''}] [${(l.severity || 'info').toUpperCase()}]${l.execution_id ? ` [${l.execution_id}]` : ''} ${l.message}`
    )
    .join('\n')
  try {
    await navigator.clipboard.writeText(content)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
  }
}

/**
 * Text/background classes for a log severity.
 *
 * @param sev Severity level; unknown levels use the debug/muted styling.
 * @returns The CSS utility class string.
 */
const getSeverityClass = (sev: LogSeverity) => {
  switch (sev) {
    case 'error':
      return 'text-[var(--accent-coral)] bg-[var(--accent-coral-dim)] font-semibold'
    case 'warn':
      return 'text-[var(--accent-amber)] bg-[var(--accent-amber-dim)]'
    case 'info':
      return 'text-[var(--accent-teal)]'
    case 'debug':
    default:
      return 'text-[var(--ink-muted)]'
  }
}
</script>

<template>
  <div class="h-full flex flex-col bg-[var(--bg-terminal)] text-[var(--ink-secondary)] font-mono text-xs rounded-[var(--radius-md)] border border-[var(--border-hairline)] overflow-hidden">

    <div class="p-2.5 bg-[var(--bg-chrome)] border-b border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-3 shrink-0">
      <div class="flex flex-wrap items-center gap-3">
        <div class="flex items-center gap-1.5 text-[var(--ink-muted)]">
          <Terminal class="w-4 h-4 text-[var(--accent-teal)]" />
          <span class="font-semibold text-[var(--ink-primary)]">Logs</span>
          <span class="text-[10px] text-[var(--ink-muted)]">({{ filteredLogs.length }})</span>
        </div>


        <select
          v-model="severityFilter"
          class="bg-[var(--bg-canvas)] border border-[var(--border-hairline)] text-[var(--ink-primary)] rounded-[var(--radius-xs)] px-2 py-0.5 text-[11px]"
        >
          <option value="all">All levels</option>
          <option value="debug">debug</option>
          <option value="info">info</option>
          <option value="warn">warn</option>
          <option value="error">error</option>
        </select>


        <select
          v-if="availableAgents.length > 0"
          v-model="agentFilter"
          class="bg-[var(--bg-canvas)] border border-[var(--border-hairline)] text-[var(--ink-primary)] rounded-[var(--radius-xs)] px-2 py-0.5 text-[11px]"
        >
          <option value="all">All agents</option>
          <option v-for="a in availableAgents" :key="a" :value="a">{{ a }}</option>
        </select>
      </div>

      <div class="flex items-center gap-2">

        <div class="relative w-44 sm:w-56">
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Search logs..."
            class="w-full bg-[var(--bg-canvas)] border border-[var(--border-hairline)] rounded-[var(--radius-xs)] pl-7 pr-2 py-0.5 text-[11px] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)]"
          />
          <Search class="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-2 top-1.5" />
        </div>


        <button
          type="button"
          class="p-1 rounded-[var(--radius-xs)] bg-[var(--bg-panel)] hover:bg-[var(--bg-elevated)] text-[var(--ink-secondary)] border border-[var(--border-hairline)] transition-colors"
          :title="isPaused ? 'Resume stream' : 'Pause stream'"
          @click="emit('update:isPaused', !isPaused)"
        >
          <Play v-if="isPaused" class="w-3.5 h-3.5 text-[var(--accent-teal)]" />
          <Pause v-else class="w-3.5 h-3.5 text-[var(--accent-amber)]" />
        </button>


        <button
          type="button"
          class="p-1 rounded-[var(--radius-xs)] border transition-colors"
          :class="autoScroll ? 'bg-[var(--accent-teal-dim)] text-[var(--accent-teal)] border-[var(--accent-teal-border)]' : 'bg-[var(--bg-panel)] text-[var(--ink-muted)] border-[var(--border-hairline)] hover:bg-[var(--bg-elevated)]'"
          title="Toggle auto-scroll"
          @click="autoScroll = !autoScroll"
        >
          <ArrowDownToLine class="w-3.5 h-3.5" />
        </button>


        <button
          type="button"
          class="p-1 rounded-[var(--radius-xs)] bg-[var(--bg-panel)] hover:bg-[var(--bg-elevated)] text-[var(--ink-secondary)] border border-[var(--border-hairline)] transition-colors"
          title="Copy logs"
          @click="copySelectedLogs"
        >
          <Check v-if="copied" class="w-3.5 h-3.5 text-[var(--accent-teal)]" />
          <Copy v-else class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>


    <div v-bind="containerProps" class="flex-1 overflow-y-auto p-2 min-h-[300px]">
      <div v-if="hasMore" class="p-2 text-center">
        <button
          type="button"
          class="px-3 py-1 bg-[var(--bg-panel)] hover:bg-[var(--bg-elevated)] text-[var(--ink-secondary)] rounded-[var(--radius-xs)] text-xs border border-[var(--border-hairline)] flex items-center gap-1.5 mx-auto"
          :disabled="isLoadingMore"
          @click="emit('load-more')"
        >
          <Loader2 v-if="isLoadingMore" class="w-3 h-3 animate-spin" />
          <span>Load earlier logs</span>
        </button>
      </div>

      <div v-if="filteredLogs.length === 0" class="p-8 text-center text-[var(--ink-muted)]">
        No log entries yet.
      </div>

      <div v-else v-bind="wrapperProps">
        <div
          v-for="{ data: log, index } in list"
          :key="log.id || index"
          class="flex items-start gap-2 py-0.5 px-1.5 hover:bg-[var(--bg-elevated)] rounded-[var(--radius-xs)] text-[11px] leading-relaxed select-text"
          :class="log.severity === 'error' ? 'bg-[var(--accent-coral-dim)] text-[var(--accent-coral)]' : ''"
        >

          <span class="text-[var(--ink-muted)] shrink-0 w-8 text-right">#{{ log.seq }}</span>
          <span class="text-[var(--ink-muted)] shrink-0">{{ log.ts ? log.ts.slice(11, 23) : '' }}</span>


          <span
            class="px-1 rounded uppercase text-[9px] font-bold shrink-0 tracking-wider"
            :class="getSeverityClass(log.severity || 'info')"
          >
            {{ log.severity }}
          </span>


          <span v-if="log.execution_id" class="text-[var(--accent-teal)] shrink-0">[{{ log.execution_id }}]</span>
          <span v-if="log.component" class="text-[var(--ink-muted)] shrink-0">({{ log.component }})</span>


          <span class="text-[var(--ink-primary)] break-all flex-1">{{ log.message }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
