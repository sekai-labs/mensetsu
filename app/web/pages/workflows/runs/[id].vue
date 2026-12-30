<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import dagre from '@dagrejs/dagre'
import {
  Workflow,
  Clock,
  Activity,
  Terminal,
  FileText,
  ZoomIn,
  ZoomOut,
  Maximize2,
  GitFork,
  ArrowLeft,
  AlertCircle,
  Loader2,
  RefreshCw,
  RotateCcw,
  Trash2,
} from 'lucide-vue-next'
import { useWorkflowRunStore } from '~/composables/useWorkflowStore'
import { useWorkflowService } from '~/services/workflow.service'
import ExecutionInspector from '~/components/workflow/ExecutionInspector.vue'
import ActivityTimeline from '~/components/workflow/ActivityTimeline.vue'
import ExecutionLogsViewer from '~/components/workflow/ExecutionLogsViewer.vue'
import ArtifactsViewer from '~/components/workflow/ArtifactsViewer.vue'
import type {
  WorkflowTask,
} from '~/models/generated/workflows.v1'

definePageMeta({
  layout: 'default',
})

const route = useRoute()
const router = useRouter()
/**
 * Reactive run id from the `:id` route param, coerced to string.
 *
 * @returns The current workflow run identifier.
 */
const runId = computed(() => String(route.params.id))

const { store } = useWorkflowRunStore(runId)
const workflowService = useWorkflowService()
const activeBottomTab = ref<'activity' | 'logs' | 'artifacts'>('activity')
const isInspectorOpen = ref(false)
const selectedEdgeInfo = ref<Record<string, unknown> | null>(null)
const isMounted = ref(false)
watch(
  () => route.query,
  (q) => {
    if (q.tab && (q.tab === 'activity' || q.tab === 'logs' || q.tab === 'artifacts')) {
      activeBottomTab.value = q.tab
    }
    if (q.task && store.value) {
      store.value.selectedTaskId.value = String(q.task)
      isInspectorOpen.value = true
    }
    if (q.exec && store.value) {
      store.value.selectedAgentId.value = String(q.exec)
      isInspectorOpen.value = true
    }
  },
  { immediate: true }
)

/**
 * Mirrors the selected tab, task, and execution into the route query.
 *
 * Uses `router.replace` so back/forward history is not polluted.
 */
const updateQueryParams = () => {
  const query: Record<string, string> = {}
  if (activeBottomTab.value) query.tab = activeBottomTab.value
  if (store.value?.selectedTaskId.value) query.task = store.value.selectedTaskId.value
  if (store.value?.selectedAgentId.value) query.exec = store.value.selectedAgentId.value
  router.replace({ query })
}

const workflowGraphRef = ref<{
  zoomIn: () => void
  zoomOut: () => void
  fitView: () => void
} | null>(null)

/**
 * Runs Dagre auto-layout over graph nodes and edges.
 *
 * @param nodes Nodes with `id`; each receives a computed `position`.
 * @param edges Edges with `source`/`target` node ids.
 * @param direction Layout direction (`TB` or `LR`).
 * @param nodeWidth Node width in px.
 * @param nodeHeight Node height in px.
 * @param nodesep Horizontal separation in px.
 * @param ranksep Rank separation in px.
 * @returns New nodes with centered `position` values; originals are not mutated.
 */
const layoutDagre = (nodes: any[], edges: any[], direction = 'TB', nodeWidth = 260, nodeHeight = 110, nodesep = 50, ranksep = 70) => {
  const dagreGraph = new dagre.graphlib.Graph()
  dagreGraph.setDefaultEdgeLabel(() => ({}))
  dagreGraph.setGraph({ rankdir: direction, nodesep, ranksep })

  for (const node of nodes) {
    dagreGraph.setNode(node.id, { width: nodeWidth, height: nodeHeight })
  }

  for (const edge of edges) {
    dagreGraph.setEdge(edge.source, edge.target)
  }

  dagre.layout(dagreGraph)

  const halfW = nodeWidth / 2
  const halfH = nodeHeight / 2

  return nodes.map((node) => {
    const nodeWithPos = dagreGraph.node(node.id)
    return {
      ...node,
      position: {
        x: nodeWithPos ? nodeWithPos.x - halfW : 0,
        y: nodeWithPos ? nodeWithPos.y - halfH : 0,
      },
    }
  })
}

/**
 * Dagre-positioned task graph for the run, as Vue Flow nodes and edges.
 *
 * @returns Task nodes laid out top-to-bottom and their dependency edges; empty
 * before the store is ready.
 */
const taskFlowElements = computed(() => {
  if (!store.value) return { nodes: [], edges: [] }
  const rawNodes = store.value.taskGraph.value.nodes.map((n) => ({
    id: n.id,
    type: 'task',
    data: {
      ...n.data,
      id: n.id,
      name: n.label,
    },
    position: { x: 0, y: 0 },
  }))

  const rawEdges = store.value.taskGraph.value.edges.map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    animated: false,
    style: { stroke: 'var(--ink-muted)', strokeWidth: 2 },
    data: { kind: e.kind },
  }))

  const nodes = layoutDagre(rawNodes, rawEdges)
  return { nodes, edges: rawEdges }
})

