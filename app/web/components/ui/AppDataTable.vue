<script setup lang="ts" generic="T extends Record<string, any>">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import AppTable from '~/components/ui/AppTable.vue'

export interface DataTableColumn {
  key: string
  label: string
  align?: 'left' | 'right' | 'center'
  numeric?: boolean
  sortable?: boolean
  width?: string
}

interface Props {
  columns: DataTableColumn[]
  rows: T[]
  rowKey?: string | ((row: T, index: number) => string)
  ariaLabel?: string
  compact?: boolean
  loading?: boolean
  error?: string | null
  emptyTitle?: string
  emptyText?: string
  sortKey?: string
  sortDir?: 'asc' | 'desc'
  clientSort?: boolean
  page?: number
  pageSize?: number
  totalItems?: number
  rowClickable?: boolean
  embedded?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  rowKey: 'id',
  ariaLabel: 'Data table',
  compact: false,
  loading: false,
  error: null,
  emptyTitle: 'No matching rows',
  emptyText: 'Adjust your filters or check back once data is available.',
  sortKey: '',
  sortDir: 'asc',
  clientSort: false,
  page: 1,
  pageSize: 0,
  totalItems: 0,
  rowClickable: false,
  embedded: false,
})

const emit = defineEmits<{
  (e: 'update:sortKey', key: string): void
  (e: 'update:sortDir', dir: 'asc' | 'desc'): void
  (e: 'sort', payload: { key: string; dir: 'asc' | 'desc' }): void
  (e: 'update:page', page: number): void
  (e: 'row-click', row: T): void
  (e: 'retry'): void
}>()

const internalSortKey = ref(props.sortKey)
const internalSortDir = ref<'asc' | 'desc'>(props.sortDir)

const activeSortKey = computed(() => props.sortKey || internalSortKey.value)
const activeSortDir = computed(() => (props.sortKey ? props.sortDir : internalSortDir.value))

const toggleSort = (col: DataTableColumn) => {
  if (!col.sortable) return
  const nextDir: 'asc' | 'desc' =
    activeSortKey.value === col.key && activeSortDir.value === 'asc' ? 'desc' : 'asc'
  internalSortKey.value = col.key
  internalSortDir.value = nextDir
  emit('update:sortKey', col.key)
  emit('update:sortDir', nextDir)
  emit('sort', { key: col.key, dir: nextDir })
}

const sortedRows = computed(() => {
  if (!props.clientSort || !activeSortKey.value) return props.rows
  const key = activeSortKey.value
  const dir = activeSortDir.value === 'asc' ? 1 : -1
  return [...props.rows].sort((a, b) => {
    const va = a[key]
    const vb = b[key]
    if (va === vb) return 0
    if (va === null || va === undefined) return 1
    if (vb === null || vb === undefined) return -1
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * dir
    return String(va).localeCompare(String(vb), undefined, { numeric: true }) * dir
  })
})

const effectiveTotal = computed(() =>
  props.totalItems > 0 ? props.totalItems : sortedRows.value.length
)

const totalPages = computed(() => {
  if (!props.pageSize || props.pageSize <= 0) return 1
  return Math.max(1, Math.ceil(effectiveTotal.value / props.pageSize))
})

const visibleRows = computed(() => {
  if (!props.pageSize || props.pageSize <= 0) return sortedRows.value
  if (props.totalItems > sortedRows.value.length) return sortedRows.value
  const start = (Math.max(1, props.page) - 1) * props.pageSize
  return sortedRows.value.slice(start, start + props.pageSize)
})

const resolveKey = (row: T, index: number) => {
  if (typeof props.rowKey === 'function') return props.rowKey(row, index)
  const raw = row[props.rowKey]
  return raw !== undefined && raw !== null ? String(raw) : `row-${index}`
}
</script>

