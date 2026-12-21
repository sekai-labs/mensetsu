<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { onClickOutside, useEventListener } from '@vueuse/core'
import {
  ChevronDown,
  LayoutDashboard,
  Workflow,
  FileText,
  User,
  Briefcase,
  Coins,
  LogOut,
  Settings,
  Shield,
  Sun,
  Monitor,
  Moon,
} from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useWorkspaceTheme, type WorkspaceTheme } from '~/composables/useWorkspaceTheme'
import { getUserInitials } from '~/utils/user-initials'

const router = useRouter()
const { user, logout, isAuthenticated } = useAuthService()
const { theme, setTheme } = useWorkspaceTheme()

const isOpen = ref(false)
const containerRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)

const themeOptions: Array<{ value: WorkspaceTheme; label: string; icon: typeof Sun }> = [
  { value: 'light', label: 'Light theme', icon: Sun },
  { value: 'system', label: 'System theme', icon: Monitor },
  { value: 'dark', label: 'Dark theme', icon: Moon },
]

const toggleOpen = () => {
  isOpen.value = !isOpen.value
}

const close = () => {
  if (isOpen.value) {
    isOpen.value = false
    triggerRef.value?.focus()
  }
}

onClickOutside(containerRef, () => {
  if (isOpen.value) isOpen.value = false
})

useEventListener('keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape' && isOpen.value) close()
})

const userInitials = computed(() =>
  getUserInitials(user.value?.name, user.value?.email)
)

const handleLogout = async () => {
  isOpen.value = false
  await logout()
  await router.push('/login')
}
</script>

<template>
  <div v-if="isAuthenticated && user" ref="containerRef" class="user-menu">
    <button
      ref="triggerRef"
      type="button"
      class="user-trigger"
      :class="{ 'is-open': isOpen }"
      :aria-expanded="isOpen"
      aria-haspopup="menu"
      aria-label="User Account Menu"
      @click="toggleOpen"
    >
      <span class="user-initials" aria-hidden="true">{{ userInitials }}</span>
      <span class="user-name">{{ user.name || user.email }}</span>
      <ChevronDown class="user-caret" :class="{ 'is-rotated': isOpen }" aria-hidden="true" />
    </button>

    <div v-if="isOpen" class="user-panel" role="menu" aria-orientation="vertical">
      <div class="user-identity">
        <div class="user-fullname">{{ user.name || 'Engineer' }}</div>
        <div class="user-email">{{ user.email }}</div>
        <div v-if="user.role" class="user-role">{{ user.role }}</div>
      </div>

      <div class="user-group">
        <NuxtLink to="/dashboard" class="user-item" role="menuitem" @click="isOpen = false">
          <LayoutDashboard class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.items.overview') }}</span>
        </NuxtLink>
        <NuxtLink to="/workflows" class="user-item" role="menuitem" @click="isOpen = false">
          <Workflow class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.workflows') }}</span>
        </NuxtLink>
        <NuxtLink to="/cvs" class="user-item" role="menuitem" @click="isOpen = false">
          <FileText class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.items.cvLibrary') }}</span>
        </NuxtLink>
        <NuxtLink to="/profile" class="user-item" role="menuitem" @click="isOpen = false">
          <User class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.items.profile') }}</span>
        </NuxtLink>
        <NuxtLink to="/applications" class="user-item" role="menuitem" @click="isOpen = false">
          <Briefcase class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.items.applications') }}</span>
        </NuxtLink>
        <NuxtLink to="/settings?tab=usage" class="user-item" role="menuitem" @click="isOpen = false">
          <Coins class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.items.tokenUsage') }}</span>
        </NuxtLink>
        <NuxtLink to="/settings" class="user-item" role="menuitem" @click="isOpen = false">
          <Settings class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.accountAnd2fa') }}</span>
        </NuxtLink>
        <NuxtLink
          v-if="user.role === 'admin'"
          to="/admin/pipelines"
          class="user-item"
          role="menuitem"
          @click="isOpen = false"
        >
          <Shield class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.pipelineAdmin') }}</span>
        </NuxtLink>
      </div>

      <div class="user-divider" role="separator" />

      <div class="theme-row">
        <span class="theme-label">Appearance</span>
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
      </div>

      <div class="user-divider" role="separator" />

      <div class="user-group">
        <button type="button" class="user-item is-danger" role="menuitem" @click="handleLogout">
          <LogOut class="user-item-icon" aria-hidden="true" />
          <span>{{ $t('navigation.signOut') }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.user-menu {
  position: relative;
  display: inline-block;
}

.user-trigger {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.4rem;
  padding: 0.25rem 0.65rem 0.25rem 0.3rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-primary);
  cursor: pointer;
  transition: border-color 150ms ease, background-color 150ms ease;
}