/**
 * Dagre-positioned delegation graph with status-labelled edges.
 *
 * Edges animate while running; labels combine status and objective.
 *
 * @returns Delegation nodes laid out left-to-right and their edges; empty
 * before the store is ready.
 */
const delegationFlowElements = computed(() => {
  if (!store.value) return { nodes: [], edges: [] }
  const rawNodes = store.value.delegationGraph.value.nodes.map((n) => ({
    id: n.id,
    type: 'delegation',
    data: {
      ...n.data,
      id: n.id,
    },
    label: n.label,
    position: { x: 0, y: 0 },
  }))

  const rawEdges = store.value.delegationGraph.value.edges.map((e) => {
    const status = e.data?.status || 'pending'
    const labelText = e.data?.objective ? `${status}: ${e.data.objective}` : status
    return {
      id: e.id || `del_edge_${e.source}_${e.target}`,
      source: e.source,
      target: e.target,
      type: 'smoothstep',
      animated: status === 'running',
      class: 'stroke-[var(--accent-teal)] stroke-2',
      interactionWidth: 24,
      label: labelText,
      labelStyle: { fill: 'var(--accent-teal)', fontWeight: 600, fontSize: 11, fontFamily: 'monospace' },
      labelBgStyle: { fill: 'var(--bg-panel)', fillOpacity: 0.95 },
      labelBgPadding: [6, 4] as [number, number],
      labelBgBorderRadius: 4,
      data: e.data,
    }
  })
  const nodes = layoutDagre(rawNodes, rawEdges, 'LR', 256, 210, 70, 80)
  return { nodes, edges: rawEdges }
})

/**
 * Nodes for the active graph mode.
 *
 * @returns Delegation nodes in `delegations` mode, else task nodes.
 */
const currentNodes = computed(() => {
  if (store.value?.graphMode.value === 'delegations') {
    return delegationFlowElements.value.nodes
  }
  return taskFlowElements.value.nodes
})

/**
 * Edges for the active graph mode.
 *
 * @returns Delegation edges in `delegations` mode, else task edges.
 */
const currentEdges = computed(() => {
  if (store.value?.graphMode.value === 'delegations') {
    return delegationFlowElements.value.edges
  }
  return taskFlowElements.value.edges
})

/**
 * Selects the clicked graph node and opens the inspector.
 *
 * In delegation mode selects the agent and its optional task; otherwise
 * selects the task and resolves a matching agent. Clears edge selection and
 * syncs the query string.
 *
 * @param event Vue Flow node-click payload containing `node`.
 */
const onNodeClick = (event: any) => {
  const node = event.node
  if (!store.value) return
  if (store.value.graphMode.value === 'delegations') {
    store.value.selectedAgentId.value = node.id
    store.value.selectedTaskId.value = node.data?.task_id || null
  } else {
    store.value.selectedTaskId.value = node.id
    const exec = store.value.agents.value.find((a) => a.task_id === node.id)
    store.value.selectedAgentId.value = exec ? exec.id : null
  }
  selectedEdgeInfo.value = null
  isInspectorOpen.value = true
  updateQueryParams()
}

/**
 * Stores details of the clicked edge for display.
 *
 * @param event Vue Flow edge-click payload containing `edge`.
 */
const onEdgeClick = (event: any) => {
  const edge = event.edge
  selectedEdgeInfo.value = {
    id: edge.id,
    source: edge.source,
    target: edge.target,
    kind: edge.data?.kind || 'dependency',
    ...edge.data,
  }
}

/**
 * Adapts the selected task node into a `WorkflowTask` for the inspector.
 *
 * @returns The selected task, or `null` when nothing is selected/found.
 */
const selectedTask = computed(() => {
  const taskId = store.value?.selectedTaskId.value
  if (!taskId || !store.value) return null
  const node = store.value.taskGraph.value.nodes.find((n) => n.id === taskId)
  if (!node) return null
  return {
    id: node.id,
    run_id: runId.value,
    task_type: node.data.task_type || undefined,
    name: node.label,
    assigned_agent: node.data.assigned_agent,
    status: node.data.status,
    attempt: node.data.attempt,
    required: node.data.required,
    added_in_revision: node.data.added_in_revision,
  } as WorkflowTask
})

const isExecutionLoading = ref(false)
const isExecutionNotFound = ref(false)

/**
 * Agent execution matching the selected agent id.
 *
 * @returns The execution record, or `null` when none is selected/loaded.
 */
const selectedExecution = computed(() => {
  const execId = store.value?.selectedAgentId.value
  if (!execId || !store.value) return null
  return store.value.agents.value.find((a) => a.id === execId) || null
})

