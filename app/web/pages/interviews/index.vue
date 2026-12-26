<script setup lang="ts">
import { watchDebounced } from '@vueuse/core'
import { ArrowRight, Plus } from 'lucide-vue-next'
import AppButton from '~/components/ui/AppButton.vue'
import AppDataTable, { type DataTableColumn } from '~/components/ui/AppDataTable.vue'
import AppFilterBar, { type FilterFieldConfig } from '~/components/ui/AppFilterBar.vue'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { WorkspaceStatus } from '~/features/interviews/models/interview.model'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import { formatDisplayDate } from '~/utils/date'

definePageMeta({
  layout: 'default',
})

const { listWorkspacesPage } = useInterviewService()
const searchQuery = ref('')
const searchFilter = ref('')
const statusFilter = ref<WorkspaceStatus | 'all'>('all')
const statusOptions: Array<WorkspaceStatus | 'all'> = ['all', 'pending', 'ready', 'processing', 'failed']
const currentCursor = ref<string | undefined>()
const cursorHistory = ref<Array<string | undefined>>([])

const { data: workspacePage, pending, error, refresh } = await useAsyncData(
  'workspace-page',
  () => listWorkspacesPage({
    limit: 20,
    ...(searchFilter.value ? { q: searchFilter.value } : {}),
    ...(statusFilter.value === 'all' ? {} : { status: statusFilter.value }),
    ...(currentCursor.value ? { cursor: currentCursor.value } : {}),
  }),
  { watch: [searchFilter, statusFilter, currentCursor] }
)

/** Current page of workspaces from the async data loader; empty array while loading or on error. */
const filteredWorkspaces = computed(() => workspacePage.value?.items ?? [])

/** True when the user narrowed the list via search text or a non-`all` status filter. */
const isFiltered = computed(() => Boolean(searchFilter.value) || statusFilter.value !== 'all')
/** 1-based page number derived from how many cursors have been traversed. */
const pageNumber = computed(() => cursorHistory.value.length + 1)
/** Zero-based row offset of the current page, assuming a fixed page size of 20. */
const rowOffset = computed(() => cursorHistory.value.length * 20)

/**
 * Resets cursor-based pagination back to the first page.
 * Clears both the active cursor and the history of previous cursors.
 */
const resetPagination = () => {
  currentCursor.value = undefined
  cursorHistory.value = []
}

/**
 * Clears the raw search input, the debounced search filter and the status filter,
 * then rebuilds the query from page one.
 */
const clearFilters = () => {
  searchQuery.value = ''
  searchFilter.value = ''
  statusFilter.value = 'all'
  resetPagination()
}

watchDebounced(
  searchQuery,
  (query) => {
    searchFilter.value = query.trim()
    resetPagination()
  },
  { debounce: 250, maxWait: 500 }
)
watch(statusFilter, resetPagination)

/**
 * Advances to the next page when the loader exposed a `next_cursor`.
 * Pushes the current cursor (possibly `undefined` for page one) onto history so
 * `handlePreviousPage` can return here.
 */
const handleNextPage = () => {
  const nextCursor = workspacePage.value?.next_cursor
  if (!nextCursor) return
  cursorHistory.value.push(currentCursor.value)
  currentCursor.value = nextCursor
}

/**
 * Returns to the previous page by popping the saved cursor.
 * No-op when already on the first page; the loader then refetches page one.
 */
const { t } = useI18n()
const router = useRouter()

const workspaceColumns: DataTableColumn[] = [
  { key: 'company_name', label: 'Company & Role', sortable: true },
  { key: 'status', label: 'Status', sortable: true },
  { key: 'created_at', label: 'Created', sortable: true },
  { key: 'actions', label: '', align: 'right' },
]

const filterFields = computed<FilterFieldConfig[]>(() => [
  {
    key: 'status',
    label: t('workspaces.filterLabel'),
    type: 'chips',
    options: statusOptions.map((st) => ({
      label: st === 'all' ? t('workspaces.allStatuses') : t(`common.status.${st}`),
      value: st,
    })),
  },
])

const filterModel = computed<Record<string, string>>({
  get: () => ({ status: statusFilter.value }),
  set: (val) => {
    const next = val.status as WorkspaceStatus | 'all' | undefined
    statusFilter.value = next && statusOptions.includes(next) ? next : 'all'
  },
})

