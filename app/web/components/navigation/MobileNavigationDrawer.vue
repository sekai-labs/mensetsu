<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useEventListener } from '@vueuse/core'
import {
  X,
  LayoutGrid,
  Briefcase,
  FileText,
  Send,
  Workflow,
  User,
  Coins,
  Settings,
  Shield,
  LogOut,
  Sun,
  Monitor,
  Moon,
} from 'lucide-vue-next'
import { WORKSPACE_NAV_SECTIONS } from './types'
import type { NavGroup } from '~/composables/useNavigation'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useWorkspaceTheme, type WorkspaceTheme } from '~/composables/useWorkspaceTheme'
import { getUserInitials } from '~/utils/user-initials'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import WorkspaceSwitcher from './WorkspaceSwitcher.vue'
import LocaleSwitcher from './LocaleSwitcher.vue'

interface Props {
  isOpen: boolean
  workspaceId?: string
  workspace?: WorkspaceResponse | null
  status?: string
  groups?: NavGroup[] | null
  backTo?: string
  backLabel?: string
  title?: string
}

const props = withDefaults(defineProps<Props>(), {
  isOpen: false,
  workspaceId: '',
  workspace: null,
  status: 'ready',
  groups: null,
  backTo: '',
  backLabel: '',
  title: 'Mensetsu',
})

const emit = defineEmits<{
  (e: 'close'): void
}>()

const route = useRoute()
const router = useRouter()
const { user, logout, isAuthenticated } = useAuthService()
const { theme, setTheme } = useWorkspaceTheme()
const panelRef = ref<HTMLElement | null>(null)
const closeButtonRef = ref<HTMLButtonElement | null>(null)
let previousFocus: HTMLElement | null = null

const hasWorkspaceContext = computed(() => Boolean(props.workspaceId))
const userInitials = computed(() => getUserInitials(user.value?.name, user.value?.email))

const themeOptions: Array<{ value: WorkspaceTheme; label: string; icon: typeof Sun }> = [
  { value: 'light', label: 'Light theme', icon: Sun },
  { value: 'system', label: 'System theme', icon: Monitor },
  { value: 'dark', label: 'Dark theme', icon: Moon },
]

const primaryLinks = [
  { to: '/dashboard', labelKey: 'navigation.items.overview', fallback: 'Overview', icon: LayoutGrid },
  { to: '/interviews', labelKey: 'dashboard.shortcuts.workspaces', fallback: 'Workspaces', icon: Briefcase },
  { to: '/workflows', labelKey: 'navigation.workflows', fallback: 'Workflows', icon: Workflow },
  { to: '/cvs', labelKey: 'navigation.items.cvLibrary', fallback: 'CV Library', icon: FileText },
  { to: '/applications', labelKey: 'dashboard.shortcuts.applications', fallback: 'Applications', icon: Send },
] as const

watch(
  () => route.path,
  () => {
    if (props.isOpen) emit('close')
  }
)

watch(
  () => props.isOpen,
  (open) => {
    if (typeof document === 'undefined') return
    if (open) {
      previousFocus = document.activeElement as HTMLElement | null
      document.body.style.overflow = 'hidden'
      closeButtonRef.value?.focus()
    } else {
      document.body.style.overflow = ''
      previousFocus?.focus()
      previousFocus = null
    }
  },
  { flush: 'post' }
)

onBeforeUnmount(() => {
  if (typeof document !== 'undefined') document.body.style.overflow = ''
})

useEventListener('keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape' && props.isOpen) {
    emit('close')
    return
  }
  if (e.key !== 'Tab' || !props.isOpen || !panelRef.value) return
  const focusable = panelRef.value.querySelectorAll<HTMLElement>(
    'a[href], button:not([disabled]), input, [tabindex]:not([tabindex="-1"])'
  )
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault()
    first.focus()
  }
})

const { t, te } = useI18n()

const isRouteActive = (subPath: string) => {
  const current = route.path
  const target = `/interviews/${encodeURIComponent(props.workspaceId)}/${subPath}`
  return current === target || current.startsWith(`${target}/`)
}

const isTopLinkActive = (to: string) => {
  if (to === '/settings?tab=usage') return route.path === '/settings' && route.query.tab === 'usage'
  if (to === '/settings') return route.path === '/settings' && route.query.tab !== 'usage'
  return route.path === to || route.path.startsWith(`${to}/`)
}