watch(
  () => store.value?.selectedAgentId.value,
  async (execId) => {
    if (!execId || !store.value) {
      isExecutionLoading.value = false
      isExecutionNotFound.value = false
      return
    }
    const existing = store.value.agents.value.find((a) => a.id === execId)
    if (existing) {
      isExecutionLoading.value = false
      isExecutionNotFound.value = false
      return
    }
    isExecutionLoading.value = true
    isExecutionNotFound.value = false
    try {
      const freshAgent = await workflowService.getAgentExecution(runId.value, execId)
      if (!store.value.agents.value.some((a) => a.id === freshAgent.id)) {
        store.value.agents.value.push(freshAgent)
      }
    } catch (err: any) {
      if (err?.statusCode === 404 || err?.status === 404) {
        isExecutionNotFound.value = true
      }
    } finally {
      isExecutionLoading.value = false
    }
  },
  { immediate: true }
)

/**
 * Selects a task from the inspector/timeline and syncs the query string.
 *
 * @param taskId Task node id to select.
 */
const onSelectTask = (taskId: string) => {
  if (store.value) {
    store.value.selectedTaskId.value = taskId
    isInspectorOpen.value = true
    updateQueryParams()
  }
}

/**
 * Selects an agent execution and opens the inspector.
 *
 * @param execId Execution id to select.
 */
const onSelectExecution = (execId: string) => {
  if (store.value) {
    store.value.selectedAgentId.value = execId
    isInspectorOpen.value = true
    updateQueryParams()
  }
}

/**
 * Switches the bottom panel to artifacts after an artifact selection.
 *
 * @param _artId Artifact id (unused).
 */
const onSelectArtifact = (_artId: string) => {
  activeBottomTab.value = 'artifacts'
  updateQueryParams()
}

onMounted(async () => {
  isMounted.value = true
  if (store.value) {
    await store.value.fetchFullSnapshot()
    store.value.connectSse()
  }
})

onUnmounted(() => {
  if (store.value) {
    store.value.disconnectSse()
  }
})

/**
 * The current workflow run record from the store.
 *
 * @returns The run, or `undefined` before it loads.
 */
const run = computed(() => store.value?.run.value)

const showDelegations = computed(
  () => run.value?.type === 'dynamic' || (store.value?.delegations.value?.length ?? 0) > 0
)

watch(
  showDelegations,
  (visible) => {
    if (!visible && store.value?.graphMode.value === 'delegations') {
      store.value.graphMode.value = 'tasks'
    }
  },
  { immediate: true }
)
/**
 * Whether the run's SSE stream is currently connected.
 *
 * @returns Connection flag, or `undefined` before the store initializes.
 */
const isConnected = computed(() => store.value?.isConnected.value)

/**
 * Coarse connection state for the status indicator.
 *
 * @returns `live` when connected, `reconnecting` after a connection error,
 * otherwise `offline`.
 */
const connectionState = computed<'live' | 'reconnecting' | 'offline'>(() => {
  if (isConnected.value) return 'live'
  if (store.value?.connectionError.value) return 'reconnecting'
  return 'offline'
})

/**
 * Per-section snapshot errors excluding the `run` section itself.
 *
 * @returns `[section, message]` pairs with truthy messages.
 */
const sectionErrorEntries = computed(() => {
  const errors = store.value?.sectionErrors.value
  if (!errors) return []
  return Object.entries(errors).filter(([section, message]) => section !== 'run' && Boolean(message))
})

/**
 * Converts a camelCase section key into a spaced lowercase label.
 *
 * @param key Store section key.
 * @returns Display label, e.g. `taskGraph` -> `task graph`.
 */
const formatSectionKey = (key: string) => key.replace(/([A-Z])/g, ' $1').toLowerCase()

/**
 * Re-fetches the full snapshot and reconnects SSE if the run section recovered.
 *
 * @returns Resolves after the snapshot request and optional reconnect.
 */
const retrySnapshot = async () => {
  if (!store.value) return
  await store.value.fetchFullSnapshot()
  if (!store.value.sectionErrors.value.run) {
    store.value.connectSse()
  }
}

/**
 * Re-fetches the full snapshot to recover failed sections.
 *
 * @returns Resolves after the snapshot request.
 */
const retrySections = async () => {
  if (!store.value) return
  await store.value.fetchFullSnapshot()
}

/**
 * Formats a millisecond duration compactly (`ms`, `s`, or `m s`).
 *
 * @param ms Elapsed milliseconds; missing/zero renders `-`.
 * @returns Display string.
 */
const formatDuration = (ms?: number | null) => {
  if (!ms) return '-'
  if (ms < 1000) return `${ms}ms`
  const sec = Math.floor(ms / 1000)
  if (sec < 60) return `${sec}s`
  const min = Math.floor(sec / 60)
  return `${min}m ${sec % 60}s`
}

const isMutatingRun = ref(false)
const runActionError = ref<string | null>(null)

