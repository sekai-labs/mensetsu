<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { Shield } from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useNavigation } from '~/composables/useNavigation'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'
import SidebarShell from '~/components/navigation/SidebarShell.vue'
import AppHeader from '~/components/navigation/AppHeader.vue'
import MobileNavigationDrawer from '~/components/navigation/MobileNavigationDrawer.vue'

useWorkspaceTheme()
const router = useRouter()
const { t, te } = useI18n()
const { user } = useAuthService()
const { adminGroups } = useNavigation()
const isMobileMenuOpen = ref(false)

const tr = (key: string, fallback: string) => (te(key) ? t(key) : fallback)
const adminTitle = computed(() => tr('navigation.pipelineAdmin', 'Admin Console'))
const backLabel = computed(() => tr('navigation.backToWorkspace', 'Back to workspace'))
const skipLabel = computed(() => tr('common.skipToContent', 'Skip to main content'))

if (user.value && user.value.role !== 'admin') {
  router.replace('/dashboard')
}
</script>

<template>
  <div class="admin-shell">
    <a class="skip-link" href="#main-content">{{ skipLabel }}</a>

    <div class="shell-rail">
      <SidebarShell
        :groups="adminGroups"
        back-to="/dashboard"
        :back-label="backLabel"
        :aria-label="adminTitle"
      >
        <template #header>
          <NuxtLink to="/admin" class="admin-brand">
            <span class="admin-badge-icon" aria-hidden="true">
              <Shield class="badge-svg" />
            </span>
            <div class="admin-brand-text">
              <span class="admin-word">Mensetsu</span>
              <span class="admin-sub">{{ adminTitle }}</span>
            </div>
          </NuxtLink>
        </template>
      </SidebarShell>
    </div>

    <div class="admin-column">
      <AppHeader
        :title="adminTitle"
        brand-to="/admin"
        back-to="/dashboard"
        :back-label="tr('dashboard.shortcuts.workspaces', 'Workspace')"
        :is-mobile-menu-open="isMobileMenuOpen"
        @toggle-mobile-menu="isMobileMenuOpen = !isMobileMenuOpen"
      />

      <MobileNavigationDrawer
        :is-open="isMobileMenuOpen"
        :groups="adminGroups"
        :title="adminTitle"
        back-to="/dashboard"
        :back-label="backLabel"
        @close="isMobileMenuOpen = false"
      />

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

.admin-sub {
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--brand-blue);
}

.admin-column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.admin-main {
  flex: 1;
  width: 100%;
  max-width: 78rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}
</style>