const itemKeyOrFallback = (key?: string, fallback?: string) => {
  if (!key) return fallback || ''
  return te(key) ? t(key) : (fallback || key)
}

const handleLogout = async () => {
  emit('close')
  await logout()
  await router.push('/login')
}
</script>

<template>
  <Teleport to="body">
    <div v-if="isOpen" class="drawer-root" role="dialog" aria-modal="true" aria-label="Navigation Drawer">
      <div class="drawer-scrim" aria-hidden="true" @click="emit('close')" />

      <div ref="panelRef" class="drawer-panel">
        <div class="drawer-head">
          <NuxtLink to="/dashboard" class="drawer-brand" @click="emit('close')">
            <img src="/logo.svg" alt="" width="24" height="24" class="drawer-logo" />
            <span>{{ title }}</span>
          </NuxtLink>

          <button
            ref="closeButtonRef"
            type="button"
            class="drawer-close"
            aria-label="Close navigation drawer"
            @click="emit('close')"
          >
            <X class="drawer-icon" aria-hidden="true" />
          </button>
        </div>

        <div v-if="hasWorkspaceContext && workspace && !groups" class="drawer-workspace">
          <WorkspaceSwitcher
            :current-workspace-id="workspaceId"
            :current-workspace="workspace"
            class="mb-2"
          />
          <div class="drawer-workspace-top">
            <span class="drawer-label">{{ $t('navigation.targetRole') }}</span>
            <StatusBadge :status="status" size="xs" :show-dot="true" />
          </div>
          <div class="drawer-company">{{ workspace.company_name }}</div>
          <div class="drawer-role">{{ workspace.role_title }}</div>
        </div>

        <div class="drawer-body">
          <template v-if="groups && groups.length">
            <div v-for="group in groups" :key="group.id" class="drawer-section">
              <div v-if="group.title" class="drawer-heading">{{ group.title }}</div>
              <nav class="drawer-items" :aria-label="group.title || 'Navigation'">
                <NuxtLink
                  v-for="item in group.items"
                  :key="item.id"
                  :to="item.to"
                  class="drawer-item"
                  :class="{ 'is-active': item.match ? item.match() : false }"
                  :aria-current="item.match && item.match() ? 'page' : undefined"
                  @click="emit('close')"
                >
                  <component :is="item.icon" class="drawer-item-icon" aria-hidden="true" />
                  <span class="drawer-item-label">{{ item.label }}</span>
                </NuxtLink>
              </nav>
            </div>

            <div v-if="backTo" class="drawer-section">
              <NuxtLink :to="backTo" class="drawer-item" @click="emit('close')">
                <span class="drawer-item-label">{{ backLabel || 'Back to workspace' }}</span>
              </NuxtLink>
            </div>
          </template>

          <template v-else>
          <div class="drawer-section">
            <div class="drawer-heading">Workspace</div>
            <nav class="drawer-items" aria-label="Main navigation">
              <NuxtLink
                v-for="link in primaryLinks"
                :key="link.to"
                :to="link.to"
                class="drawer-item"
                :class="{ 'is-active': isTopLinkActive(link.to) }"
                :aria-current="isTopLinkActive(link.to) ? 'page' : undefined"
                @click="emit('close')"
              >
                <component :is="link.icon" class="drawer-item-icon" aria-hidden="true" />
                <span class="drawer-item-label">{{ itemKeyOrFallback(link.labelKey, link.fallback) }}</span>
              </NuxtLink>
            </nav>
          </div>

          <template v-if="hasWorkspaceContext">
            <div v-for="section in WORKSPACE_NAV_SECTIONS" :key="section.title" class="drawer-section">
              <div class="drawer-heading">{{ itemKeyOrFallback(section.titleKey, section.title) }}</div>

              <nav class="drawer-items" :aria-label="itemKeyOrFallback(section.titleKey, section.title)">
                <NuxtLink
                  v-for="item in section.items"
                  :key="item.id"
                  :to="`/interviews/${encodeURIComponent(workspaceId)}/${item.path}`"
                  class="drawer-item"
                  :class="{ 'is-active': isRouteActive(item.path) }"
                  :aria-current="isRouteActive(item.path) ? 'page' : undefined"
                  @click="emit('close')"
                >
                  <component :is="item.icon" class="drawer-item-icon" aria-hidden="true" />
                  <span class="drawer-item-label">{{ itemKeyOrFallback(item.nameKey, item.name) }}</span>
                </NuxtLink>
              </nav>
            </div>
          </template>

          <div class="drawer-section">
            <div class="drawer-heading">{{ itemKeyOrFallback('navigation.sections.settings', 'Preferences') }}</div>
            <nav class="drawer-items" aria-label="Settings and administration">
              <NuxtLink
                to="/settings"
                class="drawer-item"
                :class="{ 'is-active': isTopLinkActive('/settings') || isTopLinkActive('/profile') }"
                @click="emit('close')"
              >
                <Settings class="drawer-item-icon" aria-hidden="true" />
                <span class="drawer-item-label">{{ $t('navigation.items.settings') }}</span>
              </NuxtLink>
              <NuxtLink
                v-if="user?.role === 'admin'"
                to="/admin"
                class="drawer-item"
                :class="{ 'is-active': isTopLinkActive('/admin') }"
                @click="emit('close')"
              >
                <Shield class="drawer-item-icon" aria-hidden="true" />
                <span class="drawer-item-label">Admin dashboard</span>
              </NuxtLink>
            </nav>
          </div>
          </template>
        </div>

        <div class="drawer-footer">
          <div class="drawer-prefs">
            <div class="theme-pills" role="radiogroup" aria-label="Color theme">
              <button
                v-for="opt in themeOptions"
                :key="opt.value"
                type="button"
                role="radio"
                :aria-checked="theme === opt.value"
                :aria-label="opt.label"
                class="theme-pill"
                :class="{ 'is-active': theme === opt.value }"
                @click="setTheme(opt.value)"
              >
                <component :is="opt.icon" class="theme-icon" aria-hidden="true" />
              </button>
            </div>
            <LocaleSwitcher placement="top" />
          </div>

          <div v-if="isAuthenticated && user" class="drawer-user">
            <div class="drawer-user-info">
              <span class="user-initials" aria-hidden="true">{{ userInitials }}</span>
              <div class="user-meta">
                <span class="user-name">{{ user.name || 'Engineer' }}</span>
                <span class="user-email">{{ user.email }}</span>
              </div>
            </div>
            <button
              type="button"
              class="logout-btn"
              :aria-label="$t('navigation.signOut')"
              @click="handleLogout"
            >
              <LogOut class="drawer-item-icon" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.drawer-root {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.drawer-scrim {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(3px);
}

.drawer-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(calc(100vw - 2rem), 20rem);
  margin: 0.75rem;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-media);
  overflow: hidden;
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.drawer-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  color: var(--ink-primary);
  text-decoration: none;
  font-size: 0.95rem;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.drawer-logo {
  width: 1.5rem;
  height: 1.5rem;
  border-radius: 0.4rem;
  display: block;
}

