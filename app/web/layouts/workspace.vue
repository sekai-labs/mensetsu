<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useInterviewEventsService } from '~/features/interviews/services/interview-events.service'
import { useWorkflowService } from '~/services/workflow.service'
import AppHeader from '~/components/navigation/AppHeader.vue'
import WorkspaceSidebar from '~/components/navigation/WorkspaceSidebar.vue'
import MobileNavigationDrawer from '~/components/navigation/MobileNavigationDrawer.vue'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'

const route = useRoute()
const isMobileMenuOpen = ref(false)

/**
 * Active workspace ID from the route's `id` param, normalized to a string and
 * empty when absent.
 */
const workspaceId = computed(() => String(route.params.id || ''))

const { getWorkspace } = useInterviewService()
const { listWorkflowRuns } = useWorkflowService()

const { data: workspace, error: workspaceError, refresh: refreshWorkspace } = await useAsyncData<WorkspaceResponse | null>(
  () => `ws-shell-${workspaceId.value}`,
  () => (workspaceId.value ? getWorkspace(workspaceId.value) : Promise.resolve(null)),
  { watch: [workspaceId] }
)

const { data: runsData } = await useAsyncData(
  () => `ws-runs-${workspaceId.value}`,
  () => (workspaceId.value ? listWorkflowRuns({ workspace_id: workspaceId.value, limit: 1 }) : Promise.resolve(null)),
  { watch: [workspaceId] }
)

/**
 * ID of the workspace's most recent workflow run (the first item of the
 * one-item latest-runs query), or `null` when none/not loaded.
 */
const activeRunId = computed(() => {
  const latest = runsData.value?.items?.[0]
  return latest ? latest.id : null
})

/**
 * Extract an HTTP status code from a thrown/fetched error object.
 *
 * @param error Arbitrary error value; recognized shapes expose a numeric
 *   `statusCode` or `status` field.
 * @returns The numeric status, or `undefined` when absent or unrecognized.
 */
const getErrorStatus = (error: unknown): number | undefined => {
  if (!error || typeof error !== 'object') return undefined
  if ('statusCode' in error && typeof error.statusCode === 'number') return error.statusCode
  if ('status' in error && typeof error.status === 'number') return error.status
  return undefined
}

/**
 * Whether the workspace fetch failed with 403, used to render a
 * permission-denied state instead of the workspace shell.
 */
const isForbidden = computed(() => getErrorStatus(workspaceError.value) === 403)

const { currentPhase, progressPercent, status: sseStatus, isConnected, message } =
  useInterviewEventsService(workspaceId, () => {
    refreshWorkspace()
  })

/**
 * Status shown in the header: live SSE status wins, then the fetched
 * workspace's status, then `pending`.
 */
const effectiveStatus = computed(() => sseStatus.value || workspace.value?.status || 'pending')
/**
 * Progress percentage shown in the header (0–100): live SSE progress wins, then
 * the fetched workspace's progress, then 0.
 */
const effectivePercent = computed(() => progressPercent.value || workspace.value?.progress_percent || 0)
/**
 * Pipeline phase shown in the header: live SSE phase wins, then the fetched
 * workspace's phase, then `preparing_input`.
 */
const effectivePhase = computed(() => currentPhase.value || workspace.value?.current_phase || 'preparing_input')
/**
 * The fetched workspace record passed to child navigation components, or
 * `null` while loading/on failure.
 */
const workspaceData = computed(() => workspace.value)
</script>

<template>
  <div class="wb-shell">
    <a class="skip-link" href="#main-content">{{ $t('common.skipToContent') }}</a>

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

    <div class="workspace-frame">
      <div v-if="!isForbidden" class="workspace-rail">
        <WorkspaceSidebar
          :workspace-id="workspaceId"
          :workspace="workspaceData"
          :status="effectiveStatus"
        />
      </div>

      <main id="main-content" class="workspace-main">
        <slot />
      </main>
    </div>

    <footer class="wb-footer">
      {{ $t('auth.workspaceFooter') }}
    </footer>
  </div>
</template>

<style scoped>
.skip-link {
  position: absolute;
  left: 1rem;
  top: -3rem;
  z-index: 80;
  padding: 0.5rem 0.85rem;
  border-radius: 3px;
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.8rem;
  font-weight: 650;
  text-decoration: none;
  transition: top 150ms ease;
}

.skip-link:focus {
  top: 0.75rem;
}

.workspace-frame {
  flex: 1;
  display: flex;
  align-items: stretch;
  width: 100%;
  min-width: 0;
}

.workspace-rail {
  display: none;
  flex: none;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-hairline);
}

.workspace-main {
  flex: 1;
  min-width: 0;
  padding: clamp(1rem, 2vw, 1.5rem);
}

.wb-footer {
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  padding: 0.85rem 1.25rem;
  text-align: center;
  color: var(--ink-muted);
  font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.03em;
}

@media (min-width: 1024px) {
  .workspace-rail {
    display: flex;
  }
}
</style>
