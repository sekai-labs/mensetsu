<script setup lang="ts">
interface Props {
  modelValue?: string | number
  label?: string
  id?: string
  type?: string
  placeholder?: string
  required?: boolean
  disabled?: boolean
  error?: string
  hint?: string
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: '',
  type: 'text',
  placeholder: '',
  required: false,
  disabled: false,
  error: '',
  hint: '',
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const fallbackId = useId()
const inputId = computed(() => props.id || `input-${fallbackId}`)
</script>

<template>
  <div class="app-input-field">
    <div v-if="label" class="app-input-head">
      <label :for="inputId" class="app-input-label">
        {{ label }}
        <span v-if="required" class="app-input-required">*</span>
      </label>
      <slot name="label-right" />
    </div>

    <div class="app-input-wrap">
      <input
        :id="inputId"
        :type="type"
        :value="modelValue"
        :placeholder="placeholder"
        :required="required"
        :disabled="disabled"
        class="app-input-control"
        :class="{ 'has-error': Boolean(error), 'has-suffix': Boolean($slots.suffix) }"
        @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
      >
      <div v-if="$slots.suffix" class="app-input-suffix">
        <slot name="suffix" />
      </div>
    </div>

    <p v-if="error" role="alert" class="app-input-error">
      {{ error }}
    </p>
    <p v-else-if="hint" class="app-input-hint">
      {{ hint }}
    </p>
  </div>
</template>

<style scoped>
.app-input-field {
  width: 100%;
  display: grid;
  gap: 0.4rem;
}

.app-input-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.app-input-label {
  display: block;
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--ink-secondary);
}

.app-input-required {
  color: var(--accent-coral);
  margin-left: 0.15rem;
}

.app-input-wrap {
  position: relative;
}

.app-input-control {
  display: block;
  width: 100%;
  min-height: 2.75rem;
  padding: 0.55rem 0.85rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-strong);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.875rem;
  transition: border-color 150ms ease, box-shadow 150ms ease;
}

.app-input-control.has-suffix {
  padding-right: 2.5rem;
}

.app-input-control::placeholder {
  color: var(--ink-muted);
}

.app-input-control:focus {
  outline: none;
  border-color: var(--brand-blue);
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
}

.app-input-control:disabled {
  background: var(--bg-elevated);
  opacity: 0.6;
}

.app-input-control.has-error {
  border-color: var(--accent-coral-border);
}

.app-input-control.has-error:focus {
  border-color: var(--accent-coral);
  box-shadow: 0 0 0 3px var(--accent-coral-dim);
}

.app-input-suffix {
  position: absolute;
  inset: 0 0 0 auto;
  padding-right: 0.75rem;
  display: flex;
  align-items: center;
  color: var(--ink-muted);
}

.app-input-error {
  margin: 0;
  font-size: 0.78rem;
  color: var(--accent-coral);
}

.app-input-hint {
  margin: 0;
  font-size: 0.78rem;
  color: var(--ink-muted);
}
</style>
