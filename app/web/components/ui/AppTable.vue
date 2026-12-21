<script setup lang="ts">
interface Props {
  ariaLabel?: string
  compact?: boolean
  format?: 'auto' | '1' | '3'
}

withDefaults(defineProps<Props>(), {
  ariaLabel: 'Data table',
  compact: false,
  format: 'auto',
})
</script>

<template>
  <div
    class="app-table-wrap"
    :class="[
      { 'is-compact': compact },
      format === '1' ? 'is-format-1' : format === '3' ? 'is-format-3' : '',
    ]"
    role="region"
    :aria-label="ariaLabel"
    tabindex="0"
  >
    <slot />
  </div>
</template>

<style scoped>
.app-table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.app-table-wrap:focus-visible {
  outline: 2px solid var(--brand-blue);
  outline-offset: 2px;
}

.app-table-wrap :deep(table) {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 0.84rem;
  color: var(--ink-primary);
}

.app-table-wrap.is-format-1 :deep(table) {
  table-layout: fixed;
}

.app-table-wrap.is-format-3 :deep(table) {
  table-layout: fixed;
}

.app-table-wrap.is-format-3 :deep(thead th:nth-child(1)),
.app-table-wrap.is-format-3 :deep(tbody td:nth-child(1)),
.app-table-wrap.is-format-3 :deep(tbody th:nth-child(1)) {
  width: 30%;
}

.app-table-wrap.is-format-3 :deep(thead th:nth-child(2)),
.app-table-wrap.is-format-3 :deep(tbody td:nth-child(2)) {
  width: 42%;
}

.app-table-wrap.is-format-3 :deep(thead th:nth-child(3)),
.app-table-wrap.is-format-3 :deep(tbody td:nth-child(3)) {
  width: 28%;
}

.app-table-wrap :deep(thead th) {
  padding: 0.65rem 0.9rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  white-space: nowrap;
}

.app-table-wrap :deep(tbody td),
.app-table-wrap :deep(tbody th) {
  padding: 0.75rem 0.9rem;
  border-bottom: 1px solid var(--border-hairline);
  vertical-align: middle;
  font-weight: 400;
  text-align: left;
}

.app-table-wrap.is-compact :deep(thead th) {
  padding: 0.52rem 0.75rem;
}

.app-table-wrap.is-compact :deep(tbody td),
.app-table-wrap.is-compact :deep(tbody th) {
  padding: 0.58rem 0.75rem;
  font-size: 0.8rem;
}

.app-table-wrap :deep(tbody tr:last-child td),
.app-table-wrap :deep(tbody tr:last-child th) {
  border-bottom: 0;
}

.app-table-wrap :deep(tbody tr:hover) {
  background: var(--bg-elevated);
}

.app-table-wrap :deep(.is-numeric) {
  font-variant-numeric: tabular-nums;
  text-align: right;
}
</style>
