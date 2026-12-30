<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  X,
  Wrench,
  ExternalLink,
  Loader2,
  FileText,
  DollarSign,
} from 'lucide-vue-next'
import type {
  WorkflowTask,
  AgentExecution,
  ToolInvocation,
  Delegation,
  Artifact,
  WorkflowEvent,
} from '~/models/generated/workflows.v1'
import { useWorkflowService } from '~/services/workflow.service'
import AgentStepFeed from '~/components/workflow/AgentStepFeed.vue'

const props = withDefaults(
  defineProps<{
    runId: string
    task: WorkflowTask | null
    execution: AgentExecution | null
    executionId?: string | null
    isExecutionLoading?: boolean
    isExecutionNotFound?: boolean
    delegations: Delegation[]
    artifacts: Artifact[]
    events?: WorkflowEvent[]
    isOpen: boolean
  }>(),
  {
    executionId: null,
    isExecutionLoading: false,
    isExecutionNotFound: false,
    events: () => [],
  }
)
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'select-task', taskId: string): void
  (e: 'select-execution', executionId: string): void
  (e: 'select-artifact', artifactId: string): void
}>()

const workflowService = useWorkflowService()
const tools = ref<ToolInvocation[]>([])
const toolsCursor = ref<string | null>(null)
const isLoadingTools = ref(false)
const selectedTool = ref<ToolInvocation | null>(null)
const toolOutputContent = ref<string>('')
const toolOutputHasMore = ref(false)
const toolOutputOffset = ref(0)
const isLoadingToolOutput = ref(false)

/**
 * Load tool invocations for the inspected execution, optionally resetting the
 * cursor and list to fetch the first page.
 *
 * No-op (clearing tools) when no execution is selected. Failures are logged;
 * loading state is always cleared.
 *
 * @param reset When `true`, start from the first page and replace the list;
 *   when `false`, append the next page using the stored cursor.
 * @returns Promise that resolves when loading finishes.
 */
const loadToolsForExecution = async (reset = true) => {
  if (!props.execution?.id) {
    tools.value = []
    return
  }
  if (reset) {
    toolsCursor.value = null
    tools.value = []
  }
  isLoadingTools.value = true
  try {
    const res = await workflowService.getAgentTools(props.runId, props.execution.id, {
      cursor: toolsCursor.value || undefined,
      limit: 10,
    })
    if (reset) {
      tools.value = res.items
    } else {
      tools.value = [...tools.value, ...res.items]
    }
    toolsCursor.value = res.next_cursor || null
  } catch (err) {
    console.warn('[ExecutionInspector] Failed to load tools:', err)
  } finally {
    isLoadingTools.value = false
  }
}

watch(
  () => props.execution?.id,
  () => {
    selectedTool.value = null
    toolOutputContent.value = ''
    loadToolsForExecution(true)
  },
  { immediate: true }
)

/**
 * Select a tool invocation and load the first chunk of its output.
 *
 * Seeds the output panel with the invocation's summary, then replaces it with
 * the fetched content (up to 2000 bytes) and tracks the byte offset for
 * subsequent pages. Failures keep the summary visible and are logged.
 *
 * @param tool Invocation to select.
 * @returns Promise that resolves when the first output chunk is loaded.
 */
const selectTool = async (tool: ToolInvocation) => {
  selectedTool.value = tool
  toolOutputContent.value = tool.output_summary || ''
  toolOutputOffset.value = 0
  toolOutputHasMore.value = false

  isLoadingToolOutput.value = true
  try {
    const res = await workflowService.getToolOutput(props.runId, tool.id, {
      offset: 0,
      limit: 2000,
    })
    toolOutputContent.value = res.content
    toolOutputHasMore.value = res.has_more
    toolOutputOffset.value = res.offset + new TextEncoder().encode(res.content).byteLength
  } catch (err) {
    console.warn('[ExecutionInspector] Failed to load tool output:', err)
  } finally {
    isLoadingToolOutput.value = false
  }
}

