<script setup lang="ts">
import { ref, computed } from 'vue'
import { useNavigation } from '~/composables/useNavigation'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'
import SidebarShell from '~/components/navigation/SidebarShell.vue'
import AppHeader from '~/components/navigation/AppHeader.vue'
import MobileNavigationDrawer from '~/components/navigation/MobileNavigationDrawer.vue'

useWorkspaceTheme()
const { t, te } = useI18n()
const { settingsGroups } = useNavigation()
const isMobileMenuOpen = ref(false)

const tr = (key: string, fallback: string) => (te(key) ? t(key) : fallback)
const settingsTitle = computed(() => tr('navigation.items.settings', 'User Settings'))
const backLabel = computed(() => tr('navigation.backToWorkspace', 'Back to workspace'))
const skipLabel = computed(() => tr('common.skipToContent', 'Skip to main content'))
</script>

<template>
  <div class="settings-shell">
    <a class="skip-link" href="#main-content">{{ skipLabel }}</a>

    <div class="shell-rail">
      <SidebarShell
        :groups="settingsGroups"
        back-to="/dashboard"
        :back-label="backLabel"
        :aria-label="settingsTitle"
      >
        <template #header>
          <NuxtLink to="/settings" class="shell-brand">
            <img src="/logo.svg" alt="" width="24" height="24" class="shell-logo" />
            <div class="shell-brand-text">
              <span class="shell-word">Mensetsu</span>
              <span class="shell-sub">{{ settingsTitle }}</span>
            </div>
          </NuxtLink>
        </template>
      </SidebarShell>
    </div>

    <div class="settings-column">
      <AppHeader
        :title="settingsTitle"
        brand-to="/settings"
        back-to="/dashboard"
        :back-label="tr('dashboard.shortcuts.workspaces', 'Workspace')"
        :is-mobile-menu-open="isMobileMenuOpen"
        @toggle-mobile-menu="isMobileMenuOpen = !isMobileMenuOpen"
      />

      <MobileNavigationDrawer
        :is-open="isMobileMenuOpen"
        :groups="settingsGroups"
        :title="settingsTitle"
        back-to="/dashboard"
        :back-label="backLabel"
        @close="isMobileMenuOpen = false"
      />

      <main id="main-content" class="settings-main">
        <slot />
      </main>
    </div>
  </div>
</template>

<style scoped>
.settings-shell {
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

.skip-link {
  position: fixed;
  left: 0.75rem;
  top: 0.75rem;
  z-index: 80;
  padding: 0.55rem 0.9rem;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.84rem;
  font-weight: 600;
  text-decoration: none;
  transform: translateY(-180%);
}

.skip-link:focus {
  transform: translateY(0);
}

.shell-brand {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  text-decoration: none;
  color: inherit;
}

.shell-logo {
  border-radius: 0.4rem;
  flex: none;
}

.shell-brand-text {
  display: grid;
  line-height: 1.15;
}

.shell-word {
  font-size: 0.9rem;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.shell-sub {
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--brand-blue);
}

.settings-column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.settings-main {
  flex: 1;
  width: 100%;
  max-width: 66rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}
</style>
