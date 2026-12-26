<script setup lang="ts">
import { computed } from 'vue'
import { RotateCcw } from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'

export interface FilterOption {
  label: string
  value: string
  count?: number
}

export interface FilterFieldConfig {
  key: string
  label: string
  type: 'select' | 'chips' | 'date'
  options?: FilterOption[]
  placeholder?: string
}

interface Props {
  modelValue: Record<string, string>
  filters?: FilterFieldConfig[]
  search?: string
  searchPlaceholder?: string
  showSearch?: boolean
  resultCount?: number | null
  resultLabel?: string
  embedded?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  filters: () => [],
  search: '',
  searchPlaceholder: 'Filter…',
  showSearch: true,
  resultCount: null,
  resultLabel: 'results',
  embedded: false,
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: Record<string, string>): void
  (e: 'update:search', value: string): void
  (e: 'reset'): void
}>()

const setFilter = (key: string, value: string) => {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

const activeFilterCount = computed(() => {
  let count = props.search.trim() ? 1 : 0
  for (const field of props.filters) {
    const val = props.modelValue[field.key]
    const defaultVal = field.type === 'date' ? '' : (field.options?.[0]?.value ?? 'all')
    if (val && val !== defaultVal) count += 1
  }
  return count
})

const handleReset = () => {
  const next: Record<string, string> = {}
  for (const field of props.filters) {
    next[field.key] = field.type === 'date' ? '' : (field.options?.[0]?.value ?? 'all')
  }
  emit('update:search', '')
  emit('update:modelValue', next)
  emit('reset')
}
</script>

<template>
  <section class="filter-bar" :class="{ 'is-embedded': embedded }" aria-label="Filters">
    <div class="filter-row">
      <div v-if="showSearch" class="filter-search">
        <AppSearchInput
          :model-value="search"
          :placeholder="searchPlaceholder"
          @update:model-value="emit('update:search', $event)"
        />
      </div>

      <div class="filter-fields">
        <template v-for="field in filters" :key="field.key">
          <div v-if="field.type === 'chips'" class="chip-group" role="group" :aria-label="field.label">
            <span class="field-caption">{{ field.label }}</span>
            <div class="chip-list">
              <button
                v-for="opt in field.options || []"
                :key="opt.value"
                type="button"
                class="chip-btn"
                :class="{ 'is-active': (modelValue[field.key] ?? field.options?.[0]?.value) === opt.value }"
                :aria-pressed="(modelValue[field.key] ?? field.options?.[0]?.value) === opt.value"
                @click="setFilter(field.key, opt.value)"
              >
                <span>{{ opt.label }}</span>
                <span v-if="opt.count !== undefined" class="chip-count">{{ opt.count }}</span>
              </button>
            </div>
          </div>

          <label v-else-if="field.type === 'select'" class="select-field">
            <span class="field-caption">{{ field.label }}</span>
            <select
              class="filter-select"
              :value="modelValue[field.key] ?? field.options?.[0]?.value ?? 'all'"
              @change="setFilter(field.key, ($event.target as HTMLSelectElement).value)"
            >
              <option v-for="opt in field.options || []" :key="opt.value" :value="opt.value">
                {{ opt.label }}
              </option>
            </select>
          </label>

          <label v-else-if="field.type === 'date'" class="select-field">
            <span class="field-caption">{{ field.label }}</span>
            <input
              type="date"
              class="filter-input"
              :value="modelValue[field.key] || ''"
              @input="setFilter(field.key, ($event.target as HTMLInputElement).value)"
            />
          </label>
        </template>
      </div>

      <div class="filter-meta">
        <span v-if="resultCount !== null" class="result-count">
          {{ resultCount }} {{ resultLabel }}
        </span>
        <button
          v-if="activeFilterCount > 0"
          type="button"
          class="reset-btn"
          @click="handleReset"
        >
          <RotateCcw class="reset-icon" aria-hidden="true" />
          <span>Reset ({{ activeFilterCount }})</span>
        </button>
        <slot name="actions" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.filter-bar {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  padding: 0.75rem 0.95rem;
}

.filter-bar.is-embedded {
  border: 0;
  border-radius: 0;
  background: transparent;
  padding: 0.75rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.filter-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem 0.9rem;
}

.filter-search {
  flex: 1 1 14rem;
  min-width: 12rem;
}

.filter-fields {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem 0.8rem;
}

.chip-group,
.select-field {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.field-caption {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--ink-muted);
  white-space: nowrap;
}

.chip-list {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 0.3rem;
}

.chip-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.3rem 0.68rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.77rem;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s;
}

.chip-btn:hover {
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.chip-btn.is-active {
  border-color: var(--brand-blue);
  background: var(--bg-active);
  color: var(--brand-blue);
  font-weight: 600;
}

.chip-count {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-variant-numeric: tabular-nums;
  color: var(--ink-subtle);
}

.filter-select,
.filter-input {
  height: 2.15rem;
  padding: 0 0.7rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.8rem;
}

.filter-meta {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
}

.result-count {
  font-family: var(--font-mono);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
  color: var(--ink-muted);
}

.reset-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.3rem 0.65rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.reset-icon {
  width: 0.78rem;
  height: 0.78rem;
}
</style>
