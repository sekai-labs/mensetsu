<script setup lang="ts">
import { ref } from 'vue'
import { Search, X } from 'lucide-vue-next'

interface Props {
  modelValue?: string
  id?: string
  placeholder?: string
  ariaLabel?: string
  size?: 'sm' | 'md'
  disabled?: boolean
  clearable?: boolean
  autocomplete?: string
  type?: 'search' | 'text'
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: '',
  id: undefined,
  placeholder: '',
  ariaLabel: undefined,
  size: 'md',
  disabled: false,
  clearable: true,
  autocomplete: 'off',
  type: 'search',
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const inputRef = ref<HTMLInputElement | null>(null)

function onInput(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}

function clear() {
  emit('update:modelValue', '')
  inputRef.value?.focus()
}

function focus() {
  inputRef.value?.focus()
}

defineExpose({ focus })
</script>

<template>
  <div
    class="app-search"
    :class="[`is-${size}`, { 'is-disabled': disabled }]"
  >
    <Search class="app-search-icon" aria-hidden="true" />
    <input
      :id="id"
      ref="inputRef"
      :type="type"
      :value="modelValue"
      :placeholder="placeholder"
      :aria-label="ariaLabel || placeholder || 'Search'"
      :disabled="disabled"
      :autocomplete="autocomplete"
      class="app-search-control"
      @input="onInput"
    >
    <button
      v-if="clearable && modelValue && !disabled"
      type="button"
      class="app-search-clear"
      aria-label="Clear search"
      @click="clear"
    >
      <X class="app-search-clear-icon" aria-hidden="true" />
    </button>
  </div>
</template>

<style scoped>
.app-search {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-width: 0;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  transition: border-color 150ms ease, box-shadow 150ms ease;
}

.app-search.is-md {
  height: 2.375rem;
  padding: 0 0.75rem;
}

.app-search.is-sm {
  height: 1.875rem;
  padding: 0 0.55rem;
  border-radius: var(--radius-xs);
  border-color: var(--border-hairline);
  background: var(--bg-canvas);
}

.app-search:focus-within {
  border-color: var(--brand-blue);
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
}

.app-search.is-disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.app-search-icon {
  width: 0.9375rem;
  height: 0.9375rem;
  flex-shrink: 0;
  color: var(--ink-muted);
  pointer-events: none;
}

.app-search.is-sm .app-search-icon {
  width: 0.8125rem;
  height: 0.8125rem;
}

.app-search-control {
  flex: 1 1 auto;
  min-width: 0;
  width: 100%;
  height: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-size: 0.875rem;
  line-height: 1.25rem;
  outline: none;
  box-shadow: none;
}

.app-search.is-sm .app-search-control {
  font-size: 0.75rem;
  line-height: 1rem;
}

.app-search-control::placeholder {
  color: var(--ink-muted);
}

.app-search-control::-webkit-search-decoration,
.app-search-control::-webkit-search-cancel-button {
  -webkit-appearance: none;
  appearance: none;
  display: none;
}

.app-search-clear {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 1.25rem;
  height: 1.25rem;
  padding: 0;
  border: 0;
  border-radius: 9999px;
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
  transition: background-color 120ms ease, color 120ms ease;
}

.app-search-clear:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.app-search-clear-icon {
  width: 0.8125rem;
  height: 0.8125rem;
}
</style>