const handlePreviousPage = () => {
  if (!cursorHistory.value.length) return
  currentCursor.value = cursorHistory.value.pop()
}
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('workspaces.title') }}</h1>
        <p class="page-lede">{{ $t('workspaces.subtitle') }}</p>
      </div>

      <AppButton to="/interviews/new" variant="primary" size="md">
        <Plus class="action-icon" aria-hidden="true" />
        <span>{{ $t('workspaces.newWorkspace') }}</span>
      </AppButton>
    </header>

    <section class="wb-panel" aria-label="Workspaces list">
      <AppFilterBar
        v-model="filterModel"
        v-model:search="searchQuery"
        :filters="filterFields"
        :search-placeholder="$t('workspaces.searchPlaceholder')"
        :result-count="workspacePage?.total_count ?? filteredWorkspaces.length"
        result-label="workspaces"
        embedded
        @reset="clearFilters"
      />

      <AppDataTable
        :columns="workspaceColumns"
        :rows="filteredWorkspaces"
        row-key="id"
        :aria-label="$t('workspaces.title')"
        :loading="pending"
        :error="error ? $t('workspaces.loadError') : null"
        :empty-text="$t('workspaces.empty')"
        client-sort
        embedded
        row-clickable
        @retry="refresh()"
        @row-click="(ws) => router.push(`/interviews/${encodeURIComponent(ws.id)}/overview`)"
      >
        <template #cell-company_name="{ row }">
          <div class="row-main">
            <NuxtLink
              :to="`/interviews/${encodeURIComponent(row.id)}/overview`"
              class="row-company"
              @click.stop
            >
              {{ row.company_name }}
            </NuxtLink>
            <p class="row-meta">
              <span class="row-role">{{ row.role_title }}</span>
              <template v-if="row.seniority">
                <span class="meta-sep" aria-hidden="true">·</span>
                <span class="row-level">{{ row.seniority }}</span>
              </template>
            </p>
          </div>
        </template>

        <template #cell-status="{ row }">
          <div class="status-cell">
            <StatusBadge :status="row.status" size="xs" />
            <span v-if="row.status === 'processing'" class="progress-value">
              {{ row.progress_percent }}%
            </span>
          </div>
        </template>

        <template #cell-created_at="{ row }">
          <time class="row-date" :datetime="row.created_at">{{ formatDisplayDate(row.created_at) }}</time>
        </template>

        <template #cell-actions="{ row }">
          <NuxtLink
            :to="`/interviews/${encodeURIComponent(row.id)}/overview`"
            class="row-action"
            :aria-label="`${$t('workspaces.openWorkspace')} ${row.company_name} — ${row.role_title}`"
            @click.stop
          >
            <span>{{ $t('workspaces.openWorkspace') }}</span>
            <ArrowRight class="action-icon" aria-hidden="true" />
          </NuxtLink>
        </template>
      </AppDataTable>

      <footer v-if="!pending && !error && filteredWorkspaces.length" class="register-footer">
        <span class="register-count">
          {{ $t('workspaces.totalCount', { count: workspacePage?.total_count ?? filteredWorkspaces.length }) }}
        </span>

        <div v-if="workspacePage && workspacePage.total_count > 20" class="pager">
          <span class="pager-page">PAGE {{ String(pageNumber).padStart(2, '0') }}</span>
          <button
            type="button"
            class="pager-button"
            :disabled="cursorHistory.length === 0"
            @click="handlePreviousPage"
          >
            {{ $t('common.previous') }}
          </button>
          <button
            type="button"
            class="pager-button"
            :disabled="!workspacePage.next_cursor"
            @click="handleNextPage"
          >
            {{ $t('common.next') }}
          </button>
        </div>
      </footer>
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
.page-heading h1 {
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.page-lede {
  max-width: 62ch;
  margin-top: 0.35rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
}
.primary-action {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  flex: none;
  min-height: 2.35rem;
  padding: 0.45rem 0.85rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  text-decoration: none;
  font-size: 0.8rem;
  font-weight: 650;
}
.primary-action:hover {
  filter: brightness(1.06);
}
.action-icon { width: 0.95rem; height: 0.95rem; flex: none; }
.filter-bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 0.85rem;
}
.search-field { display: grid; gap: 0.3rem; width: min(100%, 20rem); }
.field-label {
  color: var(--ink-muted);
  font: 600 0.6875rem/1.3 var(--font-mono);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.search-input-wrap { position: relative; }
.search-icon {
  position: absolute;
  left: 0.6rem;
  top: 50%;
  transform: translateY(-50%);
  width: 0.85rem;
  height: 0.85rem;
  color: var(--ink-muted);
  pointer-events: none;
}
.search-input {
  width: 100%;
  min-height: 2.35rem;
  padding: 0.4rem 0.65rem 0.4rem 1.95rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.8125rem;
}
.search-input::placeholder { color: var(--ink-muted); }
.status-filter {
  display: flex;
  flex-wrap: wrap;
  gap: 0;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-panel);
}
.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  min-height: 2.3rem;
  padding: 0.3rem 0.65rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.2 var(--font-mono);
  letter-spacing: 0.03em;
  text-transform: uppercase;
  cursor: pointer;
}
.filter-tab:last-child { border-right: 0; }
.filter-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.filter-tab.is-active { background: var(--accent-teal-dim); color: var(--accent-teal); }
.filter-dot { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: currentColor; opacity: 0.75; }
.filter-tab[aria-pressed="true"] .filter-dot { opacity: 1; }
.filter-dot[data-status="ready"] { background: var(--accent-teal); }
.filter-dot[data-status="processing"] { background: var(--accent-amber); }
.filter-dot[data-status="failed"] { background: var(--accent-coral); }
.filter-dot[data-status="pending"] { background: var(--ink-muted); }
.workspace-register {
  margin: 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  overflow: hidden;
}
.register-row {
  display: grid;
  grid-template-columns: 2.25rem minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 0.75rem;
  padding: 0.8rem 0.9rem;
  border-bottom: 1px solid var(--border-hairline);
}
.register-row:last-child { border-bottom: 0; }
.register-row:hover { background: var(--bg-elevated); }
.row-index {
  color: var(--ink-muted);
  font: 600 0.72rem/1 var(--font-mono);
  align-self: start;
  padding-top: 0.25rem;
}
.row-main { min-width: 0; display: grid; gap: 0.25rem; }
.row-title { display: flex; align-items: center; gap: 0.5rem; min-width: 0; }
.row-company {
  color: var(--ink-primary);
  font-size: 0.9375rem;
  font-weight: 600;
  text-decoration: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.row-company:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
  color: var(--accent-teal);
}
.row-meta {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
  color: var(--ink-muted);
  font-size: 0.75rem;
  min-width: 0;
}
.row-role { color: var(--ink-secondary); font-weight: 500; }
.row-level { text-transform: capitalize; }
.row-meta time { font-family: var(--font-mono); font-size: 0.6875rem; }
.meta-sep { color: var(--border-strong); }
.row-progress { display: grid; grid-template-columns: auto auto; gap: 0.15rem 0.4rem; align-items: center; flex: none; min-width: 6rem; }
.progress-label { color: var(--ink-muted); font: 600 0.625rem/1 var(--font-mono); text-transform: uppercase; letter-spacing: 0.04em; }
.progress-value { justify-self: end; color: var(--accent-amber); font: 600 0.6875rem/1 var(--font-mono); font-variant-numeric: tabular-nums; }
.progress-track { grid-column: 1 / -1; height: 0.25rem; border-radius: 2px; background: var(--bg-canvas); overflow: hidden; }
.progress-fill { display: block; height: 100%; background: var(--accent-amber); }
.row-action {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex: none;
  padding: 0.35rem 0.6rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}
