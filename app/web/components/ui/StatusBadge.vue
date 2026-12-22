<script setup lang="ts">
import type { WorkspaceStatus } from '~/models/common.model'

interface Props {
  status: WorkspaceStatus | string
  size?: 'xs' | 'sm' | 'md'
  showDot?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  size: 'sm',
  showDot: true,
})

const { t, te } = useI18n()

/**
 * Localized status label; falls back to a capitalized status string, or the
 * localized `pending` label when no status is supplied.
 */
const label = computed(() => {
  const key = `common.status.${props.status?.toLowerCase()}`
  if (te(key)) return t(key)
  return props.status ? props.status.charAt(0).toUpperCase() + props.status.slice(1) : t('common.status.pending')
})

/**
 * Tone class for the status: ready/completed, processing/running/active,
 * failed/error, and a pending default, matched case-insensitively.
 */
const tone = computed(() => {
  switch (props.status?.toLowerCase()) {
    case 'ready':
    case 'completed':
      return 'is-ready'
    case 'processing':
    case 'running':
    case 'active':
      return 'is-processing'
    case 'failed':
    case 'error':
      return 'is-failed'
    default:
      return 'is-pending'
  }
})
</script>

<template>
  <span
    class="status-badge"
    :class="[tone, size === 'xs' ? 'size-xs' : size === 'md' ? 'size-md' : 'size-sm']"
    role="status"
    :aria-label="`Status: ${label}`"
  >
    <span v-if="showDot" class="status-dot" aria-hidden="true" />
    <span>{{ label }}</span>
  </span>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-family: var(--font-sans);
  font-weight: 650;
  line-height: 1.2;
  letter-spacing: 0.01em;
  white-space: nowrap;
  user-select: none;
}

.status-dot {
  width: 0.42rem;
  height: 0.42rem;
  border-radius: 50%;
  flex: none;
  background: currentColor;
}

.is-ready {
  color: var(--accent-green-ink);
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
}

.is-ready .status-dot {
  background: var(--accent-green);
}

.is-processing {
  color: var(--accent-amber);
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
}

.is-processing .status-dot {
  animation: status-blink 1.6s ease-in-out infinite;
}

.is-failed {
  color: var(--accent-coral);
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
}

.is-pending {
  color: var(--ink-muted);
}

.size-xs { padding: 0.2rem 0.55rem; font-size: 0.68rem; }
.size-sm { padding: 0.28rem 0.7rem; font-size: 0.75rem; }
.size-md { padding: 0.36rem 0.85rem; font-size: 0.8125rem; }

@keyframes status-blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}

@media (prefers-reduced-motion: reduce) {
  .is-processing .status-dot {
    animation: none;
  }
}
</style>
