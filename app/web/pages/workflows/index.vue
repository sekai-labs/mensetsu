<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'
import AppButton from '~/components/ui/AppButton.vue'
import AppTable from '~/components/ui/AppTable.vue'
import {
  Workflow,
  Plus,
  Filter,
  ArrowRight,
  Sparkles,
  AlertCircle,
  CheckCircle2,
  Ban,
  CircleDot,
  Loader2,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  RotateCcw,
  Trash2,
} from 'lucide-vue-next'
import { useWorkflowService } from '~/services/workflow.service'
import type {
  WorkflowType,
  RunStatus,
} from '~/models/generated/workflows.v1'
import type { CreateWorkflowRunPayload } from '~/services/workflow.service'
import CreateWorkflowRunDialog from '~/components/workflow/CreateWorkflowRunDialog.vue'

definePageMeta({
  layout: 'default',
})

const router = useRouter()
const { listWorkflowRuns, createWorkflowRun, deleteWorkflowRun } = useWorkflowService()
const busyRunId = ref<string | null>(null)
const actionError = ref<string | null>(null)

const filterType = ref<WorkflowType | 'all'>('all')
const filterStatus = ref<RunStatus | 'all'>('all')
const searchQuery = ref('')
const currentCursor = ref<string | undefined>(undefined)
const cursorHistory = ref<string[]>([])

const {
  data: runsPage,
  pending,
  error,
  refresh,
} = await useAsyncData(
  'workflow-runs',
  () =>
    listWorkflowRuns({
      type: filterType.value === 'all' ? undefined : filterType.value,
      status: filterStatus.value === 'all' ? undefined : filterStatus.value,
      cursor: currentCursor.value,
      limit: 20,
    }),
  {
    watch: [filterType, filterStatus, currentCursor],
  }
)

const isCreateDialogOpen = ref(false)
const createRunError = ref<string | null>(null)
const isCreatingRun = ref(false)

/**
 * Current page of workflow runs, defaulting to an empty list.
 *
 * @returns The loaded run items.
 */
const runs = computed(() => runsPage.value?.items || [])
/**
 * Cursor for the following page, or `undefined` when on the last page.
 *
 * @returns Opaque pagination cursor.
 */
const nextCursor = computed(() => runsPage.value?.next_cursor)

/**
 * Client-side search filter over the loaded runs.
 *
 * Matches case-insensitive substrings in workflow name, run id, and current
 * phase; returns all runs when the query is blank.
 *
 * @returns Runs matching `searchQuery`.
 */
const filteredRuns = computed(() => {
  return runs.value.filter((run) => {
    if (searchQuery.value.trim()) {
      const q = searchQuery.value.toLowerCase()
      const matchName = run.workflow_name ? run.workflow_name.toLowerCase().includes(q) : false
      const matchId = run.id.toLowerCase() === q || run.id.toLowerCase().includes(q)
      const matchPhase = run.current_phase ? run.current_phase.toLowerCase().includes(q) : false
      if (!matchName && !matchId && !matchPhase) return false
    }
    return true
  })
})

/**
 * Creates a workflow run and navigates to its detail page.
 *
 * Closes the create dialog on success; failures are logged.
 *
 * @param payload Validated run creation payload from the dialog.
 * @returns Resolves after creation and navigation settle.
 */
const handleCreateRun = async (payload: CreateWorkflowRunPayload) => {
  createRunError.value = null
  isCreatingRun.value = true
  try {
    const newRun = await createWorkflowRun(payload)
    isCreateDialogOpen.value = false
    await router.push(`/workflows/runs/${encodeURIComponent(newRun.id)}`)
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    createRunError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not start workflow run.'
  } finally {
    isCreatingRun.value = false
  }
}

/**
 * Maps a run status to its icon component and CSS class.
 *
 * @param status Workflow run status.
 * @returns Icon and class used by the status badge; `pending` is the fallback.
 */
