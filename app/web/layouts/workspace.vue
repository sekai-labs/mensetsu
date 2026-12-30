<script setup lang="ts">
import { ref, computed, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useInterviewEventsService } from '~/features/interviews/services/interview-events.service'
import { useWorkflowService } from '~/services/workflow.service'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'
import { provideWorkspaceShell, type WorkspaceShellError } from '~/composables/useWorkspaceShell'
import AppHeader from '~/components/navigation/AppHeader.vue'
import AppSidebar from '~/components/navigation/AppSidebar.vue'
import MobileNavigationDrawer from '~/components/navigation/MobileNavigationDrawer.vue'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'

useWorkspaceTheme()
const route = useRoute()
const isMobileMenuOpen = ref(false)

const workspaceId = computed(() => String(route.params.id || ''))

const { getWorkspace } = useInterviewService()
const { listWorkflowRuns } = useWorkflowService()

const workspaceRequest = useAsyncData<WorkspaceResponse | null>(
  () => `ws-shell-${workspaceId.value}`,
  () => (workspaceId.value ? getWorkspace(workspaceId.value) : Promise.resolve(null)),
  { watch: [workspaceId] }
)
const { data: workspace, error: workspaceError, pending: workspacePending, refresh: refreshWorkspace } = workspaceRequest

const runsRequest = useAsyncData(
  () => `ws-runs-${workspaceId.value}`,
  () => (workspaceId.value ? listWorkflowRuns({ workspace_id: workspaceId.value, limit: 1 }) : Promise.resolve(null)),
  { watch: [workspaceId] }
)
const { data: runsData } = runsRequest

const activeRunId = computed(() => {
  const latest = runsData.value?.items?.[0]
  return latest ? latest.id : null
})

// Progress SSE triggers `refreshWorkspace()` repeatedly. Keep the last good
// workspace so a background pending/error state never blanks the page.
const lastWorkspace = shallowRef<{ id: string; value: WorkspaceResponse } | null>(null)
watch(workspace, (value) => {
  if (value) lastWorkspace.value = { id: workspaceId.value, value }
})
const stableWorkspace = computed(() => {
  if (workspace.value) return workspace.value
  return lastWorkspace.value?.id === workspaceId.value ? lastWorkspace.value.value : null
})
const initialPending = computed(() => workspacePending.value && !stableWorkspace.value)
const initialError = computed(() =>
  stableWorkspace.value ? undefined : (workspaceError.value as WorkspaceShellError | undefined)
)

provideWorkspaceShell({
  workspaceId,
  workspace: stableWorkspace,
  workspaceError: initialError,
  workspacePending: initialPending,
  refreshWorkspace,
  activeRunId: computed(() => activeRunId.value ?? ''),
})

await Promise.all([workspaceRequest, runsRequest])

const getErrorStatus = (error: unknown): number | undefined => {
  if (!error || typeof error !== 'object') return undefined
  if ('statusCode' in error && typeof error.statusCode === 'number') return error.statusCode
  if ('status' in error && typeof error.status === 'number') return error.status
  return undefined
}

const isForbidden = computed(() => getErrorStatus(workspaceError.value) === 403)

const { currentPhase, progressPercent, status: sseStatus, isConnected, message, hasReceivedEvent } =
  useInterviewEventsService(workspaceId, () => {
    refreshWorkspace()
  })

const effectiveStatus = computed(() =>
  hasReceivedEvent.value ? sseStatus.value : (workspace.value?.status || sseStatus.value || 'pending')
)
const effectivePercent = computed(() =>
  hasReceivedEvent.value ? progressPercent.value : (workspace.value?.progress_percent ?? progressPercent.value ?? 0)
)
const effectivePhase = computed(() =>
  hasReceivedEvent.value ? currentPhase.value : (workspace.value?.current_phase || currentPhase.value || 'preparing_input')
)
const workspaceData = computed(() => workspace.value)
</script>

<template>
  <div class="wb-app-shell">
    <a class="skip-link" href="#main-content">{{ $t('common.skipToContent') }}</a>

    <div class="shell-rail">
      <AppSidebar
        :workspace-id="isForbidden ? '' : workspaceId"
        :workspace="workspaceData"
        :status="effectiveStatus"
        :current-phase="effectivePhase"
        :progress-percent="effectivePercent"
        :is-connected="isConnected"
        :message="message"
        :active-run-id="isForbidden ? null : activeRunId"
      />
    </div>

    <div class="shell-column">
      <AppHeader
        :workspace-id="isForbidden ? '' : workspaceId"
        :workspace="workspaceData"
        :status="effectiveStatus"
        :current-phase="effectivePhase"
        :progress-percent="effectivePercent"
        :is-connected="isConnected"
        :message="message"
        :is-mobile-menu-open="isMobileMenuOpen"
        :active-run-id="isForbidden ? null : activeRunId"
        @toggle-mobile-menu="isMobileMenuOpen = !isMobileMenuOpen"
      />

      <MobileNavigationDrawer
        v-if="!isForbidden"
        :is-open="isMobileMenuOpen"
        :workspace-id="workspaceId"
        :workspace="workspaceData"
        :status="effectiveStatus"
        @close="isMobileMenuOpen = false"
      />

      <main id="main-content" class="workspace-main">
        <slot />
      </main>

      <footer class="wb-footer">
        {{ $t('auth.workspaceFooter') }}
      </footer>
    </div>
  </div>
</template>

<style scoped>
.wb-app-shell {
  min-height: 100vh;
  display: flex;
  background: var(--bg-canvas);
  color: var(--ink-primary);
}

.shell-rail {
  display: none;
}

@media (min-width: 64rem) {
  .shell-rail {
    display: block;
    flex: none;
  }
}

.shell-column {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.skip-link {
  position: fixed;
  left: 0.75rem;
  top: 0.75rem;
  z-index: 80;
  padding: 0.6rem 1rem;
  border-radius: var(--radius-md);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.85rem;
  font-weight: 600;
  text-decoration: none;
  transform: translateY(-180%);
  transition: transform 150ms ease;
}

.skip-link:focus {
  transform: translateY(0);
}

.workspace-main {
  flex: 1;
  width: 100%;
  max-width: 78rem;
  margin: 0 auto;
  padding: clamp(1.25rem, 3vw, 2.25rem);
}

.wb-footer {
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  padding: 1rem 1.25rem;
  text-align: center;
  color: var(--ink-muted);
  font-size: 0.76rem;
}
</style>
