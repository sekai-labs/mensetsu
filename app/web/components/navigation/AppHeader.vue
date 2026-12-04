<script setup lang="ts">
import { computed } from 'vue'
import { Menu, Plus } from 'lucide-vue-next'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import type { WorkspaceStatus, PipelinePhase } from '~/models/common.model'
import WorkspaceSwitcher from './WorkspaceSwitcher.vue'
import ResearchActivityIndicator from './ResearchActivityIndicator.vue'
import LocaleSwitcher from './LocaleSwitcher.vue'
import UserMenu from './UserMenu.vue'

interface Props {
  workspaceId?: string
  workspace?: WorkspaceResponse | null
  status?: WorkspaceStatus | string
  currentPhase?: PipelinePhase | string
  progressPercent?: number
  isConnected?: boolean
  message?: string
  isMobileMenuOpen?: boolean
  activeRunId?: string | null
}

const props = withDefaults(defineProps<Props>(), {
  workspaceId: '',
  workspace: null,
  status: 'ready',
  currentPhase: '',
  progressPercent: 0,
  isConnected: false,
  message: '',
  isMobileMenuOpen: false,
})

const emit = defineEmits<{
  (e: 'toggle-mobile-menu'): void
}>()

/**
 * Whether a workspace ID was supplied, which enables workspace-specific header
 * controls (switcher, activity indicator, navigation).
 */
const hasWorkspaceContext = computed(() => Boolean(props.workspaceId))
</script>

