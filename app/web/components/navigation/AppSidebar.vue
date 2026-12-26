<script setup lang="ts">
import { computed } from 'vue'
import { Plus, ArrowLeft } from 'lucide-vue-next'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import type { WorkspaceStatus, PipelinePhase } from '~/models/common.model'
import { useNavigation, type NavGroup } from '~/composables/useNavigation'
import SidebarShell from './SidebarShell.vue'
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
  activeRunId: null,
})

const { t, te } = useI18n()
const { workspaceMainGroup, getWorkspaceSubGroups, workspaceUtilityItems } = useNavigation()

const navGroups = computed<NavGroup[]>(() => {
  const groups: NavGroup[] = []
  if (!props.workspaceId) {
    groups.push(workspaceMainGroup.value)
  } else {
    groups.push(...getWorkspaceSubGroups(props.workspaceId))
  }
  groups.push({
    id: 'preferences',
    title: 'Account & App',
    collapsible: true,
    items: workspaceUtilityItems.value,
  })
  return groups
})
</script>

<template>
  <SidebarShell :groups="navGroups" aria-label="Application navigation">
    <template #header>
      <div class="sidebar-brand-row">
        <NuxtLink to="/dashboard" class="sidebar-brand" aria-label="Mensetsu Dashboard">
          <img src="/logo.svg" alt="" width="24" height="24" class="sidebar-logo" />
          <span class="sidebar-word">Mensetsu</span>
        </NuxtLink>

        <NuxtLink
          to="/interviews/new"
          class="sidebar-new-btn"
          :title="`${$t('navigation.new')} workspace`"
          aria-label="New workspace"
        >
          <Plus class="sidebar-new-icon" aria-hidden="true" />
        </NuxtLink>
      </div>
    </template>

    <template v-if="workspaceId" #context>
      <div class="sidebar-context-stack">
        <NuxtLink to="/interviews" class="sidebar-all-workspaces">
          <ArrowLeft class="sidebar-back-icon" aria-hidden="true" />
          <span>{{ te('dashboard.shortcuts.workspaces') ? t('dashboard.shortcuts.workspaces') : 'All Workspaces' }}</span>
        </NuxtLink>

        <WorkspaceSwitcher
          :current-workspace-id="workspaceId"
          :current-workspace="workspace"
        />

        <div v-if="workspace && (activeRunId || status !== 'ready')" class="sidebar-ws-status">
          <NuxtLink
            v-if="activeRunId"
            :to="`/workflows/runs/${encodeURIComponent(activeRunId)}`"
            class="sidebar-run-link"
          >
            <span class="run-dot" aria-hidden="true" />
            <span>{{ $t('navigation.activeRun') }}</span>
          </NuxtLink>

          <ResearchActivityIndicator
            :workspace-id="workspaceId"
            :status="status"
            :current-phase="currentPhase"
            :progress-percent="progressPercent"
            :is-connected="isConnected"
            :message="message"
            align="left"
          />
        </div>
      </div>
    </template>
  </SidebarShell>
</template>

<style scoped>
.sidebar-brand-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
}

.sidebar-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  text-decoration: none;
  color: var(--ink-primary);
  min-width: 0;
}

.sidebar-logo {
  border-radius: 0.4rem;
  flex: none;
}

.sidebar-word {
  font-size: 0.94rem;
  font-weight: 700;
  letter-spacing: -0.025em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-new-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border: 0;
  border-radius: var(--radius-pill);
  background: var(--brand-blue);
  color: var(--btn-primary-fg);
  text-decoration: none;
  flex: none;
  transition: background-color 140ms ease, transform 140ms ease;
}

.sidebar-new-btn:hover {
  background: var(--btn-primary-hover);
  transform: translateY(-1px);
}

.sidebar-new-icon {
  width: 0.88rem;
  height: 0.88rem;
}

.sidebar-context-stack {
  display: grid;
  gap: 0.55rem;
}

.sidebar-all-workspaces {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink-secondary);
  text-decoration: none;
  padding: 0.25rem 0.15rem;
  transition: color 140ms ease;
}

.sidebar-all-workspaces:hover {
  color: var(--brand-blue);
}

.sidebar-back-icon {
  width: 0.85rem;
  height: 0.85rem;
  flex: none;
}

.sidebar-context-stack :deep(.workspace-switcher),
.sidebar-context-stack :deep(.switcher-trigger) {
  width: 100%;
  justify-content: space-between;
}

.sidebar-ws-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}

.sidebar-run-link {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.16rem 0.48rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-pill);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
  text-decoration: none;
  font-size: 0.7rem;
  font-weight: 600;
}

.run-dot {
  width: 0.4rem;
  height: 0.4rem;
  border-radius: 9999px;
  background: var(--brand-blue);
}
</style>