.drawer-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.25rem;
  height: 2.25rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
}

.drawer-icon {
  width: 1rem;
  height: 1rem;
}

.drawer-workspace {
  margin: 0.75rem 0.75rem 0;
  padding: 0.75rem 0.85rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.drawer-workspace-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.drawer-label {
  font-size: 0.65rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.drawer-company {
  margin-top: 0.2rem;
  font-size: 0.88rem;
  font-weight: 700;
  color: var(--ink-primary);
}

.drawer-role {
  font-size: 0.76rem;
  color: var(--ink-muted);
}

.drawer-body {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 0.75rem;
  display: grid;
  gap: 1rem;
  align-content: start;
}

.drawer-section {
  display: grid;
  gap: 0.3rem;
}

.drawer-heading {
  padding: 0 0.55rem;
  font-size: 0.66rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-subtle);
}

.drawer-items {
  display: grid;
  gap: 0.15rem;
}

.drawer-item {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-sm);
  color: var(--ink-secondary);
  text-decoration: none;
  font-size: 0.84rem;
  font-weight: 500;
}

.drawer-item.is-active {
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-weight: 600;
}

.drawer-item-icon {
  width: 0.95rem;
  height: 0.95rem;
  flex: none;
}

.drawer-footer {
  padding: 0.75rem;
  border-top: 1px solid var(--border-hairline);
  display: grid;
  gap: 0.6rem;
  background: var(--bg-canvas);
}

.drawer-prefs {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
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
  width: 1.75rem;
  height: 1.75rem;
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

.drawer-user {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.4rem 0.5rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
}

.drawer-user-info {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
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
  font-size: 0.8rem;
  font-weight: 600;
}

.user-email {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.7rem;
  color: var(--ink-muted);
}

.logout-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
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