/**
 * Append the next chunk of the selected tool's output.
 *
 * No-op when no tool is selected, no more output exists, or a load is already
 * in flight. Progress is tracked by UTF-8 byte offset, not character count.
 *
 * @returns Promise that resolves when the chunk request finishes.
 */
const loadMoreToolOutput = async () => {
  if (!selectedTool.value || !toolOutputHasMore.value || isLoadingToolOutput.value) return
  isLoadingToolOutput.value = true
  try {
    const res = await workflowService.getToolOutput(props.runId, selectedTool.value.id, {
      offset: toolOutputOffset.value,
      limit: 2000,
    })
    toolOutputContent.value += res.content
    toolOutputHasMore.value = res.has_more
    toolOutputOffset.value = res.offset + new TextEncoder().encode(res.content).byteLength
  } catch (err) {
    console.warn('[ExecutionInspector] Failed to load more tool output:', err)
  } finally {
    isLoadingToolOutput.value = false
  }
}

/**
 * Artifacts belonging to the inspected execution, matched by
 * `agent_execution_id` or by the execution's `artifact_ids` list. Empty when no
 * execution is selected.
 */
const associatedArtifacts = computed(() => {
  if (!props.execution) return []
  return props.artifacts.filter(
    (a) => a.agent_execution_id === props.execution?.id || props.execution?.artifact_ids?.includes(a.id)
  )
})

/**
 * Format a duration for the inspector.
 *
 * @param ms Duration in milliseconds; falsy values yield `null`.
 * @returns Whole milliseconds below one second, otherwise seconds with two
 *   decimals (e.g. `1.50s`), or `null`.
 */