const handleRetryRun = async () => {
  if (!run.value || isMutatingRun.value) return
  runActionError.value = null
  isMutatingRun.value = true
  try {
    const newRun = await workflowService.createWorkflowRun({
      workflow_id: run.value.workflow_id,
      workspace_id: run.value.workspace_id,
    })
    await router.push(`/workflows/runs/${encodeURIComponent(newRun.id)}`)
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    runActionError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not retry workflow run.'
  } finally {
    isMutatingRun.value = false
  }
}

const handleDeleteRun = async () => {
  if (!run.value || isMutatingRun.value) return
  if (typeof window !== 'undefined') {
    const label = run.value.workflow_name || run.value.id
    if (!window.confirm(`Delete workflow run "${label}"? This cannot be undone.`)) {
      return
    }
  }
  runActionError.value = null
  isMutatingRun.value = true
  try {
    await workflowService.deleteWorkflowRun(run.value.id)
    await router.push('/workflows')
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    runActionError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not delete workflow run.'
  } finally {
    isMutatingRun.value = false
  }
}
</script>

<template>
  <div class="run-page">
    <header data-testid="run-header" class="run-header">
      <div class="run-identity">
        <button
          type="button"
          class="icon-button"
          :title="$t('workflows.detail.backToWorkflows')"
          :aria-label="$t('workflows.detail.backToWorkflows')"
          @click="router.push('/workflows')"
        >
          <ArrowLeft class="icon" aria-hidden="true" />
        </button>

        <div class="identity-text">
          <div class="run-title-row">
            <h1>{{ run?.workflow_name || 'Workflow run' }}</h1>
            <span v-if="run" class="type-stamp" :data-type="run.type">{{ run.type }}</span>
            <span v-if="run" class="status-stamp" :data-status="run.status">{{ run.status }}</span>
          </div>
          <p class="run-id">{{ runId }}</p>
        </div>
      </div>

      <div class="run-telemetry">
        <ClientOnly>
          <div
            class="connection-stamp"
            :data-state="connectionState"
            :title="store?.connectionError.value || undefined"
          >
            <span class="connection-mark" aria-hidden="true"></span>
            <span v-if="connectionState === 'live'">{{ $t('workflows.detail.liveSse') }}</span>
            <span v-else-if="connectionState === 'reconnecting'">{{ store?.connectionError.value || $t('workflows.detail.disconnected') }}</span>
            <span v-else>{{ $t('workflows.detail.disconnected') }}</span>
          </div>

          <div v-if="run?.progress" class="telemetry-item">
            <span class="telemetry-label">{{ $t('workflows.detail.progress') }}</span>
            <span v-if="run.progress.percentage !== null && run.progress.percentage !== undefined" class="telemetry-value">
              {{ run.progress.percentage }}%
            </span>
            <span v-else class="estimate-stamp">{{ $t('workflows.detail.estimate') }}</span>
            <span class="telemetry-note">({{ run.progress.completed }}/{{ run.progress.total_tasks }})</span>
          </div>

          <div v-if="run?.current_phase" class="telemetry-item telemetry-phase">
            <span class="telemetry-label">{{ $t('workflows.detail.phase') }}</span>
            <span class="telemetry-value phase-value">{{ run.current_phase }}</span>
          </div>

          <div class="telemetry-item telemetry-duration">
            <Clock class="icon" aria-hidden="true" />
            <span class="telemetry-note">{{ formatDuration(run?.duration_ms) }}</span>
          </div>

          <button
            v-if="run && (run.status === 'failed' || run.status === 'cancelled')"
            type="button"
            class="inline-action"
            :disabled="isMutatingRun"
            @click="handleRetryRun"
          >
            <RotateCcw class="icon" aria-hidden="true" />
            <span>Retry</span>
          </button>

          <button
            v-if="run"
            type="button"
            class="inline-action"
            :disabled="isMutatingRun"
            @click="handleDeleteRun"
          >
            <Trash2 class="icon" aria-hidden="true" />
            <span>Delete</span>
          </button>
        </ClientOnly>
      </div>
    </header>

    <div v-if="runActionError" class="section-alert" role="alert">
      <div class="alert-copy">
        <p class="section-error-text">{{ runActionError }}</p>
      </div>
      <button type="button" class="inline-action" @click="runActionError = null">
        <span>Dismiss</span>
      </button>
    </div>

    <div class="run-body">
      <div class="run-workspace">
        <div class="graph-toolbar">
          <div class="mode-tabs" role="group" aria-label="Graph mode">
            <button
              type="button"
              class="mode-tab"
              data-testid="graph-mode-tasks"
              :aria-pressed="store?.graphMode.value === 'tasks'"
              @click="store!.graphMode.value = 'tasks'"
            >
              <Workflow class="icon" aria-hidden="true" />
              <span>{{ $t('workflows.detail.taskGraph') }}</span>
            </button>
            <button
              v-if="showDelegations"
              type="button"
              class="mode-tab"
              data-testid="graph-mode-delegations"
              :aria-pressed="store?.graphMode.value === 'delegations'"
              @click="store!.graphMode.value = 'delegations'"
            >
              <GitFork class="icon" aria-hidden="true" />
              <span>{{ $t('workflows.detail.delegationTree') }}</span>
            </button>
          </div>

          <div class="graph-actions">
            <button
              type="button"
              class="icon-button"
              title="Zoom in"
              aria-label="Zoom in"
              @click="workflowGraphRef?.zoomIn()"
            >
              <ZoomIn class="icon" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-button"
              title="Zoom out"
              aria-label="Zoom out"
              @click="workflowGraphRef?.zoomOut()"
            >
              <ZoomOut class="icon" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="icon-button"
              title="Fit graph"
              aria-label="Fit graph"
              @click="workflowGraphRef?.fitView()"
            >
              <Maximize2 class="icon" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div v-if="sectionErrorEntries.length" class="section-alert" role="alert">
          <div class="alert-copy">
            <p class="margin-label">Some data could not be loaded</p>
            <ul class="section-error-list">
              <li v-for="[section, message] in sectionErrorEntries" :key="section">
                <span class="section-key">{{ formatSectionKey(section) }}</span>
                <span class="section-error-text">{{ message }}</span>
              </li>
            </ul>
          </div>
          <button type="button" class="inline-action" @click="retrySections">
            <RefreshCw class="icon" aria-hidden="true" />
            <span>{{ $t('common.retry') }}</span>
          </button>
        </div>

        <div class="graph-stage">
          <div v-if="store?.sectionErrors.value.run" class="stage-overlay">
            <div class="state-card state-card-error" role="alert">
              <div class="state-card-heading">
                <AlertCircle class="state-icon" aria-hidden="true" />
                <div>
                  <h2>Run not available</h2>
                </div>
              </div>
              <p class="state-detail">{{ store.sectionErrors.value.run }}</p>
              <div class="state-actions">
                <button type="button" class="secondary-action" @click="retrySnapshot">
                  <RefreshCw class="icon" aria-hidden="true" />
                  <span>{{ $t('common.retry') }}</span>
                </button>
                <NuxtLink to="/workflows" class="primary-link">
                  <ArrowLeft class="icon" aria-hidden="true" />
                  <span>Back to workflows</span>
                </NuxtLink>
              </div>
            </div>
          </div>

          <div
            v-else-if="!isMounted || !store || (!store.isInitialized.value && store.isLoading.value)"
            class="stage-overlay"
          >
            <div class="skeleton-card" role="status" aria-label="Loading workflow run" aria-busy="true">
              <div class="loading-line w-3/4"></div>
              <div class="loading-line w-1/2"></div>
              <div class="skeleton-grid">
                <div class="loading-block"></div>
                <div class="loading-block"></div>
              </div>
            </div>
          </div>

          <div v-if="store?.isRefreshing.value" class="refresh-stamp" role="status">
            <Loader2 class="icon is-spinning" aria-hidden="true" />
            <span>Refreshing...</span>
          </div>

          <ClientOnly>
            <WorkflowGraph
              ref="workflowGraphRef"
              :nodes="currentNodes"
              :edges="currentEdges"
              :selected-task-id="store?.selectedTaskId.value || null"
              :selected-agent-id="store?.selectedAgentId.value || null"
              @node-click="onNodeClick"
              @edge-click="onEdgeClick"
            />
            <template #fallback>
              <div class="graph-fallback" role="status" aria-live="polite">
                <div class="skeleton-card">
                  <div class="loading-line w-2/3"></div>
                  <div class="skeleton-grid three">
                    <div class="loading-block compact"></div>
                    <div class="loading-block compact"></div>
                    <div class="loading-block compact"></div>
                  </div>
                  <p class="fallback-note">Loading graph…</p>
                </div>
              </div>
            </template>
          </ClientOnly>

          <div v-if="selectedEdgeInfo" class="edge-popover">
            <div class="edge-heading">
              <span>Connection</span>
              <button
                type="button"
                class="edge-close"
                aria-label="Close edge details"
                @click="selectedEdgeInfo = null"
              >✕</button>
            </div>
            <div><span class="edge-label">Source:</span> {{ selectedEdgeInfo.source }}</div>
            <div><span class="edge-label">Target:</span> {{ selectedEdgeInfo.target }}</div>
            <div><span class="edge-label">Kind:</span> {{ selectedEdgeInfo.kind }}</div>
            <div v-if="selectedEdgeInfo.objective">
              <span class="edge-label">Objective:</span> {{ selectedEdgeInfo.objective }}
            </div>
          </div>
        </div>

        <section class="register-drawer" aria-label="Run details">
          <div class="drawer-tabs">
            <button
              type="button"
              class="drawer-tab"
              data-testid="run-tab-activity"
              :aria-pressed="activeBottomTab === 'activity'"
              @click="activeBottomTab = 'activity'; updateQueryParams()"
            >
              <Activity class="icon" aria-hidden="true" />
              <span>{{ $t('workflows.detail.timeline') }}</span>
              <ClientOnly>
                <span class="tab-count">({{ store?.events.value.length || 0 }})</span>
              </ClientOnly>
            </button>

            <button
              type="button"
              class="drawer-tab"
              data-testid="run-tab-logs"
              :aria-pressed="activeBottomTab === 'logs'"
              @click="activeBottomTab = 'logs'; updateQueryParams()"
            >
              <Terminal class="icon" aria-hidden="true" />
              <span>{{ $t('workflows.detail.logs') }}</span>
              <ClientOnly>
                <span class="tab-count">({{ store?.logs.value.length || 0 }})</span>
              </ClientOnly>
            </button>

            <button
              type="button"
              class="drawer-tab"
              data-testid="run-tab-artifacts"
              :aria-pressed="activeBottomTab === 'artifacts'"
              @click="activeBottomTab = 'artifacts'; updateQueryParams()"
            >
              <FileText class="icon" aria-hidden="true" />
              <span>{{ $t('workflows.detail.artifacts') }}</span>
              <ClientOnly>
                <span class="tab-count">({{ store?.artifacts.value.length || 0 }})</span>
              </ClientOnly>
            </button>
          </div>

          <div class="drawer-body">
            <ActivityTimeline
              v-if="activeBottomTab === 'activity'"
              :events="store?.events.value || []"
              @select-task="onSelectTask"
              @select-execution="onSelectExecution"
              @select-artifact="onSelectArtifact"
            />

            <ExecutionLogsViewer
              v-else-if="activeBottomTab === 'logs'"
              :logs="store?.logs.value || []"
              :is-paused="false"
            />

            <ArtifactsViewer
              v-else-if="activeBottomTab === 'artifacts'"
              :artifacts="store?.artifacts.value || []"
              @select-task="onSelectTask"
              @select-execution="onSelectExecution"
            />
          </div>
        </section>
      </div>

      <ExecutionInspector
        :run-id="runId"
        :task="selectedTask"
        :execution="selectedExecution"
        :execution-id="store?.selectedAgentId.value"
        :is-execution-loading="isExecutionLoading"
        :is-execution-not-found="isExecutionNotFound"
        :delegations="store?.delegations.value || []"
        :artifacts="store?.artifacts.value || []"
        :events="store?.events.value || []"
        :is-open="isInspectorOpen"
        @close="isInspectorOpen = false"
        @select-task="onSelectTask"
        @select-execution="onSelectExecution"
        @select-artifact="onSelectArtifact"
      />
    </div>
  </div>
