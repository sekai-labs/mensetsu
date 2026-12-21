<script setup lang="ts">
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
  left: 0.85rem;
  bottom: 0.85rem;
  z-index: 45;
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.35rem 0.75rem;
  border: 1px solid var(--accent-amber-border);
  border-radius: var(--radius-pill);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  font: 600 0.72rem/1 var(--font-sans);
  pointer-events: none;
  user-select: none;
  box-shadow: var(--shadow-low);
}

.demo-dot {
  width: 6px;
  height: 6px;
  border-radius: 999px;
  background: currentColor;
}
</style>