.row-action:hover {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.register-footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; padding-top: 0.25rem; }
.register-count { color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.pager { display: flex; align-items: center; gap: 0.5rem; }
.pager-page { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); letter-spacing: 0.04em; }
.pager-button {
  min-height: 2.2rem;
  padding: 0.3rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.pager-button:hover:not(:disabled) { border-color: var(--border-strong); background: var(--bg-elevated); }
.pager-button:disabled { opacity: 0.4; cursor: not-allowed; }
.state-message {
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.84rem;
}
.state-message h2 { color: var(--ink-primary); font-size: 0.95rem; font-weight: 600; margin-bottom: 0.35rem; }
.state-error {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
.state-error h2 { color: var(--accent-coral); }
.state-empty { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.text-button {
  border: 0;
  background: none;
  padding: 0;
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}
.loading-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.loading-row {
  display: grid;
  grid-template-columns: 2.25rem minmax(0, 1fr) 6rem;
  gap: 0.85rem;
  align-items: center;
  padding: 0.95rem 0.9rem;
  border-bottom: 1px solid var(--border-hairline);
}
.loading-row:last-child { border-bottom: 0; }
.loading-line {
  height: 0.75rem;
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%);
  background-size: 200% 100%;
  animation: loading-sweep 1.4s ease-in-out infinite;
}
.loading-index { width: 1.4rem; }
.loading-main { width: min(100%, 26rem); }
.loading-side { width: 5rem; justify-self: end; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes loading-sweep { to { background-position: -200% 0; } }
@media (max-width: 850px) {
  .register-row { grid-template-columns: 2rem minmax(0, 1fr) auto; gap: 0.55rem; }
  .row-progress { grid-column: 2; grid-row: 2; grid-template-columns: auto auto; min-width: 0; margin-top: 0.2rem; }
  .row-action { grid-column: 2 / -1; justify-self: start; padding-left: 0; min-height: 2.5rem; }
}
@media (max-width: 560px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .page-heading h1 { font-size: 1.35rem; }
  .primary-action, .filter-tab, .search-input, .pager-button { min-height: 44px; }
  .register-row { grid-template-columns: 1.6rem minmax(0, 1fr); padding: 0.7rem 0.65rem; }
  .row-progress { grid-column: 2; grid-row: auto; }
  .row-action { grid-column: 2; min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .loading-line { animation: none; } }
</style>
