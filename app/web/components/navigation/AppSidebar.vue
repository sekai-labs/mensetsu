<script setup lang="ts">
import { computed } from 'vue'
import { Plus, ArrowLeft } from 'lucide-vue-next'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import type { WorkspaceStatus, PipelinePhase } from '~/models/common.model'
import { useNavigation, type NavGroup } from '~/composables/useNavigation'
import StatusBadge from '~/components/ui/StatusBadge.vue'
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
    title: te('navigation.sections.settings') ? t('navigation.sections.settings') : 'Preferences',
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

        <section v-if="workspace" class="sidebar-ws-card" aria-label="Target role">
          <div class="sidebar-ws-top">
            <span class="sidebar-ws-kicker">{{ $t('navigation.targetRole') }}</span>
            <StatusBadge :status="status" size="xs" :show-dot="true" />
          </div>
          <strong class="sidebar-ws-company" :title="workspace.company_name">
            {{ workspace.company_name }}
          </strong>
          <span class="sidebar-ws-role" :title="workspace.role_title">
            {{ workspace.role_title }}
          </span>

          <div v-if="activeRunId || status !== 'ready'" class="sidebar-ws-status">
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
        </section>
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
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  text-decoration: none;
  flex: none;
  transition: border-color 140ms ease, background-color 140ms ease, color 140ms ease;
}

.sidebar-new-btn:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
  color: var(--ink-primary);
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

.sidebar-ws-card {
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.16rem;
}

.sidebar-ws-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  margin-bottom: 0.12rem;
}

.sidebar-ws-kicker {
  font-size: 0.64rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink-muted);
}

.sidebar-ws-company {
  font-size: 0.84rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-ws-role {
  font-size: 0.75rem;
  color: var(--ink-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-ws-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
  margin-top: 0.4rem;
  padding-top: 0.4rem;
  border-top: 1px solid var(--border-hairline);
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
