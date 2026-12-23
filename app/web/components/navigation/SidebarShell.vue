<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChevronDown,
  PanelLeftClose,
  PanelLeftOpen,
  ArrowLeft,
  LogOut,
  Sun,
  Monitor,
  Moon,
} from 'lucide-vue-next'
import type { NavGroup } from '~/composables/useNavigation'
import { useNavigation } from '~/composables/useNavigation'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useWorkspaceTheme, type WorkspaceTheme } from '~/composables/useWorkspaceTheme'
import { getUserInitials } from '~/utils/user-initials'
import LocaleSwitcher from './LocaleSwitcher.vue'

interface Props {
  groups: NavGroup[]
  backTo?: string
  backLabel?: string
  ariaLabel?: string
}

withDefaults(defineProps<Props>(), {
  backTo: '',
  backLabel: 'Back to workspace',
  ariaLabel: 'Primary navigation',
})

const router = useRouter()
const { t, te } = useI18n()
const { user, logout, isAuthenticated } = useAuthService()
const { theme, setTheme } = useWorkspaceTheme()
const { isSidebarCollapsed, toggleSidebar, isGroupExpanded, toggleGroup } = useNavigation()

const labelOrFallback = (key: string, fallback: string) => (te(key) ? t(key) : fallback)

const themeOptions = computed<Array<{ value: WorkspaceTheme; label: string; icon: typeof Sun }>>(() => [
  { value: 'light', label: labelOrFallback('navigation.themeLight', 'Light theme'), icon: Sun },
  { value: 'system', label: labelOrFallback('navigation.themeSystem', 'System theme'), icon: Monitor },
  { value: 'dark', label: labelOrFallback('navigation.themeDark', 'Dark theme'), icon: Moon },
])

const userInitials = computed(() => getUserInitials(user.value?.name, user.value?.email))

const handleLogout = async () => {
  await logout()
  await router.push('/login')
}
</script>

<template>
  <aside
    class="sidebar-shell"
    :class="{ 'is-collapsed': isSidebarCollapsed }"
    :aria-label="ariaLabel"
  >
    <div class="sidebar-top">
      <div v-show="!isSidebarCollapsed" class="sidebar-header-slot">
        <slot name="header" />
      </div>

      <button
        type="button"
        class="collapse-btn"
        :aria-label="isSidebarCollapsed ? labelOrFallback('navigation.expandSidebar', 'Expand sidebar') : labelOrFallback('navigation.collapseSidebar', 'Collapse sidebar')"
        :title="isSidebarCollapsed ? labelOrFallback('navigation.expandSidebar', 'Expand sidebar') : labelOrFallback('navigation.collapseSidebar', 'Collapse sidebar')"
        @click="toggleSidebar"
      >
        <PanelLeftOpen v-if="isSidebarCollapsed" class="nav-icon" aria-hidden="true" />
        <PanelLeftClose v-else class="nav-icon" aria-hidden="true" />
      </button>
    </div>

    <div v-if="$slots.context && !isSidebarCollapsed" class="sidebar-context">
      <slot name="context" />
    </div>

    <div class="sidebar-scroll">
      <div v-for="group in groups" :key="group.id" class="nav-group-block">
        <button
          v-if="group.title && !isSidebarCollapsed"
          type="button"
          class="group-toggle"
          :aria-expanded="isGroupExpanded(group.id)"
          @click="group.collapsible ? toggleGroup(group.id) : undefined"
        >
          <span>{{ group.title }}</span>
          <ChevronDown
            v-if="group.collapsible"
            class="group-caret"
            :class="{ 'is-collapsed': !isGroupExpanded(group.id) }"
            aria-hidden="true"
          />
        </button>

        <nav
          v-show="isSidebarCollapsed || isGroupExpanded(group.id)"
          class="nav-items"
          :aria-label="group.title || 'Navigation group'"
        >
          <NuxtLink
            v-for="item in group.items"
            :key="item.id"
            :to="item.to"
            class="nav-link"
            :class="{ 'is-active': item.match ? item.match() : false }"
            :aria-current="item.match && item.match() ? 'page' : undefined"
            :title="isSidebarCollapsed ? item.label : undefined"
          >
            <component :is="item.icon" class="nav-icon" aria-hidden="true" />
            <span v-show="!isSidebarCollapsed" class="nav-label">{{ item.label }}</span>
            <span v-if="item.badge && !isSidebarCollapsed" class="nav-badge">{{ item.badge }}</span>
          </NuxtLink>
        </nav>
      </div>

      <slot name="extra" />
    </div>

    <div class="sidebar-footer">
      <NuxtLink
        v-if="backTo"
        :to="backTo"
        class="back-workspace-btn"
        :title="isSidebarCollapsed ? backLabel : undefined"
      >
        <ArrowLeft class="nav-icon" aria-hidden="true" />
        <span v-show="!isSidebarCollapsed">{{ backLabel }}</span>
      </NuxtLink>

      <div v-show="!isSidebarCollapsed" class="sidebar-prefs">
        <div class="theme-pills" role="radiogroup" aria-label="Color theme">
          <button
            v-for="opt in themeOptions"
            :key="opt.value"
            type="button"
            role="radio"
            :aria-checked="theme === opt.value"
            :aria-label="opt.label"
            :title="opt.label"
            class="theme-pill"
            :class="{ 'is-active': theme === opt.value }"
            @click="setTheme(opt.value)"
          >
            <component :is="opt.icon" class="theme-icon" aria-hidden="true" />
          </button>
        </div>
        <LocaleSwitcher placement="top" />
      </div>

      <div v-if="isAuthenticated && user" class="sidebar-user">
        <NuxtLink
          to="/profile"
          class="sidebar-user-info"
          :title="isSidebarCollapsed ? (user.name || user.email) : undefined"
        >
          <span class="user-initials" aria-hidden="true">{{ userInitials }}</span>
          <div v-show="!isSidebarCollapsed" class="user-meta">
            <span class="user-name">{{ user.name || 'Engineer' }}</span>
            <span class="user-email">{{ user.email }}</span>
          </div>
        </NuxtLink>
        <button
          v-show="!isSidebarCollapsed"
          type="button"
          class="logout-btn"
          :aria-label="labelOrFallback('navigation.signOut', 'Sign out')"
          :title="labelOrFallback('navigation.signOut', 'Sign out')"
          @click="handleLogout"
        >
          <LogOut class="nav-icon" aria-hidden="true" />
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar-shell {
  position: sticky;
  top: 0;
  height: 100vh;
  width: 15.5rem;
  flex: none;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-primary);
}

