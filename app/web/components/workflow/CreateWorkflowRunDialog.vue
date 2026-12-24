<script setup lang="ts">
import { ref, watch } from 'vue'
import { watchDebounced } from '@vueuse/core'
import { X, Play, Loader2, Sparkles, Workflow } from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'
import type { CreateWorkflowRunPayload } from '~/services/workflow.service'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'

const props = defineProps<{
  isOpen: boolean
  error?: string | null
  submitting?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'create', payload: CreateWorkflowRunPayload): void
}>()

const { listWorkspacesPage } = useInterviewService()
const workspaces = ref<WorkspaceResponse[]>([])
const workspaceSearch = ref('')
const workspaceCursor = ref<string | undefined>()
const workspaceLoading = ref(false)
const workspaceError = ref<string | null>(null)
let workspaceLoadGeneration = 0

const selectedType = ref<'hybrid' | 'static' | 'dynamic'>('hybrid')
const workflowId = ref('interview-preparation-hybrid')
const selectedWorkspaceId = ref<string>('')
const isSubmitting = ref(false)
const validationError = ref<string | null>(null)
/**
 * Load a page of selectable workspaces, optionally appending the next page.
 *
 * A generation counter discards responses from superseded searches; failures
 * set `workspaceError`, and the loading flag is only cleared by the current
 * generation.
 *
 * @param append When `true`, continue from the stored cursor (no-op without
 *   one); when `false`, clear the list, cursor, and error first.
 * @returns Promise that resolves when the request and state updates finish.
 */
const loadWorkspacePage = async (append = false) => {
  const cursor = append ? workspaceCursor.value : undefined
  if (append && !cursor) return
  if (!append) {
    workspaces.value = []
    workspaceCursor.value = undefined
    workspaceError.value = null
  }
  const generation = ++workspaceLoadGeneration
  workspaceLoading.value = true
  try {
    const page = await listWorkspacesPage({
      limit: 20,
      ...(workspaceSearch.value.trim() ? { q: workspaceSearch.value.trim() } : {}),
      ...(cursor ? { cursor } : {}),
    })
    if (generation !== workspaceLoadGeneration) return
    workspaces.value = append ? [...workspaces.value, ...page.items] : page.items
    workspaceCursor.value = page.next_cursor ?? undefined
  } catch {
    if (generation === workspaceLoadGeneration) {
      workspaceError.value = 'Failed to load workspaces.'
    }
  } finally {
    if (generation === workspaceLoadGeneration) workspaceLoading.value = false
  }
}

watch(
  () => props.isOpen,
  (isOpen) => {
    if (isOpen) {
      workspaceSearch.value = ''
      selectedWorkspaceId.value = ''
      void loadWorkspacePage()
    }
  }
)
watchDebounced(
  workspaceSearch,
  () => {
    selectedWorkspaceId.value = ''
    void loadWorkspacePage()
  },
  { debounce: 250, maxWait: 500 }
)

/**
 * Switch the workflow type and point the workflow ID at the matching preset.
 *
 * @param type Selected workflow kind.
 */
const handleTypeChange = (type: 'hybrid' | 'static' | 'dynamic') => {
  selectedType.value = type
  if (type === 'hybrid') {
    workflowId.value = 'interview-preparation-hybrid'
  } else if (type === 'static') {
    workflowId.value = 'interview-preparation-static'
  } else {
    workflowId.value = 'interview-preparation-dynamic'
  }
}

/**
 * Format a date string for display in the workspace list.
 *
 * @param dateStr Optional date string; falsy values yield an empty string.
 * @returns Locale-formatted date (`Invalid Date` when unparsable).
 */
const formatDate = (dateStr?: string) => {
  if (!dateStr) return ''
  return new Date(dateStr).toLocaleDateString()
}

/**
 * Validate the selection and emit a create request for a new workflow run.
 *
 * Requires a workspace; while a submission is in flight, repeated calls are
 * ignored. The parent owns the actual request, so this resolves immediately
 * after emitting (or after setting a validation error).
 */
