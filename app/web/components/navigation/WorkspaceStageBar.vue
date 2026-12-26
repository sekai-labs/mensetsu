<script setup lang="ts">
import { computed } from 'vue'
import { ArrowLeft } from 'lucide-vue-next'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import type { PipelinePhase, WorkspaceStatus } from '~/models/common.model'
import { useNavigation } from '~/composables/useNavigation'
import WorkspaceSwitcher from './WorkspaceSwitcher.vue'
import ResearchActivityIndicator from './ResearchActivityIndicator.vue'

interface Props {
  workspaceId: string
  workspace?: WorkspaceResponse | null
  status?: WorkspaceStatus | string
  currentPhase?: PipelinePhase | string
  progressPercent?: number
  isConnected?: boolean
  message?: string
  activeRunId?: string | null
}

const props = withDefaults(defineProps<Props>(), {
  workspace: null,
  status: 'ready',
  currentPhase: '',
  progressPercent: 0,
  isConnected: false,
  message: '',
  activeRunId: null,
})

const { getWorkspaceSubGroups } = useNavigation()

const stageGroups = computed(() => getWorkspaceSubGroups(props.workspaceId))

const activeGroup = computed(() => {
  return (
    stageGroups.value.find((g) => g.items.some((item) => item.match?.())) ||
    stageGroups.value[0]
  )
})
</script>

<template>
  <div class="stage-bar-wrap">
    <div class="stage-bar">
      <div class="stage-context">
        <NuxtLink to="/interviews" class="all-ws-link" title="All workspaces">
          <ArrowLeft class="icon-xs" aria-hidden="true" />
          <span class="all-ws-text">Workspaces</span>
        </NuxtLink>

        <WorkspaceSwitcher
          :current-workspace-id="workspaceId"
          :current-workspace="workspace"
        />

        <NuxtLink
          v-if="activeRunId"
          :to="`/workflows/runs/${encodeURIComponent(activeRunId)}`"
          class="run-pill"
        >
          <span class="run-dot" aria-hidden="true" />
          <span>{{ $t('navigation.activeRun') }}</span>
        </NuxtLink>

        <ResearchActivityIndicator
          v-if="status !== 'ready'"
          :workspace-id="workspaceId"
          :status="status"
          :current-phase="currentPhase"
          :progress-percent="progressPercent"
          :is-connected="isConnected"
          :message="message"
          align="left"
        />
      </div>

      <div class="stage-tabs" role="navigation" aria-label="Preparation stages">
        <NuxtLink
          v-for="group in stageGroups"
          :key="group.id"
          :to="group.items[0]?.to || '#'"
          class="stage-pill"
          :class="{ 'is-active': activeGroup?.id === group.id }"
        >
          {{ group.title }}
        </NuxtLink>
      </div>
    </div>

    <nav
      v-if="activeGroup"
      class="subnav-strip"
      :aria-label="`${activeGroup.title} pages`"
    >
      <NuxtLink
        v-for="item in activeGroup.items"
        :key="item.id"
        :to="item.to"
        class="subnav-link"
        :class="{ 'is-active': item.match ? item.match() : false }"
        :aria-current="item.match && item.match() ? 'page' : undefined"
      >
        <component :is="item.icon" class="icon-xs" aria-hidden="true" />
        <span>{{ item.label }}</span>
      </NuxtLink>
    </nav>
  </div>
</template>

<style scoped>
.stage-bar-wrap {
  max-width: 78rem;
  width: 100%;
  margin: 0.75rem auto 0;
  padding: 0 clamp(1rem, 3vw, 2rem);
  display: grid;
  gap: 0.5rem;
}

.stage-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.5rem 0.75rem;
  border-radius: 1rem;
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
}

.stage-context {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
  min-width: 0;
}

.all-ws-link {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.35rem 0.6rem;
  border-radius: var(--radius-pill);
  color: var(--ink-muted);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: none;
}

.all-ws-link:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.stage-tabs {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.2rem;
  border-radius: var(--radius-pill);
  background: var(--bg-canvas);
}

.stage-pill {
  padding: 0.35rem 0.85rem;
  border-radius: var(--radius-pill);
  color: var(--ink-secondary);
  font-size: 0.8rem;
  font-weight: 600;
  text-decoration: none;
  transition: background-color 140ms ease, color 140ms ease;
}

.stage-pill:hover {
  color: var(--ink-primary);
}

.stage-pill.is-active {
  background: var(--bg-panel);
  color: var(--brand-blue);
}

.subnav-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem;
  padding: 0 0.25rem;
}

.subnav-link {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.38rem 0.75rem;
  border-radius: var(--radius-pill);
  color: var(--ink-muted);
  font-size: 0.8rem;
  font-weight: 500;
  text-decoration: none;
  transition: background-color 140ms ease, color 140ms ease;
}

.subnav-link:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.subnav-link.is-active {
  background: var(--bg-active);
  color: var(--brand-blue);
  font-weight: 600;
}

.run-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.24rem 0.6rem;
  border-radius: var(--radius-pill);
  background: var(--bg-active);
  color: var(--brand-blue);
  font-size: 0.72rem;
  font-weight: 600;
  text-decoration: none;
}

.run-dot {
  width: 0.4rem;
  height: 0.4rem;
  border-radius: 9999px;
  background: var(--brand-blue);
}

.icon-xs {
  width: 0.82rem;
  height: 0.82rem;
}
</style>