.user-trigger:hover,
.user-trigger.is-open {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}

.user-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.85rem;
  height: 1.85rem;
  flex: none;
  border-radius: 9999px;
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-size: 0.72rem;
  font-weight: 700;
}

.user-name {
  display: none;
  max-width: 8.5rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.84rem;
  font-weight: 600;
}

.user-caret {
  width: 0.85rem;
  height: 0.85rem;
  flex: none;
  color: var(--ink-muted);
  transition: transform 150ms ease;
}

.user-caret.is-rotated {
  transform: rotate(180deg);
}

.user-panel {
  position: absolute;
  right: 0;
  top: calc(100% + 0.5rem);
  z-index: 60;
  width: 16.5rem;
  padding: 0.4rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-strong);
  background: var(--bg-panel);
  box-shadow: var(--shadow-float);
  text-align: left;
}

.user-identity {
  padding: 0.55rem 0.7rem 0.7rem;
  border-bottom: 1px solid var(--border-hairline);
  margin-bottom: 0.3rem;
}

.user-fullname {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-primary);
  font-size: 0.875rem;
  font-weight: 700;
}

.user-email {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-muted);
  font-size: 0.76rem;
  margin-top: 0.1rem;
}

.user-role {
  display: inline-block;
  margin-top: 0.4rem;
  padding: 0.12rem 0.5rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
  font-size: 0.65rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.user-group {
  display: grid;
  gap: 0.1rem;
}

.user-item {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  width: 100%;
  min-height: 2.35rem;
  padding: 0.45rem 0.7rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 0.84rem;
  font-weight: 500;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
  transition: background-color 140ms ease, color 140ms ease;
}

.user-item:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.user-item.is-danger {
  color: var(--accent-coral);
}

.user-item.is-danger:hover {
  background: var(--accent-coral-dim);
}

.user-item-icon {
  width: 0.95rem;
  height: 0.95rem;
  flex: none;
  opacity: 0.85;
}

.user-divider {
  margin: 0.35rem 0;
  border-top: 1px solid var(--border-hairline);
}

.theme-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
  padding: 0.4rem 0.7rem;
}

.theme-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink-muted);
}

.theme-pills {
  display: inline-flex;
  align-items: center;
  gap: 0.15rem;
  padding: 0.18rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
}

.theme-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.85rem;
  height: 1.85rem;
  border: 0;
  border-radius: 9999px;
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
  transition: background-color 140ms ease, color 140ms ease, box-shadow 140ms ease;
}

.theme-pill:hover {
  color: var(--ink-primary);
}

.theme-pill.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
  box-shadow: var(--shadow-low);
}

.theme-icon {
  width: 0.9rem;
  height: 0.9rem;
}

@media (min-width: 768px) {
  .user-name {
    display: inline;
  }
}

@media (max-width: 560px) {
  .user-trigger {
    min-width: 44px;
    min-height: 44px;
    justify-content: center;
    padding: 0;
  }
  .user-caret {
    display: none;
  }
}
</style>
