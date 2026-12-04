<script setup lang="ts">
import type { AdminPipelineLogsResponse } from '~/features/admin/models/admin.model'
import { useRoute } from 'vue-router'
import { useAdminService } from '~/features/admin/services/admin.service'
import {
  DEFAULT_PIPELINE_STEPS,
  calculateStepState,
  getStepCardStyle,
  getLogLevelBadgeStyle,
  filterPipelineLogs,
  formatLogsForExport,
} from '~/features/admin/utils/admin.util'

definePageMeta({
  layout: 'default',
})

const route = useRoute()
/**
 * Reactive pipeline id from the `:id` route param, coerced to string.
 *
 * @returns The current pipeline identifier.
 */
const pipelineId = computed(() => String(route.params.id))
const { getPipelineDetail, getPipelineLogs } = useAdminService()

const { data: detail } = await useAsyncData(
  `admin-pipe-${pipelineId.value}`,
  () => getPipelineDetail(pipelineId.value)
)
const { data: logsData } = await useAsyncData<AdminPipelineLogsResponse>(
  `admin-pipe-logs-${pipelineId.value}`,
  () => getPipelineLogs(pipelineId.value)
)
const logFilterQuery = ref('')
const logLevel = ref('all')
const loadingOlderLogs = ref(false)
/**
 * Appends older pipeline logs using the current `next_cursor`.
 *
 * No-ops when there is no cursor or a load is in flight. Appends fetched
 * entries after the existing logs and toggles `loadingOlderLogs` while pending.
 *
 * @returns Resolves when the older page is fetched and merged.
 */
const loadOlderLogs = async () => {
  const cursor = logsData.value?.next_cursor
  if (!cursor || loadingOlderLogs.value) return

  loadingOlderLogs.value = true
  try {
    const nextPage = await getPipelineLogs(pipelineId.value, cursor)
    if (logsData.value) {
      logsData.value = {
        ...nextPage,
        logs: [...logsData.value.logs, ...nextPage.logs],
      }
    }
  } finally {
    loadingOlderLogs.value = false
  }
}

/**
 * Logs filtered by the free-text query and level selector.
 *
 * @returns Matching log entries, or an empty array before data loads.
 */
const filteredLogs = computed(() => {
  return filterPipelineLogs(logsData.value?.logs || [], logFilterQuery.value, logLevel.value)
})

/**
 * Copies all loaded logs to the clipboard in export format.
 *
 * Side effects: writes to the system clipboard and alerts on completion.
 * No-ops when no logs are loaded.
 *
 * @returns Resolves once the clipboard write finishes.
 */