const formatDuration = (ms?: number | null) => {
  if (!ms) return null
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(2)}s`
}

/**
 * Pretty-print a value as indented JSON for the raw-output panel.
 *
 * @param val Any value; strings pass through unchanged.
 * @returns Indented JSON, or `String(val)` when serialization fails.
 */
const formatJson = (val: unknown) => {
  if (typeof val === 'string') return val
  try {
    return JSON.stringify(val, null, 2)
  } catch {
    return String(val)
  }
}
</script>

<template>
  <aside
    v-if="isOpen"
    data-testid="execution-inspector"
    class="inspector-sheet w-full lg:w-[450px] shrink-0 border-l border-[var(--border-hairline)] bg-[var(--bg-panel)] flex flex-col h-full overflow-hidden z-30"
  >

    <div class="p-4 border-b border-[var(--border-hairline)] flex items-center justify-between gap-3 shrink-0 bg-[var(--bg-chrome)]">
      <div class="min-w-0">
        <div class="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-muted)]">
          {{ (execution || isExecutionLoading || isExecutionNotFound || executionId) ? 'Run details' : 'Task details' }}
        </div>
        <div class="text-sm font-semibold text-[var(--ink-primary)] truncate">
          {{ execution?.agent_id || task?.name || executionId || 'Details' }}
        </div>
      </div>
      <button
        type="button"
        class="p-1.5 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] hover:bg-[var(--bg-elevated)] transition-colors"
        @click="emit('close')"
      >
        <X class="w-4 h-4" />
      </button>
    </div>

    <div class="flex-1 overflow-y-auto p-4 space-y-6 text-sm">

      <section v-if="task" class="space-y-3">
        <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono">
          Task
        </div>
        <div class="p-3 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Task ID</span>
            <span class="font-mono text-xs font-medium text-[var(--ink-secondary)]">{{ task.id }}</span>
          </div>
          <div v-if="task.task_type" class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Task type</span>
            <span class="font-mono text-xs font-medium text-[var(--ink-secondary)]">{{ task.task_type }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Status</span>
            <span class="font-mono text-xs capitalize text-[var(--ink-secondary)]">{{ task.status }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Assigned to</span>
            <span class="font-mono text-xs text-[var(--accent-teal)]">{{ task.assigned_agent }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Attempt</span>
            <span class="font-mono text-xs text-[var(--ink-secondary)]">{{ task.attempt || 1 }}</span>
          </div>
          <div v-if="task.error" class="p-2 bg-[var(--accent-coral-dim)] border border-[var(--accent-coral-border)] rounded-[var(--radius-sm)] text-xs text-[var(--accent-coral)] font-mono">
            {{ task.error }}
          </div>
        </div>
      </section>

      <section v-if="isExecutionNotFound" class="space-y-4">
        <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono">
          Agent execution
        </div>
        <div class="p-6 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] text-center space-y-2">
          <div class="text-xs font-semibold text-[var(--ink-primary)]">Run not found</div>
          <p class="text-xs text-[var(--ink-muted)] font-mono">{{ executionId }}</p>
        </div>
      </section>

      <section v-else-if="isExecutionLoading && !execution" class="space-y-4">
        <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono">
          Agent execution
        </div>
        <div class="p-4 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-xs text-[var(--ink-muted)]">Run ID</span>
            <span class="font-mono text-xs text-[var(--ink-secondary)] font-medium">{{ executionId }}</span>
          </div>
          <div class="wb-skeleton h-4 w-3/4"></div>
          <div class="wb-skeleton h-4 w-1/2"></div>
          <div class="wb-skeleton h-12 w-full"></div>
        </div>
      </section>

      <section v-else-if="execution" class="space-y-4">
        <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono">
          Agent execution
        </div>
        <div class="p-3 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] space-y-2 text-xs">
          <div class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Run ID</span>
            <span class="font-mono font-medium text-[var(--ink-secondary)]">{{ execution.id }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Agent role</span>
            <span class="font-mono text-[var(--accent-teal)] font-medium">{{ execution.agent_id }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Status</span>
            <span class="font-mono capitalize font-medium text-[var(--ink-primary)]">{{ execution.status }}</span>
          </div>
          <div v-if="execution.model_name" class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Model</span>
            <span class="font-mono text-[var(--ink-secondary)]">{{ execution.model_name }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Delegation depth</span>
            <span class="font-mono text-[var(--ink-secondary)]">{{ execution.delegation_depth }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Retries</span>
            <span class="font-mono text-[var(--ink-secondary)]">{{ execution.retries }}</span>
          </div>
          <div v-if="execution.parent_execution_id" class="flex items-center justify-between">
            <span class="text-[var(--ink-muted)]">Parent agent</span>
            <button
              type="button"
              class="font-mono text-[var(--accent-teal)] hover:underline flex items-center gap-1"
              @click="emit('select-execution', execution.parent_execution_id!)"
            >
              <span>{{ execution.parent_execution_id }}</span>
              <ExternalLink class="w-3 h-3" />
            </button>
          </div>
        </div>

        <div v-if="execution.objective" class="space-y-1">
          <div class="text-xs text-[var(--ink-muted)] font-medium">Objective</div>
          <div class="p-2.5 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] text-xs leading-relaxed text-[var(--ink-secondary)]">
            {{ execution.objective }}
          </div>
        </div>

        <div v-if="execution.public_summary" class="space-y-1">
          <div class="text-xs text-[var(--ink-muted)] font-medium">Summary</div>
          <div class="p-2.5 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)] text-xs leading-relaxed text-[var(--ink-secondary)]">
            {{ execution.public_summary }}
          </div>
        </div>

        <div class="space-y-2">
          <div class="text-xs font-medium text-[var(--ink-muted)] flex items-center gap-1.5">
            <DollarSign class="w-3.5 h-3.5 text-[var(--ink-muted)]" />
            <span>Usage and limits</span>
          </div>
          <div class="grid grid-cols-2 gap-2 text-[11px] font-mono">
            <div class="p-2 bg-[var(--bg-canvas)] border border-[var(--border-hairline)] rounded-[var(--radius-sm)]">
              <span class="text-[var(--ink-muted)] block">Model calls</span>
              <span class="font-semibold text-[var(--ink-primary)]">
                {{ execution.budgets_used?.model_calls || 0 }} / {{ execution.budgets?.model_calls || '∞' }}
              </span>
            </div>
            <div class="p-2 bg-[var(--bg-canvas)] border border-[var(--border-hairline)] rounded-[var(--radius-sm)]">
              <span class="text-[var(--ink-muted)] block">Tool calls</span>
              <span class="font-semibold text-[var(--ink-primary)]">
                {{ execution.budgets_used?.tool_calls || 0 }} / {{ execution.budgets?.tool_calls || '∞' }}
              </span>
            </div>
            <div class="p-2 bg-[var(--bg-canvas)] border border-[var(--border-hairline)] rounded-[var(--radius-sm)]">
              <span class="text-[var(--ink-muted)] block">Tokens in</span>
              <span class="font-semibold text-[var(--ink-primary)]">
                {{ execution.budgets_used?.tokens_in || 0 }} / {{ execution.budgets?.tokens_in || '∞' }}
              </span>
            </div>
            <div class="p-2 bg-[var(--bg-canvas)] border border-[var(--border-hairline)] rounded-[var(--radius-sm)]">
              <span class="text-[var(--ink-muted)] block">Tokens out</span>
              <span class="font-semibold text-[var(--ink-primary)]">
                {{ execution.budgets_used?.tokens_out || 0 }} / {{ execution.budgets?.tokens_out || '∞' }}
              </span>
            </div>
          </div>
        </div>

        <div class="space-y-2">
          <AgentStepFeed
            :execution-id="execution.id"
            :events="events"
            @select-execution="(id) => emit('select-execution', id)"
          />
        </div>

        <div class="space-y-2">
          <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono flex items-center justify-between">
            <div class="flex items-center gap-1.5">
              <Wrench class="w-3.5 h-3.5 text-[var(--ink-muted)]" />
              <span>Tool calls ({{ tools.length }})</span>
            </div>
            <span v-if="isLoadingTools" class="text-[10px] text-[var(--ink-muted)] flex items-center gap-1">
              <Loader2 class="w-3 h-3 animate-spin" />
              Loading...
            </span>
          </div>

          <div v-if="tools.length === 0 && !isLoadingTools" class="text-xs text-[var(--ink-muted)] italic p-3 bg-[var(--bg-canvas)] rounded-[var(--radius-sm)] border border-[var(--border-hairline)]">
            No tool calls recorded for this run.
          </div>

          <div v-else class="space-y-2">
            <div
              v-for="tool in tools"
              :key="tool.id"
              class="border rounded-[var(--radius-sm)] p-2.5 transition-colors cursor-pointer"
              :class="selectedTool?.id === tool.id ? 'border-[var(--accent-teal)] bg-[var(--accent-teal-dim)]' : 'border-[var(--border-hairline)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-elevated)]'"
              data-testid="tool-invocation-row"
              @click="selectTool(tool)"
            >
              <div class="flex items-center justify-between text-xs">
                <span class="font-mono font-semibold text-[var(--ink-primary)]">{{ tool.tool_name }}</span>
                <span class="font-mono text-[10px] px-1.5 py-0.5 rounded-[var(--radius-xs)] border capitalize" :class="tool.status === 'completed' ? 'bg-[var(--accent-teal-dim)] text-[var(--accent-teal)] border-[var(--accent-teal-border)]' : 'bg-[var(--bg-chrome)] text-[var(--ink-secondary)] border-[var(--border-hairline)]'">
                  {{ tool.status }}
                </span>
              </div>
              <div class="flex items-center gap-3 text-[10px] font-mono text-[var(--ink-muted)] mt-1">
                <span>{{ formatDuration(tool.duration_ms) || '0ms' }}</span>
                <span>{{ tool.started_at }}</span>
              </div>
            </div>

            <button
              v-if="toolsCursor"
              type="button"
              class="w-full py-1 text-xs text-[var(--accent-teal)] hover:underline flex items-center justify-center gap-1"
              :disabled="isLoadingTools"
              @click="loadToolsForExecution(false)"
            >
              <Loader2 v-if="isLoadingTools" class="w-3 h-3 animate-spin" />
              <span>Load more tools</span>
            </button>
          </div>

          <div v-if="selectedTool" class="mt-4 p-3 border border-[var(--accent-teal-border)] rounded-[var(--radius-sm)] bg-[var(--bg-canvas)] space-y-3">
            <div class="text-xs font-semibold text-[var(--ink-primary)] flex items-center justify-between">
              <span>Tool: {{ selectedTool.tool_name }}</span>
              <span class="text-[10px] font-mono text-[var(--ink-muted)]">{{ selectedTool.id }}</span>
            </div>

            <div class="space-y-1">
              <span class="text-[10px] uppercase font-mono text-[var(--ink-muted)]">Input</span>
              <pre class="p-2 bg-[var(--bg-terminal)] border border-[var(--border-hairline)] text-[var(--ink-primary)] rounded-[var(--radius-xs)] text-[11px] font-mono overflow-x-auto max-h-36 leading-relaxed">{{ formatJson(selectedTool.sanitized_input) }}</pre>
            </div>

            <div class="space-y-1">
              <div class="flex items-center justify-between">
                <span class="text-[10px] uppercase font-mono text-[var(--ink-muted)]">Output</span>
                <button
                  v-if="toolOutputHasMore"
                  type="button"
                  class="text-[10px] text-[var(--accent-teal)] hover:underline flex items-center gap-1"
                  :disabled="isLoadingToolOutput"
                  @click="loadMoreToolOutput"
                >
                  <Loader2 v-if="isLoadingToolOutput" class="w-2.5 h-2.5 animate-spin" />
                  <span>Load more output</span>
                </button>
              </div>
              <pre class="p-2 bg-[var(--bg-terminal)] border border-[var(--border-hairline)] text-[var(--ink-primary)] rounded-[var(--radius-xs)] text-[11px] font-mono overflow-x-auto max-h-48 leading-relaxed whitespace-pre-wrap">{{ toolOutputContent }}</pre>
            </div>

            <div v-if="selectedTool.error" class="p-2 bg-[var(--accent-coral-dim)] border border-[var(--accent-coral-border)] rounded-[var(--radius-xs)] text-xs text-[var(--accent-coral)] font-mono">
              {{ selectedTool.error }}
            </div>
          </div>
        </div>

        <div v-if="associatedArtifacts.length > 0" class="space-y-2">
          <div class="text-xs font-semibold text-[var(--ink-muted)] uppercase tracking-wider font-mono flex items-center gap-1.5">
            <FileText class="w-3.5 h-3.5 text-[var(--ink-muted)]" />
            <span>Artifacts ({{ associatedArtifacts.length }})</span>
          </div>
          <div class="space-y-1.5">
            <div
              v-for="art in associatedArtifacts"
              :key="art.id"
              class="p-2 border border-[var(--border-hairline)] rounded-[var(--radius-sm)] bg-[var(--bg-canvas)] flex items-center justify-between text-xs"
            >
              <div class="truncate min-w-0 mr-2">
                <div class="font-medium text-[var(--ink-primary)] truncate">{{ art.title }}</div>
                <div class="font-mono text-[10px] text-[var(--ink-muted)]">{{ art.type }}</div>
              </div>
              <button
                type="button"
                class="text-[var(--accent-teal)] hover:underline font-mono text-[11px] shrink-0"
                @click="emit('select-artifact', art.id)"
              >
                Inspect
              </button>
            </div>
          </div>
        </div>
      </section>
    </div>
  </aside>
</template>

<style scoped>
@media (max-width: 760px) {
  .inspector-sheet {
    position: fixed;
    inset: 0;
    width: 100vw;
    height: 100vh;
    z-index: 70;
    border-left: 0;
  }
}
</style>
