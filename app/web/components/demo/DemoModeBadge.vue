<script setup lang="ts">
/**
 * Whether the app is running in demo mode, derived from the runtime-config
 * `public.demoMode` flag compared as the string `'true'`.
 */
const demoMode = computed(() => String(useRuntimeConfig().public.demoMode) === 'true')
</script>

<template>
  <div v-if="demoMode" class="demo-chip" role="note" aria-label="Sample data">
    <span class="demo-dot" aria-hidden="true" />
    <span>Sample data</span>
  </div>
</template>

<style scoped>
.demo-chip {
  position: fixed;
  right: 1rem;
  bottom: 1rem;
  z-index: 90;
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.35rem 0.6rem;
  border: 1px solid var(--accent-amber-border);
  border-radius: var(--radius-sm, 3px);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  font: 500 0.6875rem/1 var(--font-sans, system-ui, sans-serif);
  pointer-events: none;
  user-select: none;
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.06);
}

.demo-dot {
  width: 5px;
  height: 5px;
  border-radius: 999px;
  background: currentColor;
}
</style>