</template>

<style scoped>
.run-page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 56px);
  overflow: hidden;
  background: var(--bg-canvas);
  color: var(--ink-primary);
  border: 1px solid var(--border-hairline);
}
.icon { width: 0.95rem; height: 0.95rem; flex: none; }
.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 2rem;
  min-height: 2rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}
.icon-button:hover {
  border-color: var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-primary);
}
.run-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex: none;
  min-height: 3.6rem;
  padding: 0.5rem 0.85rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-chrome);
}
.run-identity { display: flex; align-items: center; gap: 0.55rem; min-width: 0; }
.identity-text { display: grid; gap: 0.1rem; min-width: 0; }
.run-title-row { display: flex; align-items: center; gap: 0.45rem; min-width: 0; flex-wrap: wrap; }
.run-title-row h1 {
  max-width: 42ch;
  font-size: 0.95rem;
  line-height: 1.25;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--ink-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.run-id {
  margin: 0;
  max-width: 38ch;
  color: var(--ink-muted);
  font: 500 0.6875rem/1.35 var(--font-mono);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.type-stamp,
.status-stamp {
  display: inline-flex;
  align-items: center;
  padding: 0.1rem 0.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font: 600 0.65rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.03em;
  white-space: nowrap;
}
.type-stamp[data-type="dynamic"] { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.type-stamp[data-type="hybrid"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.status-stamp { text-transform: capitalize; }
.status-stamp[data-status="completed"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.status-stamp[data-status="running"] { border-color: var(--accent-blue-border); background: var(--accent-blue-dim); color: var(--accent-blue); }
.status-stamp[data-status="failed"] { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.status-stamp[data-status="cancelled"] { border-color: var(--border-hairline); background: var(--bg-panel); color: var(--ink-muted); }
.status-stamp[data-status="pending"] { border-color: var(--border-hairline); background: var(--bg-panel); color: var(--ink-secondary); }
.run-telemetry { display: flex; align-items: center; gap: 1rem; flex: none; flex-wrap: wrap; justify-content: flex-end; }
.connection-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.2rem 0.45rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font: 600 0.6875rem/1.4 var(--font-mono);
  white-space: nowrap;
  max-width: 20rem;
}
.connection-stamp[data-state="live"] { border-color: var(--accent-teal-border); color: var(--accent-teal); background: var(--accent-teal-dim); }
.connection-stamp[data-state="reconnecting"] { border-color: var(--accent-amber-border); color: var(--accent-amber); background: var(--accent-amber-dim); }
.connection-stamp[data-state="offline"] { border-color: var(--border-hairline); color: var(--ink-muted); background: var(--bg-panel); }
.connection-mark { width: 0.42rem; height: 0.42rem; border-radius: 50%; background: currentColor; flex: none; }
.connection-stamp[data-state="live"] .connection-mark { background: var(--accent-teal); animation: pulse 1.8s ease-in-out infinite; }
.connection-stamp[data-state="reconnecting"] .connection-mark { background: var(--accent-amber); animation: pulse 1.2s ease-in-out infinite; }
.telemetry-item { display: flex; align-items: baseline; gap: 0.3rem; font: 500 0.72rem/1.4 var(--font-mono); color: var(--ink-muted); white-space: nowrap; }
.telemetry-label { text-transform: uppercase; letter-spacing: 0.04em; font-size: 0.65rem; }
.telemetry-value { color: var(--ink-primary); font-weight: 600; }
.telemetry-note { color: var(--ink-muted); }
.phase-value { text-transform: capitalize; max-width: 10rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.estimate-stamp { padding: 0.05rem 0.28rem; border: 1px solid var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); font: 600 0.625rem/1.4 var(--font-mono); text-transform: uppercase; }
.run-body { flex: 1; display: flex; overflow: hidden; min-height: 0; }
.run-workspace { flex: 1; display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
.graph-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex: none; padding: 0.38rem 0.85rem; border-bottom: 1px solid var(--border-hairline); background: var(--bg-panel); }
.mode-tabs { display: flex; align-items: stretch; border: 1px solid var(--border-hairline); border-radius: var(--radius-sm); overflow: hidden; background: var(--bg-canvas); }
.mode-tab { display: inline-flex; align-items: center; gap: 0.35rem; min-height: 2rem; padding: 0.25rem 0.65rem; border: 0; border-right: 1px solid var(--border-hairline); background: transparent; color: var(--ink-muted); font-size: 0.75rem; font-weight: 600; cursor: pointer; }
.mode-tab:last-child { border-right: 0; }
.mode-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.mode-tab[aria-pressed="true"] { background: var(--accent-teal-dim); color: var(--accent-teal); }
.graph-actions { display: flex; align-items: center; gap: 0.2rem; }
.section-alert { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.75rem; flex: none; padding: 0.55rem 0.85rem; border-bottom: 1px solid var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.alert-copy { min-width: 0; }
.margin-label { margin: 0 0 0.2rem; color: var(--accent-teal); font: 600 0.65rem/1.2 var(--font-mono); text-transform: uppercase; letter-spacing: 0.06em; }
.section-alert .margin-label { color: var(--accent-coral); }
.section-error-list { display: grid; gap: 0.15rem; margin: 0; padding: 0; list-style: none; font: 500 0.72rem/1.5 var(--font-mono); }
.section-error-list li { display: flex; gap: 0.4rem; flex-wrap: wrap; min-width: 0; }
.section-key { color: var(--accent-coral); font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; }
.section-error-text { overflow-wrap: anywhere; }
.inline-action { display: inline-flex; align-items: center; gap: 0.35rem; flex: none; min-height: 2rem; padding: 0.25rem 0.6rem; border: 1px solid var(--accent-coral-border); border-radius: var(--radius-sm); background: var(--bg-panel); color: var(--accent-coral); font-size: 0.72rem; font-weight: 600; cursor: pointer; }
.inline-action:hover { background: var(--bg-elevated); }
.graph-stage {
  position: relative;
  flex: 1;
  min-height: 0;
  background: var(--bg-canvas);
  background-image: radial-gradient(var(--border-hairline) 1px, transparent 1px);
  background-size: 20px 20px;
}
.stage-overlay { position: absolute; inset: 0; z-index: 20; display: grid; place-items: center; padding: 1rem; background: var(--bg-canvas); }
.state-card {
  width: min(100%, 32rem);
  display: grid;
  gap: 0.65rem;
  padding: 1.15rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.state-card-heading { display: flex; align-items: center; gap: 0.55rem; }
.state-card h2 { margin: 0; font-size: 1.05rem; line-height: 1.25; font-weight: 600; color: var(--ink-primary); }
.state-icon { width: 1.15rem; height: 1.15rem; flex: none; color: var(--accent-coral); }
.state-detail { margin: 0; color: var(--accent-coral); font: 500 0.75rem/1.55 var(--font-mono); overflow-wrap: anywhere; }
.state-actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.15rem; }
.secondary-action { display: inline-flex; align-items: center; gap: 0.35rem; min-height: 2.2rem; padding: 0.3rem 0.65rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-sm); background: var(--bg-canvas); color: var(--ink-primary); font-size: 0.75rem; font-weight: 600; cursor: pointer; }
.secondary-action:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.primary-link { display: inline-flex; align-items: center; gap: 0.35rem; min-height: 2.2rem; padding: 0.3rem 0.75rem; border: 1px solid var(--accent-teal); border-radius: var(--radius-sm); background: var(--accent-teal); color: var(--accent-teal-ink); font-size: 0.75rem; font-weight: 650; text-decoration: none; }
.primary-link:hover { filter: brightness(1.06); }
.skeleton-card { width: min(100%, 28rem); display: grid; gap: 0.7rem; padding: 1rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-md); background: var(--bg-panel); }
.skeleton-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }
.skeleton-grid.three { grid-template-columns: repeat(3, 1fr); }
.loading-line,
.loading-block { background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%); background-size: 200% 100%; animation: loading-sweep 1.4s ease-in-out infinite; border-radius: var(--radius-sm); }
.loading-line { height: 0.65rem; }
.loading-block { height: 3.5rem; border: 1px solid var(--border-hairline); }
.loading-block.compact { height: 2.6rem; }
.refresh-stamp { position: absolute; top: 0.65rem; right: 0.65rem; z-index: 20; display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.25rem 0.5rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-xs); background: var(--bg-panel); color: var(--ink-muted); font: 500 0.6875rem/1.3 var(--font-mono); pointer-events: none; }
.graph-fallback { position: absolute; inset: 0; display: grid; place-items: center; padding: 1rem; }
.fallback-note { margin: 0; color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.edge-popover { position: absolute; top: 0.8rem; left: 0.8rem; z-index: 20; display: grid; gap: 0.25rem; max-width: 22rem; padding: 0.6rem 0.75rem; border: 1px solid var(--border-strong); border-radius: var(--radius-md); background: var(--bg-panel); box-shadow: 0 8px 24px rgb(15 23 42 / 0.12); font: 500 0.72rem/1.5 var(--font-mono); color: var(--ink-primary); }
.edge-heading { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding-bottom: 0.25rem; border-bottom: 1px solid var(--border-hairline); color: var(--ink-muted); font-size: 0.65rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; }
.edge-close { display: inline-flex; align-items: center; justify-content: center; width: 1.4rem; height: 1.4rem; border: 1px solid transparent; background: transparent; color: var(--ink-muted); font-size: 0.75rem; cursor: pointer; }
.edge-close:hover { border-color: var(--border-hairline); color: var(--ink-primary); }
.edge-label { color: var(--ink-muted); }
.register-drawer { display: flex; flex-direction: column; flex: none; height: 16rem; border-top: 1px solid var(--border-hairline); background: var(--bg-panel); }
.drawer-tabs { display: flex; align-items: center; gap: 0.15rem; flex: none; padding: 0 0.55rem; border-bottom: 1px solid var(--border-hairline); background: var(--bg-chrome); overflow-x: auto; }
.drawer-tab { display: inline-flex; align-items: center; gap: 0.35rem; min-height: 2.35rem; padding: 0.3rem 0.6rem; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--ink-muted); font-size: 0.75rem; font-weight: 600; white-space: nowrap; cursor: pointer; }
.drawer-tab:hover { color: var(--ink-primary); }
.drawer-tab[aria-pressed="true"] { border-bottom-color: var(--accent-teal); color: var(--accent-teal); }
.tab-count { color: var(--ink-muted); font: 500 0.6875rem/1.3 var(--font-mono); }
.drawer-body { flex: 1; min-height: 0; overflow-y: auto; padding: 0.75rem 0.85rem; }
.is-spinning { animation: spin 1s linear infinite; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.run-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
@keyframes loading-sweep { 0% { background-position: 100% 0; } 100% { background-position: -100% 0; } }
@media (min-width: 640px) {
  .register-drawer { height: 18rem; }
}
@media (max-width: 900px) {
  .telemetry-phase { display: none; }
  .run-id { max-width: 26ch; }
}
@media (max-width: 760px) {
  .run-page { height: auto; min-height: calc(100vh - 56px); overflow: visible; }
  .run-body { flex-direction: column; overflow: visible; }
  .run-workspace { overflow: visible; }
  .graph-stage { flex: none; height: 22rem; min-height: 22rem; }
  .run-telemetry { display: none; }
  .register-drawer { height: 18rem; }
  .run-title-row h1 { white-space: normal; max-width: none; }
}
@media (max-width: 560px) {
  .run-header { align-items: flex-start; }
  .run-title-row h1 { font-size: 0.88rem; }
  .mode-tab, .icon-button, .drawer-tab, .inline-action, .secondary-action, .primary-link { min-height: 44px; }
  .icon-button { min-width: 44px; }
  .drawer-tabs { padding: 0 0.25rem; }
  .graph-toolbar { padding: 0.3rem 0.45rem; }
  .register-drawer { height: 18rem; }
}
@media (prefers-reduced-motion: reduce) {
  .loading-line, .loading-block, .is-spinning, .connection-mark { animation: none; }
}
</style>
