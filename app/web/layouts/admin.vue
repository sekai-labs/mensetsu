<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Shield, Menu, X } from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useNavigation } from '~/composables/useNavigation'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'
import SidebarShell from '~/components/navigation/SidebarShell.vue'

useWorkspaceTheme()
const router = useRouter()
const { user } = useAuthService()
const { adminGroups } = useNavigation()
const isMobileMenuOpen = ref(false)

if (user.value && user.value.role !== 'admin') {
  router.replace('/dashboard')
}
</script>

<template>
  <div class="admin-shell">
    <a class="skip-link" href="#main-content">Skip to main content</a>

    <div class="shell-rail">
      <SidebarShell
        :groups="adminGroups"
        back-to="/dashboard"
        back-label="Back to workspace"
        aria-label="Admin console navigation"
      >
        <template #header>
          <NuxtLink to="/admin" class="admin-brand">
            <span class="admin-badge-icon" aria-hidden="true">
              <Shield class="badge-svg" />
            </span>
            <div class="admin-brand-text">
              <span class="admin-word">Mensetsu</span>
              <span class="admin-kicker">Admin Console</span>
            </div>
          </NuxtLink>
        </template>
      </SidebarShell>
    </div>

    <div class="admin-column">
      <header class="admin-mobile-bar">
        <button
          type="button"
          class="mobile-menu-btn"
          :aria-expanded="isMobileMenuOpen"
          aria-label="Open admin navigation"
          @click="isMobileMenuOpen = !isMobileMenuOpen"
        >
          <Menu class="nav-icon" aria-hidden="true" />
        </button>
        <span class="mobile-title">Mensetsu Admin</span>
        <NuxtLink to="/dashboard" class="mobile-back">Workspace</NuxtLink>
      </header>

      <div v-if="isMobileMenuOpen" class="mobile-drawer" role="dialog" aria-modal="true" aria-label="Admin navigation">
        <div class="mobile-scrim" @click="isMobileMenuOpen = false" />
        <div class="mobile-panel">
          <div class="mobile-panel-head">
            <span class="mobile-title">Admin Console</span>
            <button type="button" class="mobile-menu-btn" aria-label="Close" @click="isMobileMenuOpen = false">
              <X class="nav-icon" aria-hidden="true" />
            </button>
          </div>
          <nav class="mobile-nav">
            <div v-for="group in adminGroups" :key="group.id" class="mobile-group">
              <NuxtLink
                v-for="item in group.items"
                :key="item.id"
                :to="item.to"
                class="mobile-link"
                :class="{ 'is-active': item.match ? item.match() : false }"
                @click="isMobileMenuOpen = false"
              >
                <component :is="item.icon" class="nav-icon" aria-hidden="true" />
                <span>{{ item.label }}</span>
              </NuxtLink>
            </div>
          </nav>
          <div class="mobile-footer">
            <NuxtLink to="/dashboard" class="mobile-back-btn" @click="isMobileMenuOpen = false">
              Back to workspace
            </NuxtLink>
          </div>
        </div>
      </div>

      <main id="main-content" class="admin-main">
        <slot />
      </main>
    </div>
  </div>
</template>

<style scoped>
.admin-shell {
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

.admin-brand {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  text-decoration: none;
  color: inherit;
}

.admin-badge-icon {
  display: grid;
  place-items: center;
  width: 1.85rem;
  height: 1.85rem;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  flex: none;
}

.badge-svg {
  width: 0.95rem;
  height: 0.95rem;
}

.admin-brand-text {
  display: grid;
  line-height: 1.15;
}

.admin-word {
  font-size: 0.9rem;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.admin-kicker {
  font-size: 0.66rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--brand-blue);
}

.admin-column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.admin-mobile-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  height: 3.5rem;
  padding: 0 1rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-panel);
}

@media (min-width: 64rem) {
  .admin-mobile-bar {
    display: none;
  }
}

.mobile-menu-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.2rem;
  height: 2.2rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
}

.nav-icon {
  width: 0.95rem;
  height: 0.95rem;
  flex: none;
}

.mobile-title {
  font-size: 0.92rem;
  font-weight: 700;
}

.mobile-back {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--brand-blue);
  text-decoration: none;
}

.mobile-drawer {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
}

.mobile-scrim {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
}

.mobile-panel {
  position: relative;
  width: min(82vw, 18rem);
  background: var(--bg-panel);
  border-right: 1px solid var(--border-strong);
  display: flex;
  flex-direction: column;
}

.mobile-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.mobile-nav {
  flex: 1;
  padding: 0.85rem;
  display: grid;
  gap: 0.25rem;
  align-content: start;
  overflow-y: auto;
}

.mobile-group {
  display: grid;
  gap: 0.2rem;
}

.mobile-link {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.48rem 0.65rem;
  border-radius: var(--radius-sm);
  color: var(--ink-secondary);
  text-decoration: none;
  font-size: 0.84rem;
  font-weight: 500;
}

.mobile-link.is-active {
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-weight: 600;
}

.mobile-footer {
  padding: 0.75rem;
  border-top: 1px solid var(--border-hairline);
}

.mobile-back-btn {
  display: block;
  text-align: center;
  padding: 0.5rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.82rem;
  font-weight: 600;
  text-decoration: none;
}

.admin-main {
  flex: 1;
  width: 100%;
  max-width: 78rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}
</style>
