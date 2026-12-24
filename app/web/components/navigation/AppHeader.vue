<script setup lang="ts">
import { computed } from 'vue'
import { Menu } from 'lucide-vue-next'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import type { WorkspaceStatus, PipelinePhase } from '~/models/common.model'
import WorkspaceSwitcher from './WorkspaceSwitcher.vue'
import ResearchActivityIndicator from './ResearchActivityIndicator.vue'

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
  title?: string
  brandTo?: string
  backTo?: string
  backLabel?: string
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
  title: 'Mensetsu',
  brandTo: '/dashboard',
  backTo: '',
  backLabel: '',
})

const emit = defineEmits<{
  (e: 'toggle-mobile-menu'): void
}>()

const hasWorkspaceContext = computed(() => Boolean(props.workspaceId))
</script>

<template>
  <header data-testid="app-header" class="mobile-header">
    <div class="header-inner">
      <div class="header-left">
        <button
          type="button"
          class="icon-button"
          :aria-expanded="isMobileMenuOpen"
          aria-label="Open Navigation"
          @click="emit('toggle-mobile-menu')"
        >
          <Menu class="icon" aria-hidden="true" />
        </button>

        <NuxtLink :to="brandTo" class="mobile-brand" aria-label="Mensetsu">
          <img src="/logo.svg" alt="" width="24" height="24" class="brand-logo" />
          <span class="brand-word">{{ title }}</span>
        </NuxtLink>

        <WorkspaceSwitcher
          v-if="hasWorkspaceContext"
          :current-workspace-id="workspaceId"
          :current-workspace="workspace"
        />
      </div>

      <div class="header-right">
        <NuxtLink v-if="backTo" :to="backTo" class="mobile-back-link">
          {{ backLabel || $t('navigation.backToWorkspace', 'Workspace') }}
        </NuxtLink>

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
      </div>
    </div>
  </header>
</template>

<style scoped>
.mobile-header {
  position: sticky;
  top: 0;
  z-index: 40;
  height: 3.5rem;
  border-bottom: 1px solid var(--border-hairline);
  background: color-mix(in srgb, var(--bg-canvas) 90%, transparent);
  backdrop-filter: blur(10px);
}

@media (min-width: 64rem) {
  .mobile-header {
    display: none;
  }
}

.header-inner {
  height: 100%;
  max-width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0 0.75rem;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: 1 1 auto;
  min-width: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: 0 1 auto;
  min-width: 0;
  max-width: 100%;
}

.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.25rem;
  height: 2.25rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  cursor: pointer;
}

.mobile-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  text-decoration: none;
  color: var(--ink-primary);
}

.brand-logo {
  border-radius: 0.4rem;
}

.brand-word {
  font-size: 0.9rem;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.icon {
  width: 1rem;
  height: 1rem;
}

.run-link {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  height: 1.9rem;
  padding: 0 0.65rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-pill);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
  text-decoration: none;
  font-size: 0.76rem;
  font-weight: 600;
  white-space: nowrap;
}

.run-dot {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 9999px;
  background: var(--brand-blue);
}

.mobile-back-link {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--brand-blue);
  text-decoration: none;
  white-space: nowrap;
}

.mobile-back-link:hover {
  text-decoration: underline;
}
</style>
