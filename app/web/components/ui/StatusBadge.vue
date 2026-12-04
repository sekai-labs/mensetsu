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
  gap: 0.35rem;
  border: 1px solid var(--border-hairline, #252a34);
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
  font: 600 0.65rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  white-space: nowrap;
  user-select: none;
}

.status-dot {
  width: 0.38rem;
  height: 0.38rem;
  border-radius: 50%;
  flex: none;
  background: currentColor;
}

.is-ready {
  color: var(--accent-teal, #2dd4bf);
  border-color: var(--accent-teal-border, rgba(45, 212, 191, 0.38));
  background: var(--accent-teal-dim, rgba(45, 212, 191, 0.12));
}

.is-processing {
  color: var(--accent-amber, #fbbf24);
  border-color: var(--accent-amber-border, rgba(251, 191, 36, 0.4));
  background: var(--accent-amber-dim, rgba(245, 158, 11, 0.12));
}

.is-processing .status-dot {
  animation: status-blink 1.6s ease-in-out infinite;
}

.is-failed {
  color: var(--accent-coral, #f87171);
  border-color: var(--accent-coral-border, rgba(248, 113, 113, 0.42));
  background: var(--accent-coral-dim, rgba(239, 68, 68, 0.13));
}

.is-pending {
  color: var(--ink-muted, #8b949e);
}

.size-xs { padding: 0.14rem 0.34rem; font-size: 0.6rem; }
.size-sm { padding: 0.22rem 0.45rem; font-size: 0.65rem; }
.size-md { padding: 0.3rem 0.6rem; font-size: 0.72rem; }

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
