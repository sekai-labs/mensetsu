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
/**
 * Resolved `id` used to link the label and input: the supplied `id` when
 * present, otherwise a stable generated fallback.
 */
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
  gap: 0.35rem;
}

.app-input-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.app-input-label {
  display: block;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--ink-secondary, #b1bac4);
}

.app-input-required {
  color: var(--accent-coral, #f87171);
  margin-left: 0.15rem;
}

.app-input-wrap {
  position: relative;
}

.app-input-control {
  display: block;
  width: 100%;
  min-height: 2.35rem;
  padding: 0.45rem 0.75rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-canvas, #111217);
  color: var(--ink-primary, #e6edf3);
  font-size: 0.8125rem;
  transition: border-color 150ms ease;
}

.app-input-control.has-suffix {
  padding-right: 2.25rem;
}

.app-input-control::placeholder {
  color: var(--ink-muted, #8b949e);
}

.app-input-control:focus {
  outline: none;
  border-color: var(--accent-teal, #2dd4bf);
}

.app-input-control:disabled {
  background: var(--bg-panel, #14171c);
  opacity: 0.6;
}

.app-input-control.has-error {
  border-color: var(--accent-coral-border, rgba(248, 113, 113, 0.42));
}

.app-input-control.has-error:focus {
  border-color: var(--accent-coral, #f87171);
}

.app-input-suffix {
  position: absolute;
  inset: 0 0 0 auto;
  padding-right: 0.65rem;
  display: flex;
  align-items: center;
  color: var(--ink-muted, #8b949e);
}

.app-input-error {
  margin: 0;
  font-size: 0.72rem;
  color: var(--accent-coral, #f87171);
}

.app-input-hint {
  margin: 0;
  font-size: 0.72rem;
  color: var(--ink-muted, #8b949e);
}
</style>
