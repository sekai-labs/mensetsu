<script setup lang="ts">
import AppHeader from '~/components/navigation/AppHeader.vue'
</script>

<template>
  <div class="wb-shell">
    <a class="skip-link" href="#main-content">{{ $t('common.skipToContent') }}</a>

    <AppHeader />

    <main id="main-content" class="default-main">
      <slot />
    </main>

    <footer class="wb-footer">
      {{ $t('auth.workspaceFooter') }}
    </footer>
  </div>
</template>

<style scoped>
.skip-link {
  position: absolute;
  left: 1rem;
  top: -3rem;
  z-index: 80;
  padding: 0.5rem 0.85rem;
  border-radius: 3px;
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.8rem;
  font-weight: 650;
  text-decoration: none;
  transition: top 150ms ease;
}

.skip-link:focus {
  top: 0.75rem;
}

.default-main {
  flex: 1;
  width: 100%;
  max-width: 82rem;
  margin: 0 auto;
  padding: clamp(1rem, 2vw, 1.75rem);
}

.wb-footer {
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  padding: 0.9rem 1.25rem;
  text-align: center;
  color: var(--ink-muted);
  font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.03em;
}
</style>