<template>
  <div class="data-table-shell" :class="{ 'is-embedded': embedded }">
    <div v-if="loading" class="table-state" role="status" aria-busy="true">
      <div v-for="n in 4" :key="n" class="table-skeleton-row" />
    </div>

    <div v-else-if="error" class="table-error" role="alert">
      <p class="error-msg">{{ error }}</p>
      <button type="button" class="table-btn" @click="emit('retry')">Retry</button>
    </div>

    <div v-else-if="visibleRows.length === 0" class="table-empty">
      <slot name="empty">
        <p class="empty-title">{{ emptyTitle }}</p>
        <p class="empty-text">{{ emptyText }}</p>
      </slot>
    </div>

    <AppTable v-else :aria-label="ariaLabel" :compact="compact" :flush="embedded">
      <table>
        <thead>
          <tr>
            <th
              v-for="col in columns"
              :key="col.key"
              scope="col"
              :class="[
                col.numeric || col.align === 'right' ? 'is-numeric' : '',
                col.align === 'center' ? 'is-center' : '',
              ]"
              :style="col.width ? { width: col.width } : undefined"
            >
              <button
                v-if="col.sortable"
                type="button"
                class="sort-btn"
                :class="{ 'is-active': activeSortKey === col.key }"
                @click="toggleSort(col)"
              >
                <span>{{ col.label }}</span>
                <ArrowUp v-if="activeSortKey === col.key && activeSortDir === 'asc'" class="sort-icon" aria-hidden="true" />
                <ArrowDown v-else-if="activeSortKey === col.key && activeSortDir === 'desc'" class="sort-icon" aria-hidden="true" />
                <ArrowUpDown v-else class="sort-icon is-idle" aria-hidden="true" />
              </button>
              <span v-else>{{ col.label }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(row, idx) in visibleRows"
            :key="resolveKey(row, idx)"
            :class="{ 'is-clickable': rowClickable }"
            @click="rowClickable ? emit('row-click', row) : undefined"
          >
            <td
              v-for="col in columns"
              :key="`${resolveKey(row, idx)}-${col.key}`"
              :class="[
                col.numeric || col.align === 'right' ? 'is-numeric' : '',
                col.align === 'center' ? 'is-center' : '',
              ]"
            >
              <slot :name="`cell-${col.key}`" :row="row" :value="row[col.key]" :index="idx">
                {{ row[col.key] ?? '—' }}
              </slot>
            </td>
          </tr>
        </tbody>
      </table>
    </AppTable>

    <div v-if="!loading && !error && pageSize > 0 && totalPages > 1" class="table-pagination">
      <span class="page-summary">
        Page {{ page }} of {{ totalPages }} · {{ effectiveTotal }} total
      </span>
      <div class="page-controls">
        <button
          type="button"
          class="table-btn"
          :disabled="page <= 1"
          aria-label="Previous page"
          @click="emit('update:page', Math.max(1, page - 1))"
        >
          <ChevronLeft class="page-icon" aria-hidden="true" />
          <span>Previous</span>
        </button>
        <button
          type="button"
          class="table-btn"
          :disabled="page >= totalPages"
          aria-label="Next page"
          @click="emit('update:page', Math.min(totalPages, page + 1))"
        >
          <span>Next</span>
          <ChevronRight class="page-icon" aria-hidden="true" />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.data-table-shell {
  display: grid;
  gap: 0.75rem;
}

.sort-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  border: 0;
  padding: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-transform: inherit;
  letter-spacing: inherit;
  cursor: pointer;
}

.sort-btn.is-active {
  color: var(--ink-primary);
}

.sort-icon {
  width: 0.8rem;
  height: 0.8rem;
}

.sort-icon.is-idle {
  opacity: 0.45;
}

.is-center {
  text-align: center !important;
}

.is-clickable {
  cursor: pointer;
}

.table-state {
  display: grid;
  gap: 0.45rem;
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.table-skeleton-row {
  height: 2.25rem;
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
}

.table-empty,
.table-error {
  padding: 1.75rem 1.25rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  text-align: center;
  display: grid;
  justify-items: center;
  gap: 0.35rem;
}

.empty-title {
  margin: 0;
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--ink-primary);
}

.empty-text,
.error-msg {
  margin: 0;
  font-size: 0.83rem;
  color: var(--ink-muted);
}

.error-msg {
  color: var(--accent-coral);
}

.table-pagination {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.65rem;
}

.data-table-shell.is-embedded {
  gap: 0;
}

.data-table-shell.is-embedded .table-empty,
.data-table-shell.is-embedded .table-error,
.data-table-shell.is-embedded .table-state {
  border: 0;
  border-radius: 0;
  background: transparent;
}

.data-table-shell.is-embedded .table-pagination {
  padding: 0.75rem 1.25rem;
  border-top: 1px solid var(--border-hairline);
}

.page-summary {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  font-variant-numeric: tabular-nums;
  color: var(--ink-muted);
}

.page-controls {
  display: flex;
  gap: 0.45rem;
}

.table-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.38rem 0.78rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.table-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.page-icon {
  width: 0.85rem;
  height: 0.85rem;
}
</style>
