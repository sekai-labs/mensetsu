<script setup lang="ts">
interface Props {
  variant?: 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger'
  size?: 'xs' | 'sm' | 'md' | 'lg'
  type?: 'button' | 'submit' | 'reset'
  disabled?: boolean
  loading?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'primary',
  size: 'sm',
  type: 'button',
  disabled: false,
  loading: false,
})

/**
 * CSS class for the button's visual variant (`primary`, `secondary`,
 * `outline`, `ghost`, or `danger`).
 */
const variantClasses = computed(() => {
  switch (props.variant) {
    case 'primary':
      return 'app-btn-primary'
    case 'secondary':
      return 'app-btn-secondary'
    case 'outline':
      return 'app-btn-outline'
    case 'ghost':
      return 'app-btn-ghost'
    case 'danger':
      return 'app-btn-danger'
  }
})

/**
 * CSS class for the button's size preset (`xs`, `sm`, `md`, or `lg`).
 */
const sizeClasses = computed(() => {
  switch (props.size) {
    case 'xs':
      return 'app-btn-xs'
    case 'sm':
      return 'app-btn-sm'
    case 'md':
      return 'app-btn-md'
    case 'lg':
      return 'app-btn-lg'
  }
})
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    class="app-btn"
    :class="[variantClasses, sizeClasses]"
  >
    <svg
      v-if="loading"
      class="app-btn-spinner"
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
      aria-hidden="true"
    >
      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
    </svg>
    <slot />
  </button>
</template>

<style scoped>
.app-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 3px;
  font-weight: 600;
  line-height: 1.2;
  user-select: none;
  cursor: pointer;
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}

.app-btn:focus-visible {
  outline: 2px solid var(--accent-teal, #2dd4bf);
  outline-offset: 2px;
}

.app-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.app-btn-primary {
  background: var(--accent-teal, #2dd4bf);
  border: 1px solid var(--accent-teal, #2dd4bf);
  color: var(--accent-teal-ink, #071312);
}

.app-btn-primary:hover:not(:disabled) {
  background: var(--accent-teal-hover, #26bfa9);
  border-color: var(--accent-teal-hover, #26bfa9);
}

.app-btn-secondary {
  background: var(--bg-active, #202731);
  border: 1px solid var(--border-hairline, #252a34);
  color: var(--ink-primary, #e6edf3);
}

.app-btn-secondary:hover:not(:disabled) {
  background: var(--bg-elevated, #1b1f26);
  border-color: var(--border-strong, #363e4d);
}

.app-btn-outline {
  background: var(--bg-elevated, #1b1f26);
  border: 1px solid var(--border-strong, #363e4d);
  color: var(--ink-primary, #e6edf3);
}

.app-btn-outline:hover:not(:disabled) {
  background: var(--bg-active, #202731);
  border-color: var(--ink-muted, #8b949e);
}

.app-btn-ghost {
  background: transparent;
  border: 1px solid transparent;
  color: var(--ink-muted, #8b949e);
}

.app-btn-ghost:hover:not(:disabled) {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.app-btn-danger {
  background: var(--accent-coral-dim, rgba(239, 68, 68, 0.13));
  border: 1px solid var(--accent-coral-border, rgba(248, 113, 113, 0.42));
  color: var(--accent-coral, #f87171);
}

.app-btn-danger:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.22);
}

.app-btn-xs { padding: 0.28rem 0.55rem; font-size: 0.72rem; gap: 0.3rem; min-height: 1.75rem; }
.app-btn-sm { padding: 0.4rem 0.75rem; font-size: 0.78rem; gap: 0.4rem; min-height: 2.125rem; }
.app-btn-md { padding: 0.5rem 0.95rem; font-size: 0.875rem; gap: 0.5rem; min-height: 2.375rem; }
.app-btn-lg { padding: 0.65rem 1.2rem; font-size: 0.9375rem; gap: 0.55rem; min-height: 2.75rem; }

.app-btn-spinner {
  width: 0.875rem;
  height: 0.875rem;
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
