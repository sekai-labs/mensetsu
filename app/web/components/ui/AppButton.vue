<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  variant?: 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger'
  size?: 'xs' | 'sm' | 'md' | 'lg'
  type?: 'button' | 'submit' | 'reset'
  to?: string
  pill?: boolean
  disabled?: boolean
  loading?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'primary',
  size: 'sm',
  type: 'button',
  to: undefined,
  pill: false,
  disabled: false,
  loading: false,
})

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
  <NuxtLink
    v-if="to"
    :to="to"
    class="app-btn"
    :class="[variantClasses, sizeClasses, { 'is-pill': pill, 'is-disabled': disabled || loading }]"
    :aria-disabled="disabled || loading ? 'true' : undefined"
  >
    <slot />
  </NuxtLink>
  <button
    v-else
    :type="type"
    :disabled="disabled || loading"
    class="app-btn"
    :class="[variantClasses, sizeClasses, { 'is-pill': pill }]"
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
  gap: 0.45rem;
  border-radius: var(--radius-sm);
  font-family: var(--font-sans);
  font-weight: 600;
  line-height: 1.2;
  text-decoration: none;
  white-space: nowrap;
  user-select: none;
  cursor: pointer;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease, box-shadow 140ms ease;
}

.app-btn.is-pill {
  border-radius: var(--radius-pill);
}

.app-btn:focus-visible {
  outline: 2px solid var(--brand-blue);
  outline-offset: 2px;
}

.app-btn:disabled,
.app-btn.is-disabled {
  opacity: 0.48;
  cursor: not-allowed;
  pointer-events: none;
}

.app-btn-primary {
  background: var(--btn-primary-bg);
  border: 1px solid transparent;
  color: var(--btn-primary-fg);
}

.app-btn-primary:hover:not(:disabled) {
  background: var(--btn-primary-hover);
}

.app-btn-secondary {
  background: var(--bg-elevated);
  border: 1px solid var(--border-hairline);
  color: var(--ink-primary);
}

.app-btn-secondary:hover:not(:disabled) {
  background: var(--bg-active);
  border-color: var(--border-strong);
}

.app-btn-outline {
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  color: var(--ink-primary);
}

.app-btn-outline:hover:not(:disabled) {
  background: var(--bg-elevated);
  border-color: var(--ink-muted);
}

.app-btn-ghost {
  background: transparent;
  border: 1px solid transparent;
  color: var(--ink-muted);
}

.app-btn-ghost:hover:not(:disabled) {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.app-btn-danger {
  background: var(--accent-coral-dim);
  border: 1px solid var(--accent-coral-border);
  color: var(--accent-coral);
}

.app-btn-danger:hover:not(:disabled) {
  filter: brightness(1.06);
}

.app-btn-xs {
  min-height: 1.85rem;
  padding: 0 0.65rem;
  font-size: 0.74rem;
}

.app-btn-sm {
  min-height: 2.2rem;
  padding: 0 0.85rem;
  font-size: 0.8rem;
}

.app-btn-md {
  min-height: 2.4rem;
  padding: 0 1rem;
  font-size: 0.84rem;
}

.app-btn-lg {
  min-height: 2.7rem;
  padding: 0 1.25rem;
  font-size: 0.9rem;
}

.app-btn-spinner {
  width: 0.9rem;
  height: 0.9rem;
  animation: app-btn-spin 0.8s linear infinite;
}

@keyframes app-btn-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