const handleSubmit = async () => {
  validationError.value = null
  if (!selectedWorkspaceId.value) {
    validationError.value = 'Select a workspace to start the run.'
    return
  }

  if (isSubmitting.value) return
  isSubmitting.value = true

  const payload: CreateWorkflowRunPayload = {
    workflow_id: workflowId.value.trim(),
    workspace_id: selectedWorkspaceId.value,
  }

  emit('create', payload)
  isSubmitting.value = false
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4"
    role="dialog"
    aria-modal="true"
    @click.self="emit('close')"
  >
    <div class="bg-[var(--bg-panel)] border border-[var(--border-hairline)] rounded-[var(--radius-md)] shadow-xl max-w-lg w-full overflow-hidden">
      <div class="p-4 border-b border-[var(--border-hairline)] flex items-center justify-between bg-[var(--bg-chrome)]">
        <div class="flex items-center gap-2">
          <Workflow class="w-4 h-4 text-[var(--accent-teal)]" />
          <h2 class="text-sm font-semibold text-[var(--ink-primary)]">
            New workflow run
          </h2>
        </div>
        <button
          type="button"
          class="p-1 text-[var(--ink-muted)] hover:text-[var(--ink-primary)] rounded-[var(--radius-sm)]"
          @click="emit('close')"
        >
          <X class="w-4 h-4" />
        </button>
      </div>

      <form class="p-5 space-y-4" @submit.prevent="handleSubmit">
        <div v-if="validationError || props.error" role="alert" class="p-2.5 rounded-[var(--radius-sm)] bg-[var(--accent-coral-dim)] border border-[var(--accent-coral-border)] text-xs text-[var(--accent-coral)] font-medium">
          {{ validationError || props.error }}
        </div>

        <div class="space-y-1.5">
          <label class="block text-xs font-medium text-[var(--ink-secondary)]">
            Target workspace
          </label>
          <AppSearchInput
            v-model="workspaceSearch"
            placeholder="Search company or role"
            class="mb-2"
          />
          <p v-if="workspaceLoading && !workspaces.length" class="py-2 text-xs text-[var(--ink-muted)]">
            Loading workspaces…
          </p>
          <p v-else-if="workspaceError && !workspaces.length" class="py-2 text-xs text-[var(--accent-coral)]">
            {{ workspaceError }}
          </p>
          <p v-else-if="!workspaces.length" class="py-2 text-xs text-[var(--ink-muted)]">
            No workspaces match this search.
            <NuxtLink to="/interviews/new" class="text-[var(--accent-teal)] underline" @click="emit('close')">Create a workspace</NuxtLink>.
          </p>
          <select
            v-else
            v-model="selectedWorkspaceId"
            required
            class="wb-select font-mono"
          >
            <option value="" disabled>Select a workspace...</option>
            <option v-for="ws in workspaces" :key="ws.id" :value="ws.id">
              {{ ws.company_name }} · {{ ws.role_title }}{{ ws.created_at ? ` · ${formatDate(ws.created_at)}` : '' }}
            </option>
          </select>
          <button
            v-if="workspaceCursor"
            type="button"
            class="mt-2 text-xs font-medium text-[var(--accent-teal)] hover:underline disabled:opacity-50"
            :disabled="workspaceLoading"
            @click="loadWorkspacePage(true)"
          >
            {{ workspaceLoading ? 'Loading…' : 'Load more workspaces' }}
          </button>
        </div>

        <div class="space-y-1.5">
          <label class="block text-xs font-medium text-[var(--ink-secondary)]">
            Run type
          </label>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <button
              type="button"
              class="p-3 border rounded-[var(--radius-sm)] text-left transition-colors flex flex-col gap-1"
              :class="selectedType === 'hybrid' ? 'border-[var(--accent-teal)] bg-[var(--accent-teal-dim)]' : 'border-[var(--border-hairline)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)]'"
              @click="handleTypeChange('hybrid')"
            >
              <div class="flex items-center gap-1">
                <Sparkles class="w-3.5 h-3.5 text-[var(--accent-teal)]" />
                <span class="text-xs font-semibold text-[var(--ink-primary)]">Hybrid</span>
              </div>
              <span class="text-[11px] text-[var(--ink-muted)] leading-tight">Adaptive research with structured deliverables.</span>
            </button>

            <button
              type="button"
              class="p-3 border rounded-[var(--radius-sm)] text-left transition-colors flex flex-col gap-1"
              :class="selectedType === 'static' ? 'border-[var(--accent-teal)] bg-[var(--accent-teal-dim)]' : 'border-[var(--border-hairline)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)]'"
              @click="handleTypeChange('static')"
            >
              <span class="text-xs font-semibold text-[var(--ink-primary)]">Standard</span>
              <span class="text-[11px] text-[var(--ink-muted)] leading-tight">Runs the same steps in a fixed order.</span>
            </button>

            <button
              type="button"
              class="p-3 border rounded-[var(--radius-sm)] text-left transition-colors flex flex-col gap-1"
              :class="selectedType === 'dynamic' ? 'border-[var(--accent-teal)] bg-[var(--accent-teal-dim)]' : 'border-[var(--border-hairline)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)]'"
              @click="handleTypeChange('dynamic')"
            >
              <div class="flex items-center gap-1">
                <Sparkles class="w-3.5 h-3.5 text-[var(--accent-amber)]" />
                <span class="text-xs font-semibold text-[var(--ink-primary)]">Adaptive</span>
              </div>
              <span class="text-[11px] text-[var(--ink-muted)] leading-tight">Adjusts the plan as the run goes.</span>
            </button>
          </div>
        </div>

        <div class="pt-3 border-t border-[var(--border-hairline)] flex items-center justify-end gap-2">
          <button
            type="button"
            class="wb-btn wb-btn-secondary"
            @click="emit('close')"
          >
            Cancel
          </button>
          <button
            type="submit"
            :disabled="isSubmitting"
            class="wb-btn wb-btn-primary"
          >
            <Loader2 v-if="isSubmitting" class="w-3.5 h-3.5 animate-spin" />
            <Play v-else class="w-3.5 h-3.5" />
            <span>Start run</span>
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
