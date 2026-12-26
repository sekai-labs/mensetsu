<script setup lang="ts">
import { ref, computed } from 'vue'
import { useNavigation } from '~/composables/useNavigation'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'
import TopStudioHeader from '~/components/navigation/TopStudioHeader.vue'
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

    <div class="settings-column">
      <TopStudioHeader
        mode="settings"
        brand-to="/dashboard"
        back-to="/dashboard"
        :back-label="backLabel"
        :is-mobile-menu-open="isMobileMenuOpen"
        @toggle-mobile-menu="isMobileMenuOpen = !isMobileMenuOpen"
      />

      <nav class="subnav-bar" :aria-label="settingsTitle">
        <NuxtLink
          v-for="item in settingsGroups.flatMap((g) => g.items)"
          :key="item.id"
          :to="item.to"
          class="subnav-pill"
          :class="{ 'is-active': item.match ? item.match() : false }"
        >
          <component :is="item.icon" class="subnav-icon" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </NuxtLink>
      </nav>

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

.subnav-bar {
  max-width: 66rem;
  width: 100%;
  margin: 0.75rem auto 0;
  padding: 0 clamp(1rem, 3vw, 2rem);
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
}

.subnav-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.4rem 0.85rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.8rem;
  font-weight: 500;
  text-decoration: none;
}

.subnav-pill.is-active {
  background: var(--bg-active);
  border-color: var(--accent-teal-border);
  color: var(--brand-blue);
  font-weight: 600;
}

.subnav-icon {
  width: 0.85rem;
  height: 0.85rem;
}

.settings-main {
  flex: 1;
  width: 100%;
  max-width: 66rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}
</style>
