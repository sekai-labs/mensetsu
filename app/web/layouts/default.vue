<script setup lang="ts">
import { ref } from 'vue'
import AppHeader from '~/components/navigation/AppHeader.vue'
import AppSidebar from '~/components/navigation/AppSidebar.vue'
import MobileNavigationDrawer from '~/components/navigation/MobileNavigationDrawer.vue'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'

useWorkspaceTheme()
const isMobileMenuOpen = ref(false)
</script>

<template>
  <div class="wb-app-shell">
    <a class="skip-link" href="#main-content">{{ $t('common.skipToContent') }}</a>

    <div class="shell-rail">
      <AppSidebar />
    </div>

    <div class="shell-column">
      <AppHeader
        :is-mobile-menu-open="isMobileMenuOpen"
        @toggle-mobile-menu="isMobileMenuOpen = !isMobileMenuOpen"
      />

      <MobileNavigationDrawer
        :is-open="isMobileMenuOpen"
        @close="isMobileMenuOpen = false"
      />

      <main id="main-content" class="default-main">
        <slot />
      </main>

      <footer class="wb-footer">
        {{ $t('auth.workspaceFooter') }}
      </footer>
    </div>
  </div>
</template>

<style scoped>
.wb-app-shell {
  min-height: 100vh;
  display: flex;
  background: var(--bg-canvas);
  color: var(--ink-primary);
}

.shell-rail {
  display: none;
}

@media (min-width: 64rem) {
  .shell-rail {
    display: block;
    flex: none;
  }
}

.shell-column {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.skip-link {
  position: fixed;
  left: 0.75rem;
  top: 0.75rem;
  z-index: 80;
  padding: 0.6rem 1rem;
  border-radius: var(--radius-md);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.85rem;
  font-weight: 600;
  text-decoration: none;
  transform: translateY(-180%);
  transition: transform 150ms ease;
}

.skip-link:focus {
  transform: translateY(0);
}

.default-main {
  flex: 1;
  width: 100%;
  max-width: 78rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}

.wb-footer {
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  padding: 1rem 1.25rem;
  text-align: center;
  color: var(--ink-muted);
  font-size: 0.76rem;
}
</style>