.sidebar-shell.is-collapsed {
  width: 4.25rem;
}

.sidebar-top {
  height: 3.35rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  padding: 0 0.75rem 0 0.9rem;
  border-bottom: 1px solid var(--border-hairline);
  flex: none;
}

.sidebar-shell.is-collapsed .sidebar-top {
  justify-content: center;
  padding: 0 0.5rem;
}

.sidebar-header-slot {
  min-width: 0;
  flex: 1;
}

.collapse-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.85rem;
  height: 1.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  cursor: pointer;
  flex: none;
  transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
}

.collapse-btn:hover {
  background: var(--bg-elevated);
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.sidebar-context {
  padding: 0.65rem 0.75rem;
  border-bottom: 1px solid var(--border-hairline);
  flex: none;
}

.sidebar-scroll {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 0.65rem 0.65rem 0.85rem;
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
}

.nav-group-block {
  display: grid;
  gap: 0.25rem;
}

.group-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  width: 100%;
  padding: 0.2rem 0.55rem;
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  cursor: pointer;
  text-align: left;
}

.group-toggle:hover {
  color: var(--ink-primary);
}

.group-caret {
  width: 0.8rem;
  height: 0.8rem;
  transition: transform 150ms ease;
}

.group-caret.is-collapsed {
  transform: rotate(-90deg);
}

.nav-items {
  display: grid;
  gap: 0.15rem;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.46rem 0.6rem;
  border-radius: var(--radius-sm);
  color: var(--ink-secondary);
  text-decoration: none;
  font-size: 0.835rem;
  font-weight: 500;
  transition: background-color 140ms ease, color 140ms ease;
}

.sidebar-shell.is-collapsed .nav-link {
  justify-content: center;
  padding: 0.5rem;
}

.nav-link:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.nav-link.is-active {
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-weight: 600;
}

.nav-link.is-active .nav-icon {
  color: var(--brand-blue);
}

.nav-icon {
  width: 0.95rem;
  height: 0.95rem;
  flex: none;
}

.nav-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-badge {
  margin-left: auto;
  padding: 0.08rem 0.4rem;
  border-radius: var(--radius-pill);
  background: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font-size: 0.68rem;
  font-weight: 600;
}

.sidebar-footer {
  padding: 0.6rem 0.65rem 0.7rem;
  border-top: 1px solid var(--border-hairline);
  display: grid;
  gap: 0.5rem;
  flex: none;
}

.back-workspace-btn {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.44rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  text-decoration: none;
  font-size: 0.8rem;
  font-weight: 600;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
}

.sidebar-shell.is-collapsed .back-workspace-btn {
  justify-content: center;
  padding: 0.45rem;
}

.back-workspace-btn:hover {
  background: var(--bg-elevated);
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.sidebar-prefs {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
}

.theme-pills {
  display: inline-flex;
  align-items: center;
  gap: 0.1rem;
  padding: 0.15rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
}

.theme-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.65rem;
  height: 1.65rem;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}

.theme-pill.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
  box-shadow: var(--shadow-low);
}

.theme-icon {
  width: 0.85rem;
  height: 0.85rem;
}

.sidebar-user {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  padding: 0.35rem 0.4rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.sidebar-shell.is-collapsed .sidebar-user {
  justify-content: center;
  padding: 0.25rem;
}

.sidebar-user-info {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
  flex: 1;
  text-decoration: none;
  color: inherit;
}

.sidebar-shell.is-collapsed .sidebar-user-info {
  justify-content: center;
  flex: none;
}

.user-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  flex: none;
  border-radius: var(--radius-sm);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-size: 0.7rem;
  font-weight: 700;
}

.user-meta {
  display: grid;
  min-width: 0;
}

.user-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.78rem;
  font-weight: 600;
}

.user-email {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.68rem;
  color: var(--ink-muted);
}

.logout-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  flex: none;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}

.logout-btn:hover {
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}
</style>