const getStatusConfig = (status: RunStatus) => {
  switch (status) {
    case 'completed':
      return { icon: CheckCircle2, iconClass: '' }
    case 'running':
      return { icon: Loader2, iconClass: 'is-spinning' }
    case 'failed':
      return { icon: AlertCircle, iconClass: '' }
    case 'cancelled':
      return { icon: Ban, iconClass: '' }
    case 'pending':
    default:
      return { icon: CircleDot, iconClass: '' }
  }
}

/**
 * Formats a millisecond duration compactly (`ms`, `s`, or `m s`).
 *
 * @param ms Elapsed milliseconds; missing/zero renders `-`.
 * @returns Display string.
 */
const formatDuration = (ms?: number | null) => {
  if (!ms) return '-'
  if (ms < 1000) return `${ms}ms`
  const sec = Math.floor(ms / 1000)
  if (sec < 60) return `${sec}s`
  const min = Math.floor(sec / 60)
  return `${min}m ${sec % 60}s`
}

/**
 * Advances to the next page, pushing the current cursor onto history.
 *
 * No-ops when there is no next cursor.
 */
const handleNextPage = () => {
  if (!nextCursor.value) return
  if (currentCursor.value) {
    cursorHistory.value.push(currentCursor.value)
  }
  currentCursor.value = nextCursor.value
}

/**
 * Returns to the previous page by popping cursor history.
 *
 * Sets the cursor to `undefined` when history is empty.
 */
const handlePrevPage = () => {
  const prev = cursorHistory.value.pop()
  currentCursor.value = prev
}

const handleRetryRun = async (run: { id: string; workflow_id: string; workspace_id: string }) => {
  actionError.value = null
  busyRunId.value = run.id
  try {
    const newRun = await createWorkflowRun({
      workflow_id: run.workflow_id,
      workspace_id: run.workspace_id,
    })
    await router.push(`/workflows/runs/${encodeURIComponent(newRun.id)}`)
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    actionError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not retry workflow run.'
  } finally {
    busyRunId.value = null
  }
}

