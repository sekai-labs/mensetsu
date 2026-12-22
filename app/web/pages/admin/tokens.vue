<script setup lang="ts">
import TokenUsageView from '~/components/usage/TokenUsageView.vue'

definePageMeta({
  layout: 'admin',
})
</script>

<template>
  <div class="admin-tokens-page">
    <header class="page-head">
      <div>
        <h1>Token management</h1>
        <p class="page-subtitle">Organization-wide LLM token consumption, daily trends, and per-user breakdown.</p>
      </div>
    </header>

    <div class="tokens-panel">
      <TokenUsageView />
    </div>
  </div>
</template>

<style scoped>
.admin-tokens-page {
  display: grid;
  gap: 1.25rem;
}

.page-head {
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.page-head h1 {
  margin: 0;
  font-size: 1.5rem;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.page-subtitle {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.tokens-panel {
  padding: 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
</style>
