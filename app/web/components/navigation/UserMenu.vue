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
} from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { getUserInitials } from '~/utils/user-initials'

const router = useRouter()
const { user, logout, isAuthenticated } = useAuthService()

const isOpen = ref(false)
const containerRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)

/**
 * Toggle the user dropdown open state.
 */
const toggleOpen = () => {
  isOpen.value = !isOpen.value
}

/**
 * Close the dropdown if open and return focus to its trigger for keyboard
 * users.
 */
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

/**
 * Avatar initials for the signed-in user, derived from their name (preferred)
 * or email, with a fallback when the user is not loaded.
 */
const userInitials = computed(() =>
  getUserInitials(user.value?.name, user.value?.email)
)

/**
 * Close the menu, clear the session, and redirect to the login page.
 *
 * @returns Promise that resolves after logout and navigation complete.
 */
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

      <div class="user-divider" role="separator" />

      <button type="button" class="user-item is-danger" role="menuitem" @click="handleLogout">
        <LogOut class="user-item-icon" aria-hidden="true" />
        <span>{{ $t('navigation.signOut') }}</span>
      </button>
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
  gap: 0.45rem;
  min-height: 2rem;
  padding: 0.2rem 0.45rem 0.2rem 0.25rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-primary, #e6edf3);
  cursor: pointer;
}

.user-trigger:hover,
.user-trigger.is-open {
  border-color: var(--border-strong, #363e4d);
  background: var(--bg-elevated, #1b1f26);
}

.user-initials {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.5rem;
  height: 1.5rem;
  flex: none;
  border-radius: 2px;
  background: var(--bg-active, #202731);
  border: 1px solid var(--border-strong, #363e4d);
  color: var(--ink-primary, #e6edf3);
  font: 650 0.64rem/1 "JetBrains Mono", ui-monospace, monospace;
}

.user-name {
  display: none;
  max-width: 8rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.76rem;
  font-weight: 500;
}

.user-caret {
  width: 0.8rem;
  height: 0.8rem;
  flex: none;
  color: var(--ink-muted, #8b949e);
  transition: transform 150ms ease;
}

.user-caret.is-rotated {
  transform: rotate(180deg);
}

.user-panel {
  position: absolute;
  right: 0;
  top: calc(100% + 0.4rem);
  z-index: 60;
  width: 15rem;
  padding: 0.3rem 0;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-panel, #14171c);
  box-shadow: 0 12px 28px rgb(15 23 42 / 0.14);
  text-align: left;
}

.user-identity {
  padding: 0.5rem 0.8rem 0.6rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
  margin-bottom: 0.25rem;
}

.user-fullname {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-primary, #e6edf3);
  font-size: 0.78rem;
  font-weight: 600;
}

.user-email {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-muted, #8b949e);
  font: 500 0.68rem/1.5 "JetBrains Mono", ui-monospace, monospace;
}

.user-role {
  display: inline-block;
  margin-top: 0.3rem;
  padding: 0.05rem 0.3rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
  font: 600 0.58rem/1.5 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.user-item {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  width: 100%;
  padding: 0.45rem 0.8rem;
  border: 0;
  border-left: 2px solid transparent;
  background: transparent;
  color: var(--ink-secondary, #b1bac4);
  font-size: 0.76rem;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
}

.user-item:hover {
  background: var(--bg-elevated, #1b1f26);
  border-left-color: var(--accent-teal, #2dd4bf);
  color: var(--ink-primary, #e6edf3);
}

.user-item.is-danger {
  color: var(--accent-coral, #f87171);
}

.user-item.is-danger:hover {
  border-left-color: var(--accent-coral, #f87171);
  background: var(--accent-coral-dim, rgba(239, 68, 68, 0.13));
}

.user-item-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
  color: currentColor;
  opacity: 0.8;
}

.user-divider {
  margin: 0.3rem 0;
  border-top: 1px solid var(--border-hairline, #252a34);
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