const handleDeleteRun = async (run: { id: string; workflow_name?: string | null }) => {
  if (typeof window !== 'undefined') {
    const label = run.workflow_name || run.id
    if (!window.confirm(`Delete workflow run "${label}"? This cannot be undone.`)) {
      return
    }
  }
  actionError.value = null
  busyRunId.value = run.id
  try {
    await deleteWorkflowRun(run.id)
    await refresh()
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    actionError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not delete workflow run.'
  } finally {
    busyRunId.value = null
  }
}
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('workflows.title') }}</h1>
        <p class="page-lede">{{ $t('workflows.subtitle') }}</p>
      </div>

      <div class="heading-actions">
        <div class="heading-stamp">
          <span>{{ $t('navigation.workflowRuns') }}</span>
          <strong>{{ $t('workflows.showingRuns', { count: runs.length }) }}</strong>
        </div>
        <AppButton variant="primary" size="md" @click="createRunError = null; isCreateDialogOpen = true">
          <Plus class="action-icon" aria-hidden="true" />
          <span>{{ $t('workflows.newRun') }}</span>
        </AppButton>
      </div>
    </header>

    <section class="filter-register" aria-label="Workflow run filters">
      <div class="filter-controls">
        <div class="filter-field">
          <Filter class="filter-icon" aria-hidden="true" />
          <label class="filter-label" for="workflow-status-filter">{{ $t('workflows.table.status') }}</label>
          <select id="workflow-status-filter" v-model="filterStatus" class="register-select">
            <option value="all">{{ $t('workflows.allStatuses') }}</option>
            <option value="running">Running</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
            <option value="pending">Pending</option>
          </select>
        </div>

        <div class="filter-field">
          <label class="filter-label" for="workflow-type-filter">{{ $t('workflows.table.type') }}</label>
          <select id="workflow-type-filter" v-model="filterType" class="register-select">
            <option value="all">{{ $t('workflows.allTypes') }}</option>
            <option value="hybrid">Hybrid</option>
            <option value="static">{{ $t('workflows.staticPipelines') }}</option>
            <option value="dynamic">{{ $t('workflows.dynamicAutonomous') }}</option>
          </select>
        </div>
      </div>

      <div class="filter-search">
        <label class="sr-only" for="workflow-search">{{ $t('workflows.searchPlaceholder') }}</label>
        <AppSearchInput
          id="workflow-search"
          v-model="searchQuery"
          :placeholder="$t('workflows.searchPlaceholder')"
        />
      </div>
    </section>

    <section v-if="actionError" class="state-message state-error" role="alert">
      <div>
        <h2>Action failed</h2>
        <p class="state-detail">{{ actionError }}</p>
      </div>
      <button type="button" class="inline-action" @click="actionError = null">
        <span>Dismiss</span>
      </button>
    </section>

    <section v-if="pending" class="notebook-loading" role="status" aria-live="polite">
      <div class="loading-line w-1/4"></div>
      <div class="loading-register"></div>
      <p class="loading-caption">
        <Loader2 class="is-spinning" aria-hidden="true" />
        <span>{{ $t('workflows.loading') }}</span>
      </p>
    </section>

    <section v-else-if="error" class="state-message state-error" role="alert">
      <div>
        <h2>Could not load workflow runs</h2>
        <p class="state-detail">{{ error.message }}</p>
      </div>
      <button type="button" class="inline-action" @click="refresh()">
        <RefreshCw class="action-icon" aria-hidden="true" />
        <span>{{ $t('common.retry') }}</span>
      </button>
    </section>

    <section v-else-if="filteredRuns.length === 0" class="state-message">
      <Workflow class="state-icon" aria-hidden="true" />
      <h2>{{ $t('workflows.emptyTitle') }}</h2>
      <p>{{ $t('workflows.emptyDesc') }}</p>
    </section>

    <section v-else class="register-section">
      <div class="register-heading">
        <p class="margin-label">{{ $t('navigation.workflowRuns') }}</p>
        <span class="register-count">{{ $t('workflows.showingRuns', { count: filteredRuns.length }) }}</span>
      </div>

      <AppTable aria-label="Workflow runs">
        <table>
          <thead>
            <tr>
              <th scope="col" class="cell-index">#</th>
              <th scope="col">{{ $t('workflows.table.workflowId') }}</th>
              <th scope="col">{{ $t('workflows.table.type') }}</th>
              <th scope="col">{{ $t('workflows.table.status') }}</th>
              <th scope="col">{{ $t('workflows.table.progressPhase') }}</th>
              <th scope="col">{{ $t('workflows.table.tasks') }}</th>
              <th scope="col">{{ $t('workflows.table.started') }}</th>
              <th scope="col">{{ $t('workflows.table.duration') }}</th>
              <th scope="col" class="cell-action">{{ $t('workflows.table.action') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(run, index) in filteredRuns"
              :key="run.id"
              class="run-row"
              @click="router.push(`/workflows/runs/${encodeURIComponent(run.id)}`)"
            >
              <td class="cell-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</td>

              <td>
                <div class="run-name">{{ run.workflow_name }}</div>
                <div class="run-id">{{ run.id }}</div>
              </td>

              <td>
                <span class="type-stamp" :data-type="run.type">
                  <Sparkles v-if="run.type === 'dynamic' || run.type === 'hybrid'" class="type-icon" aria-hidden="true" />
                  <span>{{ run.type }}</span>
                </span>
              </td>

              <td>
                <span class="status-stamp" :data-status="run.status">
                  <component
                    :is="getStatusConfig(run.status).icon"
                    class="status-icon"
                    :class="getStatusConfig(run.status).iconClass"
                    aria-hidden="true"
                  />
                  <span>{{ run.status }}</span>
                </span>
              </td>

              <td>
                <div class="progress-cell">
                  <span
                    v-if="run.progress?.percentage !== null && run.progress?.percentage !== undefined"
                    class="progress-value"
                  >{{ run.progress.percentage }}%</span>
                  <span v-else class="estimate-stamp">{{ $t('workflows.detail.estimate') }}</span>
                  <span class="phase-note">({{ run.current_phase || 'init' }})</span>
                </div>
              </td>

              <td class="tasks-cell">
                <span>{{ run.progress?.completed || 0 }}</span>
                <span class="task-divider" aria-hidden="true">/</span>
                <span>{{ run.progress?.total_tasks || 0 }}</span>
                <span v-if="run.progress?.failed && run.progress.failed > 0" class="task-failed">
                  ({{ run.progress.failed }} failed)
                </span>
              </td>

              <td class="time-cell">
                {{ run.started_at ? run.started_at.slice(0, 19).replace('T', ' ') : '-' }}
              </td>

              <td class="time-cell">{{ formatDuration(run.duration_ms) }}</td>

              <td class="cell-action">
                <div class="inline-flex items-center gap-1">
                  <button
                    v-if="run.status === 'failed' || run.status === 'cancelled'"
                    type="button"
                    class="row-action"
                    :disabled="busyRunId === run.id"
                    title="Retry workflow run"
                    :aria-label="`Retry workflow run: ${run.workflow_name}`"
                    @click.stop="handleRetryRun(run)"
                  >
                    <RotateCcw class="action-icon" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    class="row-action"
                    :disabled="busyRunId === run.id"
                    title="Delete workflow run"
                    :aria-label="`Delete workflow run: ${run.workflow_name}`"
                    @click.stop="handleDeleteRun(run)"
                  >
                    <Trash2 class="action-icon" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    class="row-action"
                    :title="$t('workflows.table.action')"
                    :aria-label="`${$t('workflows.table.action')}: ${run.workflow_name}`"
                    @click.stop="router.push(`/workflows/runs/${encodeURIComponent(run.id)}`)"
                  >
                    <ArrowRight class="action-icon" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </AppTable>

      <div class="register-footer">
        <span>{{ $t('workflows.showingRuns', { count: filteredRuns.length }) }}</span>
        <div class="pager">
          <button
            type="button"
            class="pager-button"
            :disabled="cursorHistory.length === 0"
            @click="handlePrevPage"
          >
            <ChevronLeft class="action-icon" aria-hidden="true" />
            <span>{{ $t('common.previous') }}</span>
          </button>
          <button
            type="button"
            class="pager-button"
            :disabled="!nextCursor"
            @click="handleNextPage"
          >
            <span>{{ $t('common.next') }}</span>
            <ChevronRight class="action-icon" aria-hidden="true" />
          </button>
        </div>
      </div>
    </section>

    <CreateWorkflowRunDialog
      :is-open="isCreateDialogOpen"
      :error="createRunError"
      :submitting="isCreatingRun"
      @close="createRunError = null; isCreateDialogOpen = false"
      @create="handleCreateRun"
    />
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1.15rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.notebook-page > * { min-width: 0; }
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 {
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.page-lede {
  max-width: 68ch;
  margin-top: 0.35rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
  line-height: 1.5;
}
.heading-actions {
  display: flex;
  align-items: stretch;
  gap: 0.6rem;
  flex: none;
  flex-wrap: wrap;
}
.heading-stamp {
  display: grid;
  gap: 0.12rem;
  padding: 0.42rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  text-align: right;
}
.heading-stamp span {
  color: var(--ink-muted);
  font: 600 0.65rem/1.2 var(--font-mono);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.heading-stamp strong {
  color: var(--ink-primary);
  font: 650 0.8125rem/1.3 var(--font-mono);
  white-space: nowrap;
}
.primary-action {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2.35rem;
  padding: 0.4rem 0.85rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.78rem;
  font-weight: 650;
  cursor: pointer;
}
.primary-action:hover {
  filter: brightness(1.06);
}
.action-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}
.filter-register {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 0.8rem;
  flex-wrap: wrap;
  padding: 0.75rem 0.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.filter-controls {
  display: flex;
  align-items: flex-end;
  gap: 0.75rem;
  flex-wrap: wrap;
}
.filter-field {
  display: grid;
  gap: 0.25rem;
}
.filter-label {
  color: var(--ink-muted);
  font: 600 0.6875rem/1.2 var(--font-mono);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.register-select {
  min-height: 2.2rem;
  padding: 0.25rem 0.55rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font: 500 0.75rem/1.3 var(--font-mono);
}
.filter-search {
  position: relative;
  display: flex;
  align-items: center;
  width: min(19rem, 100%);
}
.filter-icon {
  width: 0.85rem;
  height: 0.85rem;
  color: var(--ink-muted);
  flex: none;
}
.filter-search .filter-icon {
  position: absolute;
  left: 0.55rem;
}
.filter-field > .filter-icon {
  margin-right: 0.1rem;
}
.search-input {
  width: 100%;
  min-height: 2.2rem;
  padding: 0.25rem 0.6rem 0.25rem 1.8rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.78rem;
}
.search-input::placeholder {
  color: var(--ink-muted);
}
.loading-caption {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  margin: 0.1rem 0 0;
  color: var(--ink-muted);
  font: 500 0.72rem/1.4 var(--font-mono);
}
.notebook-loading {
  display: grid;
  gap: 0.8rem;
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.loading-line,
.loading-register {
  background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%);
  background-size: 200% 100%;
  animation: loading-sweep 1.4s ease-in-out infinite;
  border-radius: var(--radius-sm);
}
.loading-line {
  height: 0.75rem;
}
.loading-register {
  height: 12rem;
}
.margin-label {
  margin: 0;
  color: var(--accent-teal);
  font: 600 0.6875rem/1.2 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.state-message {
  display: grid;
  justify-items: start;
  gap: 0.5rem;
  padding: 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.84rem;
  line-height: 1.5;
}
.state-message h2 {
  margin: 0;
  color: var(--ink-primary);
  font-size: 1rem;
  font-weight: 600;
}
.state-message p {
  margin: 0;
  max-width: 62ch;
}
.state-detail {
  font: 500 0.75rem/1.5 var(--font-mono);
  overflow-wrap: anywhere;
}
.state-error {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
.state-error h2 {
  color: var(--accent-coral);
}
.state-icon {
  width: 1.15rem;
  height: 1.15rem;
  color: var(--ink-muted);
}
.inline-action {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2.2rem;
  padding: 0.35rem 0.7rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--accent-coral);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.inline-action:hover {
  background: var(--bg-elevated);
}
.register-section {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 0.9rem 0.75rem;
}
.register-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
}
.register-count {
  color: var(--ink-muted);
  font: 500 0.72rem/1.4 var(--font-mono);
  white-space: nowrap;
}
.register-scroll {
  overflow: auto;
  overscroll-behavior: contain;
  max-height: min(34rem, calc(100vh - 21rem));
  outline-offset: 3px;
}
.run-register {
  width: 100%;
  min-width: 56rem;
  border-collapse: collapse;
  text-align: left;
}
.run-register thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  padding: 0.55rem 0.55rem;
  background: var(--bg-chrome);
  border-bottom: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font: 600 0.6875rem/1.3 var(--font-mono);
  letter-spacing: 0.04em;
  text-transform: uppercase;
  white-space: nowrap;
}
.run-register tbody td {
  padding: 0.68rem 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
  vertical-align: top;
  font-size: 0.8125rem;
  line-height: 1.45;
  color: var(--ink-secondary);
}
.run-register tbody tr:last-child td {
  border-bottom: 0;
}
.run-row {
  cursor: pointer;
  transition: background-color 0.12s ease;
}
.run-row:hover {
  background: var(--bg-elevated);
}
.cell-index {
  width: 2.4rem;
  color: var(--ink-muted);
  font: 600 0.72rem/1.5 var(--font-mono);
  text-align: left;
}
.cell-action {
  text-align: right;
  width: 3rem;
}
.run-name {
  font-weight: 600;
  font-size: 0.84rem;
  line-height: 1.3;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}
.run-id {
  max-width: 18rem;
  margin-top: 0.15rem;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.4 var(--font-mono);
  overflow-wrap: anywhere;
}
.type-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.12rem 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.6875rem/1.4 var(--font-mono);
  text-transform: uppercase;
  white-space: nowrap;
}
.type-stamp[data-type="dynamic"] {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}
.type-stamp[data-type="hybrid"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}
.type-stamp[data-type="static"] {
  border-color: var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
}
.type-icon {
  width: 0.7rem;
  height: 0.7rem;
  color: currentColor;
}
.status-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.14rem 0.45rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.6875rem/1.4 var(--font-mono);
  text-transform: capitalize;
  white-space: nowrap;
}
.status-icon {
  width: 0.75rem;
  height: 0.75rem;
  flex: none;
}
.status-stamp[data-status="completed"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}
.status-stamp[data-status="running"] {
  border-color: var(--accent-blue-border);
  background: var(--accent-blue-dim);
  color: var(--accent-blue);
}
.status-stamp[data-status="failed"] {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
.status-stamp[data-status="cancelled"] {
  border-color: var(--border-hairline);
  background: var(--bg-chrome);
  color: var(--ink-muted);
}
.status-stamp[data-status="pending"] {
  border-color: var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
}
.is-spinning {
  animation: spin 1s linear infinite;
}
.progress-cell {
  display: flex;
  align-items: baseline;
  gap: 0.35rem;
  flex-wrap: wrap;
}
.progress-value {
  font: 650 0.75rem/1.4 var(--font-mono);
  color: var(--ink-primary);
}
.estimate-stamp {
  padding: 0.05rem 0.3rem;
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.phase-note {
  max-width: 9rem;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.4 var(--font-mono);
  overflow-wrap: anywhere;
}
.tasks-cell {
  font: 500 0.75rem/1.5 var(--font-mono);
  color: var(--ink-primary);
  white-space: nowrap;
}
.task-divider {
  padding: 0 0.2rem;
  color: var(--ink-muted);
}
.task-failed {
  margin-left: 0.25rem;
  color: var(--accent-coral);
  font-size: 0.6875rem;
}
.time-cell {
  color: var(--ink-muted);
  font: 500 0.6875rem/1.5 var(--font-mono);
  white-space: nowrap;
}
.row-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 2rem;
  min-height: 2rem;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}
.row-action:hover {
  border-color: var(--accent-teal-border);
  color: var(--accent-teal);
  background: var(--accent-teal-dim);
}
.register-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  margin-top: 0.6rem;
  padding-top: 0.6rem;
  border-top: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font: 500 0.72rem/1.4 var(--font-mono);
}
.pager {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}
.pager-button {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  min-height: 2.2rem;
  padding: 0.25rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.pager-button:hover:not(:disabled) {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}
.pager-button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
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
.notebook-page :focus-visible {
  outline: 2px solid var(--accent-teal);
  outline-offset: 2px;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
@keyframes loading-sweep {
  0% { background-position: 100% 0; }
  100% { background-position: -100% 0; }
}
@media (max-width: 900px) {
  .register-scroll { max-height: none; }
}
@media (max-width: 760px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .heading-actions { width: 100%; justify-content: space-between; }
  .filter-register { align-items: stretch; flex-direction: column; }
  .filter-search { width: 100%; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .primary-action, .inline-action, .pager-button, .row-action { min-height: 44px; }
  .row-action { min-width: 44px; }
  .heading-stamp { flex: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .loading-line, .loading-register, .is-spinning { animation: none; }
}
</style>
