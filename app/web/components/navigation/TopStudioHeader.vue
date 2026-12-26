<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { onClickOutside, useWindowScroll } from '@vueuse/core'
import {
  ArrowLeft,
  ChevronDown,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Plus,
  Settings,
  Shield,
  Sun,
  User,
} from 'lucide-vue-next'
import { useNavigation } from '~/composables/useNavigation'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useWorkspaceTheme, type WorkspaceTheme } from '~/composables/useWorkspaceTheme'
import { getUserInitials } from '~/utils/user-initials'
import LocaleSwitcher from './LocaleSwitcher.vue'

interface Props {
  isMobileMenuOpen?: boolean
  brandTo?: string
  backTo?: string
  backLabel?: string
  mode?: 'app' | 'workspace' | 'admin' | 'settings'
}

const props = withDefaults(defineProps<Props>(), {
  isMobileMenuOpen: false,
  brandTo: '/dashboard',
  backTo: '',
  backLabel: '',
  mode: 'app',
})

const emit = defineEmits<{
  (e: 'toggle-mobile-menu'): void
}>()

const router = useRouter()
const { t, te } = useI18n()
const { y } = useWindowScroll()
const { workspaceMainGroup } = useNavigation()
const { user, logout, isAuthenticated } = useAuthService()
const { theme, setTheme } = useWorkspaceTheme()

const isMenuOpen = ref(false)
const menuRef = ref<HTMLElement | null>(null)
onClickOutside(menuRef, () => {
  isMenuOpen.value = false
})

const isScrolled = computed(() => y.value > 18)
const tr = (key: string, fallback: string) => (te(key) ? t(key) : fallback)

const themeOptions = computed<Array<{ value: WorkspaceTheme; label: string; icon: typeof Sun }>>(() => [
  { value: 'light', label: tr('navigation.themeLight', 'Light'), icon: Sun },
  { value: 'system', label: tr('navigation.themeSystem', 'System'), icon: Monitor },
  { value: 'dark', label: tr('navigation.themeDark', 'Dark'), icon: Moon },
])

const userInitials = computed(() => getUserInitials(user.value?.name, user.value?.email))

const handleLogout = async () => {
  isMenuOpen.value = false
  await logout()
  await router.push('/login')
}
</script>

<template>
  <header
    data-testid="app-header"
    class="studio-header"
    :class="{ 'is-scrolled': isScrolled }"
  >
    <div class="studio-header-inner">
      <div class="header-left">
        <button
          type="button"
          class="mobile-menu-btn"
          :aria-expanded="isMobileMenuOpen"
          aria-label="Open navigation"
          @click="emit('toggle-mobile-menu')"
        >
          <Menu class="icon-sm" aria-hidden="true" />
        </button>

        <NuxtLink :to="brandTo" class="studio-brand" aria-label="Mensetsu">
          <img src="/logo.svg" alt="" width="26" height="26" class="brand-logo" />
          <span class="brand-word">Mensetsu</span>
        </NuxtLink>

        <nav class="primary-nav" aria-label="Main navigation">
          <NuxtLink
            v-for="item in workspaceMainGroup.items"
            :key="item.id"
            :to="item.to"
            class="primary-nav-link"
            :class="{ 'is-active': item.match ? item.match() : false }"
          >
            {{ item.label }}
          </NuxtLink>
          <NuxtLink
            v-if="user?.role === 'admin'"
            to="/admin"
            class="primary-nav-link"
            :class="{ 'is-active': mode === 'admin' }"
          >
            {{ tr('navigation.pipelineAdmin', 'Admin') }}
          </NuxtLink>
        </nav>
      </div>

      <div class="header-right">
        <NuxtLink v-if="backTo" :to="backTo" class="back-pill">
          <ArrowLeft class="icon-xs" aria-hidden="true" />
          <span>{{ backLabel || tr('navigation.backToWorkspace', 'Workspace') }}</span>
        </NuxtLink>

        <NuxtLink to="/interviews/new" class="new-ws-cta">
          <Plus class="icon-xs" aria-hidden="true" />
          <span>{{ tr('navigation.new', 'New') }}</span>
        </NuxtLink>

        <div ref="menuRef" class="account-menu-wrap">
          <button
            type="button"
            class="account-trigger"
            :aria-expanded="isMenuOpen"
            aria-haspopup="menu"
            aria-label="Account and preferences"
            @click="isMenuOpen = !isMenuOpen"
          >
            <span class="avatar-chip" aria-hidden="true">{{ userInitials }}</span>
            <ChevronDown class="icon-xs chevron" aria-hidden="true" />
          </button>

          <div v-if="isMenuOpen" class="account-popover" role="menu">
            <div v-if="user" class="popover-user">
              <strong>{{ user.name || user.email || 'Engineer' }}</strong>
              <span v-if="user.email">{{ user.email }}</span>
            </div>

            <div class="popover-section">
              <span class="popover-label">Appearance</span>
              <div class="theme-segment" role="group" aria-label="Appearance">
                <button
                  v-for="opt in themeOptions"
                  :key="opt.value"
                  type="button"
                  class="theme-opt"
                  :class="{ 'is-active': theme === opt.value }"
                  :aria-pressed="theme === opt.value"
                  @click="setTheme(opt.value)"
                >
                  <component :is="opt.icon" class="icon-xs" aria-hidden="true" />
                  <span>{{ opt.label }}</span>
                </button>
              </div>
            </div>

            <div class="popover-section popover-row">
              <span class="popover-label">Language</span>
              <LocaleSwitcher />
            </div>

            <div class="popover-links">
              <NuxtLink to="/profile" class="popover-link" role="menuitem" @click="isMenuOpen = false">
                <User class="icon-sm" aria-hidden="true" />
                <span>{{ tr('navigation.items.profile', 'Profile') }}</span>
              </NuxtLink>
              <NuxtLink to="/settings" class="popover-link" role="menuitem" @click="isMenuOpen = false">
                <Settings class="icon-sm" aria-hidden="true" />
                <span>{{ tr('navigation.items.settings', 'Settings') }}</span>
              </NuxtLink>
              <NuxtLink
                v-if="user?.role === 'admin'"
                to="/admin"
                class="popover-link"
                role="menuitem"
                @click="isMenuOpen = false"
              >
                <Shield class="icon-sm" aria-hidden="true" />
                <span>{{ tr('navigation.pipelineAdmin', 'Admin Console') }}</span>
              </NuxtLink>
              <button
                v-if="isAuthenticated"
                type="button"
                class="popover-link is-danger"
                role="menuitem"
                @click="handleLogout"
              >
                <LogOut class="icon-sm" aria-hidden="true" />
                <span>{{ tr('auth.logout', 'Sign out') }}</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </header>