const copyLogs = async () => {
  if (logsData.value?.logs) {
    const text = formatLogsForExport(logsData.value.logs, pipelineId.value)
    await navigator.clipboard.writeText(text)
    alert('Logs copied to clipboard.')
  }
}
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <NuxtLink to="/admin/pipelines" class="back-link">← Back to pipelines</NuxtLink>
        <h1>Execution status and steps</h1>
        <p class="page-lede workspace-id">Workspace ID: {{ pipelineId }}</p>
      </div>

      <div class="heading-actions">
        <div class="heading-stamp">
          <span>Current state</span>
          <strong>{{ detail?.workspace?.current_phase?.replace(/_/g, ' ') || 'Unknown phase' }}</strong>
          <small>{{ detail?.workspace?.status || 'unknown' }}</small>
        </div>
        <button type="button" class="export-button" @click="copyLogs">Export logs text</button>
      </div>
    </header>

    <section class="phase-section" aria-labelledby="phase-title">
      <div class="section-heading">
        <div>
          <h2 id="phase-title">Steps</h2>
        </div>
        <span class="register-count">12 steps</span>
      </div>

      <ol class="phase-grid">
        <li
          v-for="(step, index) in DEFAULT_PIPELINE_STEPS"
          :key="step.id"
          class="phase-card"
          :class="getStepCardStyle(calculateStepState(step.id, detail?.workspace?.current_phase || '', detail?.workspace?.status || ''))"
          :data-state="calculateStepState(step.id, detail?.workspace?.current_phase || '', detail?.workspace?.status || '')"
        >
          <span class="phase-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="phase-name">{{ step.name }}</span>
          <span class="phase-state">{{ calculateStepState(step.id, detail?.workspace?.current_phase || '', detail?.workspace?.status || '') }}</span>
        </li>
      </ol>
    </section>

    <section class="log-section" aria-labelledby="log-title">
      <div class="log-toolbar">
        <div>
          <h2 id="log-title">Activity log</h2>
        </div>

        <div class="log-controls">
          <label class="log-search">
            <span class="sr-only">Filter logs by message or step</span>
            <input
              v-model="logFilterQuery"
              type="search"
              placeholder="Filter message or step…"
              class="log-input"
              autocomplete="off"
            >
          </label>
          <div class="level-filter" role="group" aria-label="Filter logs by level">
            <button
              v-for="lvl in ['all', 'info', 'warn', 'error']"
              :key="lvl"
              type="button"
              class="level-tab"
              :class="{ 'is-active': logLevel === lvl }"
              :aria-pressed="logLevel === lvl"
              @click="logLevel = lvl"
            >
              {{ lvl }}
            </button>
          </div>
        </div>
      </div>

      <div class="log-console" role="log" aria-label="Pipeline activity">
        <div v-if="!filteredLogs.length" class="log-empty">
          No logs match this level.
        </div>
        <div v-for="(log, idx) in filteredLogs" :key="idx" class="log-row">
          <span class="log-time">{{ log.timestamp }}</span>
          <span class="log-level" :class="getLogLevelBadgeStyle(log.level)" :data-level="log.level.toLowerCase()">{{ log.level }}</span>
          <span class="log-step">[{{ log.step }}]</span>
          <span class="log-message">{{ log.message }}</span>
        </div>
      </div>

      <div class="log-footer">
        <span>{{ logsData?.logs.length || 0 }} of {{ logsData?.total_count || 0 }} log entries</span>
        <button
          v-if="logsData?.next_cursor"
          type="button"
          class="load-more"
          :disabled="loadingOlderLogs"
          @click="loadOlderLogs"
        >
          {{ loadingOlderLogs ? 'Loading…' : 'Load older logs' }}
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.15rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.back-link { display: inline-block; margin-bottom: 0.45rem; color: var(--accent-teal); font-size: 0.75rem; font-weight: 600; text-decoration: none; }
.back-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.page-heading h1 { font-size: 1.5rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.page-lede { margin-top: 0.35rem; color: var(--ink-muted); font-size: 0.875rem; line-height: 1.5; }
.workspace-id { font: 500 0.72rem/1.4 var(--font-mono); overflow-wrap: anywhere; }
.heading-actions { display: flex; align-items: stretch; gap: 0.6rem; flex: none; flex-wrap: wrap; }
.heading-stamp {
  display: grid;
  gap: 0.12rem;
  padding: 0.45rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  text-align: right;
}
.heading-stamp span,
.heading-stamp small { color: var(--ink-muted); font: 600 0.625rem/1.2 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.heading-stamp strong { font: 600 0.75rem/1.3 var(--font-mono); color: var(--ink-primary); }
.export-button {
  min-height: 2.4rem;
  padding: 0.35rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.export-button:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.phase-section {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.9rem 1rem;
}
.section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
}
.section-heading h2,
.log-toolbar h2 { font-size: 1rem; line-height: 1.25; font-weight: 600; color: var(--ink-primary); }
.register-count { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.phase-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(11.5rem, 1fr)); gap: 0.5rem; margin: 0.7rem 0 0; padding: 0; list-style: none; }
.phase-card {
  display: grid;
  grid-template-columns: 1.6rem minmax(0, 1fr);
  gap: 0.2rem 0.45rem;
  align-items: center;
  padding: 0.55rem 0.6rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}
.phase-card[data-state="completed"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); }
.phase-card[data-state="active"] { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); opacity: 1; }
.phase-card[data-state="failed"] { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); }
.phase-card[data-state="pending"] { opacity: 0.65; }
.phase-index { color: var(--ink-muted); font: 600 0.65rem/1.3 var(--font-mono); }
.phase-name { font-size: 0.78rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }
.phase-state { grid-column: 2; color: var(--ink-muted); font: 500 0.625rem/1.3 var(--font-mono); text-transform: uppercase; letter-spacing: 0.03em; }
.log-section {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.9rem 1rem;
}
.log-toolbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 0.8rem;
  flex-wrap: wrap;
  padding-bottom: 0.6rem;
  border-bottom: 1px solid var(--border-hairline);
}
.log-controls { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.log-search { display: block; width: min(18rem, 60vw); }
.log-input {
  width: 100%;
  min-height: 2.2rem;
  padding: 0.3rem 0.6rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.78rem;
}
.log-input::placeholder { color: var(--ink-muted); }
.level-filter {
  display: flex;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-canvas);
}
.level-tab {
  min-height: 2.2rem;
  padding: 0.25rem 0.55rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.2 var(--font-mono);
  text-transform: uppercase;
  cursor: pointer;
}
.level-tab:last-child { border-right: 0; }
.level-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.level-tab.is-active { background: var(--accent-teal-dim); color: var(--accent-teal); }
.log-console {
  max-height: 26rem;
  overflow: auto;
  margin-top: 0.65rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-terminal);
  color: var(--ink-secondary);
  font: 400 0.75rem/1.6 var(--font-mono);
}
.log-empty { padding: 1rem 0.2rem; color: var(--ink-muted); text-align: center; }
.log-row {
  display: grid;
  grid-template-columns: 9.5rem 4rem 11rem minmax(0, 1fr);
  gap: 0.55rem;
  align-items: start;
  padding: 0.22rem 0;
  border-bottom: 1px solid var(--border-hairline);
}
.log-row:last-child { border-bottom: 0; }
.log-time { color: var(--ink-muted); }
.log-level {
  justify-self: start;
  padding: 0.05rem 0.32rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.log-level[data-level="error"] { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.log-level[data-level="warn"] { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.log-level[data-level="info"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.log-level[data-level="debug"] { border-color: var(--border-hairline); background: var(--bg-chrome); color: var(--ink-muted); }
.log-step { color: var(--accent-teal); overflow-wrap: anywhere; }
.log-message { color: var(--ink-primary); overflow-wrap: anywhere; }
.log-footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-top: 0.6rem; color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.load-more {
  min-height: 2.2rem;
  padding: 0.3rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.load-more:disabled { opacity: 0.5; cursor: wait; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@media (max-width: 980px) {
  .log-row { grid-template-columns: 8.5rem 3.4rem minmax(0, 1fr); }
  .log-message { grid-column: 1 / -1; padding-left: 0.1rem; color: var(--ink-primary); }
}
@media (max-width: 760px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .log-search, .log-controls { width: 100%; }
  .log-row { grid-template-columns: 1fr; gap: 0.15rem; }
  .log-message { grid-column: auto; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .heading-actions { width: 100%; }
  .export-button, .level-tab, .load-more { min-height: 44px; }
  .log-search { width: 100%; }
}
</style>
