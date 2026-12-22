<script setup lang="ts">
import { computed } from 'vue'
interface Props {
  tier: 'FACT' | 'INFERENCE' | 'CANDIDATE' | 'GAP' | string
  size?: 'xs' | 'sm'
}

const props = withDefaults(defineProps<Props>(), {
  size: 'xs',
})

/**
 * Tone class for the evidence tier (FACT, INFERENCE, CANDIDATE, GAP), matched
 * case-insensitively; unknown or missing tiers use the default style.
 */
const style = computed(() => {
  switch (props.tier?.toUpperCase()) {
    case 'FACT':
      return 'is-fact'
    case 'INFERENCE':
      return 'is-inference'
    case 'CANDIDATE':
      return 'is-candidate'
    case 'GAP':
      return 'is-gap'
    default:
      return 'is-default'
  }
})
</script>

<template>
  <span
    class="evidence-badge"
    :class="[style, size === 'sm' ? 'size-sm' : 'size-xs']"
  >
    [{{ tier }}]
  </span>
</template>

<style scoped>
.evidence-badge {
  display: inline-flex;
  align-items: center;
  border-radius: 2px;
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  border: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
  user-select: none;
}

.size-xs { padding: 0.1rem 0.28rem; font-size: 0.6rem; }
.size-sm { padding: 0.14rem 0.38rem; font-size: 0.68rem; }

.is-fact {
  color: var(--accent-teal, #2dd4bf);
  border-color: var(--accent-teal-border, rgba(45, 212, 191, 0.38));
  background: var(--accent-teal-dim, rgba(45, 212, 191, 0.12));
}

.is-inference {
  color: var(--accent-blue, #60a5fa);
  border-color: var(--accent-blue-border, rgba(96, 165, 250, 0.38));
  background: var(--accent-blue-dim, rgba(96, 165, 250, 0.12));
}

.is-candidate {
  color: var(--accent-amber, #fbbf24);
  border-color: var(--accent-amber-border, rgba(251, 191, 36, 0.4));
  background: var(--accent-amber-dim, rgba(245, 158, 11, 0.12));
}

.is-gap {
  color: var(--accent-coral, #f87171);
  border-color: var(--accent-coral-border, rgba(248, 113, 113, 0.42));
  background: var(--accent-coral-dim, rgba(239, 68, 68, 0.13));
}

.is-default {
  color: var(--ink-muted, #8b949e);
}
</style>