</template>

<style scoped>
.studio-header {
  position: sticky;
  top: 0;
  z-index: 45;
  padding: 0.75rem clamp(1rem, 3vw, 2rem) 0;
  pointer-events: none;
}

.studio-header-inner {
  pointer-events: auto;
  max-width: 78rem;
  margin: 0 auto;
  height: 3.5rem;
  padding: 0 0.85rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  border-radius: var(--radius-pill);
  border: 1px solid transparent;
  background: transparent;
  transition: background-color 180ms var(--ease-smooth), border-color 180ms var(--ease-smooth), box-shadow 180ms var(--ease-smooth);
}

.studio-header.is-scrolled .studio-header-inner {
  background: color-mix(in srgb, var(--bg-panel) 92%, transparent);
  border-color: var(--border-hairline);
  box-shadow: var(--shadow-low);
  backdrop-filter: blur(12px);
}

.header-left,
.header-right {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  min-width: 0;
}

.mobile-menu-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.2rem;
  height: 2.2rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  cursor: pointer;
}

@media (min-width: 64rem) {
  .mobile-menu-btn {
    display: none;
  }
}

.studio-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  text-decoration: none;
  color: var(--ink-primary);
  flex: none;
}

.brand-logo {
  border-radius: 0.45rem;
}

.brand-word {
  font-size: 1rem;
  font-weight: 750;
  letter-spacing: -0.03em;
}

.primary-nav {
  display: none;
  align-items: center;
  gap: 0.2rem;
  margin-left: 0.75rem;
}

@media (min-width: 64rem) {
  .primary-nav {
    display: flex;
  }
}

.primary-nav-link {
  padding: 0.42rem 0.78rem;
  border-radius: var(--radius-pill);
  color: var(--ink-secondary);
  text-decoration: none;
  font-size: 0.84rem;
  font-weight: 500;
  white-space: nowrap;
  transition: background-color 140ms ease, color 140ms ease;
}

.primary-nav-link:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.primary-nav-link.is-active {
  background: var(--bg-active);
  color: var(--brand-blue);
  font-weight: 600;
}

.back-pill {
  display: none;
  align-items: center;
  gap: 0.35rem;
  padding: 0.38rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: none;
}

@media (min-width: 48rem) {
  .back-pill {
    display: inline-flex;
  }
}

.new-ws-cta {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  height: 2.2rem;
  padding: 0 0.9rem;
  border-radius: var(--radius-pill);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.82rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background-color 140ms ease, transform 140ms ease;
}

.new-ws-cta:hover {
  background: var(--btn-primary-hover);
  transform: translateY(-1px);
}

.account-menu-wrap {
  position: relative;
}

.account-trigger {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.2rem 0.45rem 0.2rem 0.22rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  cursor: pointer;
}

.account-trigger:hover {
  border-color: var(--border-strong);
}

.avatar-chip {
  display: grid;
  place-items: center;
  width: 1.8rem;
  height: 1.8rem;
  border-radius: 9999px;
  background: var(--bg-active);
  color: var(--brand-blue);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 700;
}

.account-popover {
  position: absolute;
  right: 0;
  top: calc(100% + 0.5rem);
  width: 16.5rem;
  padding: 0.75rem;
  border-radius: 1rem;
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  box-shadow: var(--shadow-float);
  display: grid;
  gap: 0.65rem;
  z-index: 60;
}

.popover-user {
  display: grid;
  gap: 0.1rem;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
}

.popover-user strong {
  font-size: 0.86rem;
  color: var(--ink-primary);
}

.popover-user span {
  font-size: 0.74rem;
  color: var(--ink-muted);
  overflow: hidden;
  text-overflow: ellipsis;
}

.popover-section {
  display: grid;
  gap: 0.35rem;
}

.popover-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.popover-label {
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--ink-muted);
}

.theme-segment {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.2rem;
  padding: 0.2rem;
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
}

.theme-opt {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  padding: 0.32rem 0.4rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.73rem;
  font-weight: 600;
  cursor: pointer;
}

.theme-opt.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
}

.popover-links {
  display: grid;
  gap: 0.15rem;
  padding-top: 0.45rem;
  border-top: 1px solid var(--border-hairline);
}

.popover-link {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.45rem 0.55rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 0.82rem;
  font-weight: 500;
  text-decoration: none;
  text-align: left;
  cursor: pointer;
}

.popover-link:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.popover-link.is-danger {
  color: var(--accent-coral);
}

.icon-sm {
  width: 0.95rem;
  height: 0.95rem;
}

.icon-xs {
  width: 0.82rem;
  height: 0.82rem;
}
</style>