<template>
  <header data-testid="app-header" class="app-header">
    <div class="header-inner">
      <div class="header-left">
        <button
          v-if="hasWorkspaceContext"
          type="button"
          class="icon-button menu-button"
          :aria-expanded="isMobileMenuOpen"
          aria-label="Open Workspace Navigation"
          @click="emit('toggle-mobile-menu')"
        >
          <Menu class="icon" aria-hidden="true" />
        </button>

        <NuxtLink to="/dashboard" class="brand" aria-label="Mensetsu Dashboard">
          <span class="brand-mark" aria-hidden="true">面</span>
          <span class="brand-word">Mensetsu</span>
        </NuxtLink>

        <template v-if="hasWorkspaceContext">
          <span class="crumb-slash" aria-hidden="true">/</span>
          <WorkspaceSwitcher
            :current-workspace-id="workspaceId"
            :current-workspace="workspace"
          />
        </template>

        <nav class="header-nav" aria-label="Primary navigation">
          <NuxtLink
            v-if="!hasWorkspaceContext"
            to="/dashboard"
            class="header-link"
            active-class="is-active"
          >
            {{ $t('navigation.items.overview') }}
          </NuxtLink>
          <NuxtLink
            to="/interviews"
            class="header-link"
            active-class="is-active"
          >
            {{ $t('dashboard.shortcuts.workspaces') }}
          </NuxtLink>
          <NuxtLink
            to="/workflows"
            class="header-link"
            active-class="is-active"
          >
            {{ $t('navigation.workflows') }}
          </NuxtLink>
          <NuxtLink
            v-if="!hasWorkspaceContext"
            to="/cvs"
            class="header-link"
            active-class="is-active"
          >
            {{ $t('navigation.items.cvLibrary') }}
          </NuxtLink>
        </nav>
      </div>

      <div class="header-right">
        <NuxtLink
          v-if="activeRunId"
          :to="`/workflows/runs/${encodeURIComponent(activeRunId)}`"
          class="run-link"
        >
          <span class="run-dot" aria-hidden="true" />
          <span>{{ $t('navigation.activeRun') }}</span>
        </NuxtLink>

        <ResearchActivityIndicator
          v-if="hasWorkspaceContext"
          :workspace-id="workspaceId"
          :status="status"
          :current-phase="currentPhase"
          :progress-percent="progressPercent"
          :is-connected="isConnected"
          :message="message"
        />

        <NuxtLink
          to="/interviews/new"
          class="new-link"
          aria-label="Create New Workspace"
        >
          <Plus class="icon" aria-hidden="true" />
          <span class="new-link-label">{{ $t('navigation.new') }}</span>
        </NuxtLink>

        <LocaleSwitcher />
        <UserMenu />
      </div>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky;
  top: 0;
  z-index: 40;
  background: var(--bg-chrome, #191c23);
  border-bottom: 1px solid var(--border-hairline, #252a34);
  color: var(--ink-primary, #e6edf3);
}

.header-inner {
  width: 100%;
  padding: 0 1rem;
  height: 3rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.header-left,
.header-right {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-width: 0;
}

.header-right {
  flex: none;
}

.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.25rem;
  height: 2.25rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-muted, #8b949e);
  cursor: pointer;
}

.icon-button:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.icon {
  width: 0.95rem;
  height: 0.95rem;
}

.menu-button {
  display: none;
  flex: none;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  color: var(--ink-primary, #e6edf3);
  text-decoration: none;
  flex: none;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 1.6rem;
  height: 1.6rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-elevated, #1b1f26);
  color: var(--accent-teal, #2dd4bf);
  font-size: 0.75rem;
  font-weight: 700;
  line-height: 1;
}

.brand-word {
  font-size: 0.875rem;
  font-weight: 650;
  letter-spacing: -0.015em;
}

.crumb-slash {
  color: var(--border-strong, #363e4d);
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.85rem;
}

.header-nav {
  display: none;
  align-items: center;
  gap: 0.2rem;
  margin-left: 0.35rem;
}

.header-link {
  display: inline-flex;
  align-items: center;
  height: 3rem;
  padding: 0 0.55rem;
  color: var(--ink-muted, #8b949e);
  text-decoration: none;
  font-size: 0.78rem;
  font-weight: 500;
  border-bottom: 2px solid transparent;
  white-space: nowrap;
}

.header-link:hover {
  color: var(--ink-primary, #e6edf3);
}

.header-link.is-active {
  color: var(--accent-teal, #2dd4bf);
  border-bottom-color: var(--accent-teal, #2dd4bf);
}

.run-link {
  display: none;
  align-items: center;
  gap: 0.4rem;
  padding: 0.28rem 0.55rem;
  border-radius: 3px;
  border: 1px solid var(--accent-teal-border, rgba(45, 212, 191, 0.38));
  background: var(--accent-teal-dim, rgba(45, 212, 191, 0.12));
  color: var(--accent-teal, #2dd4bf);
  text-decoration: none;
  font: 600 0.65rem/1 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.run-link:hover {
  border-color: var(--accent-teal, #2dd4bf);
}

.run-dot {
  width: 0.4rem;
  height: 0.4rem;
  border-radius: 50%;
  background: var(--accent-teal, #2dd4bf);
  animation: run-pulse 1.8s ease-in-out infinite;
}

.new-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  min-height: 2rem;
  padding: 0.3rem 0.65rem;
  border-radius: 3px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
  text-decoration: none;
  font-size: 0.78rem;
  font-weight: 600;
  border: 1px solid var(--border-strong, #363e4d);
  white-space: nowrap;
}

.new-link:hover {
  background: var(--bg-active, #202731);
  border-color: var(--ink-muted, #8b949e);
}

.new-link-label {
  display: none;
}

@keyframes run-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}

@media (min-width: 640px) {
  .new-link-label {
    display: inline;
  }
}

@media (min-width: 860px) {
  .header-nav {
    display: flex;
  }
  .run-link {
    display: inline-flex;
  }
}

@media (max-width: 1023px) {
  .menu-button {
    display: inline-flex;
  }
}

@media (max-width: 560px) {
  .icon-button,
  .new-link {
    min-height: 44px;
    min-width: 44px;
    padding: 0;
  }
  .brand-word {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .run-dot {
    animation: none;
  }
}
</style>
