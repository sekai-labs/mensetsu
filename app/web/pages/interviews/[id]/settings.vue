<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useWorkspaceShell } from '~/composables/useWorkspaceShell'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import AppButton from '~/components/ui/AppButton.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { updateWorkspaceObjective } = useInterviewService()

// Workspace data comes from the layout so this page does not fetch it again.
const workspaceShell = useWorkspaceShell()
const ws = workspaceShell.workspace
const pending = workspaceShell.workspacePending
const error = workspaceShell.workspaceError
const refresh = workspaceShell.refreshWorkspace

const objective = ref('')
const savedObjective = ref('')
const syncedWorkspaceId = ref('')
const isSaving = ref(false)
const saveError = ref('')
const saveSuccess = ref(false)

watch(
  () => [ws.value, workspaceId.value] as const,
  ([workspace, id]) => {
    if (!workspace) return
    // Background refreshes (progress SSE) must not overwrite unsaved edits for
    // the workspace the user is already editing.
    if (syncedWorkspaceId.value === id && objective.value.trim() !== savedObjective.value.trim()) return
    objective.value = workspace.current_objective ?? ''
    savedObjective.value = objective.value
    syncedWorkspaceId.value = id
  },
  { immediate: true }
)

/**
 * Objective textarea input handler: dismisses the saved banner and clears any
 * stale error so status messages reflect the current edit.
 */
const handleObjectiveInput = () => {
  saveSuccess.value = false
  if (saveError.value) saveError.value = ''
}

/** True when the editor differs from the last saved objective after trimming. */
const isDirty = computed(() => objective.value.trim() !== savedObjective.value.trim())
/** True when the objective is non-blank, changed and no save request is in flight. */
const canSave = computed(() => isDirty.value && objective.value.trim().length > 0 && !isSaving.value)

/** Reverts the editor to the last saved objective and clears save messages. */
const handleReset = () => {
  objective.value = savedObjective.value
  saveError.value = ''
  saveSuccess.value = false
}

/**
 * Persists the edited research objective for the current workspace.
 * No-op unless {@link canSave}. On success syncs both editor and saved value
 * from the API response, shows the success banner and refreshes the workspace;
 * failures surface the API message in `saveError`. `isSaving` always resets.
 */
const handleSave = async () => {
  if (!canSave.value) return
  isSaving.value = true
  saveError.value = ''
  saveSuccess.value = false
  try {
    const response = await updateWorkspaceObjective(workspaceId.value, objective.value.trim())
    savedObjective.value = response.current_objective
    objective.value = response.current_objective
    saveSuccess.value = true
    await refresh()
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      saveError.value = apiErr.data?.error?.message || apiErr.message || 'Failed to save research focus.'
    } else {
      saveError.value = 'Failed to save research focus.'
    }
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="wb-page settings-page">
    <header class="wb-page-header">
      <div>
        <h1>Workspace Settings</h1>
        <p class="wb-page-lede">
          Review the workspace target and update the research focus used for the next run.
        </p>
      </div>

      <StatusBadge v-if="ws" :status="ws.status" size="md" :show-dot="true" />
    </header>

    <section v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>Could not load workspace settings.</h2>
      <p>{{ error.message || String(error) }}</p>
      <AppButton variant="outline" size="sm" @click="refresh()">Retry</AppButton>
    </section>

    <section v-else-if="pending" class="settings-loading" role="status" aria-label="Loading workspace settings" aria-busy="true">
      <div class="wb-skeleton loading-register" />
      <div class="wb-skeleton loading-line w-1/3" />
      <div class="wb-skeleton loading-line w-2/3" />
    </section>

    <template v-else-if="ws">
      <section class="wb-panel" aria-labelledby="settings-target-title">
        <div class="wb-section-head">
          <h2 id="settings-target-title">Target</h2>
          <span class="register-count">{{ ws.company_name }} / {{ ws.role_title }}</span>
        </div>

        <dl class="fact-register">
          <div class="fact-cell">
            <dt>Company</dt>
            <dd>{{ ws.company_name }}</dd>
          </div>
          <div class="fact-cell">
            <dt>Role</dt>
            <dd>{{ ws.role_title }}</dd>
          </div>
          <div class="fact-cell">
            <dt>Seniority</dt>
            <dd class="capitalize">{{ ws.seniority || 'Not specified' }}</dd>
          </div>
          <div class="fact-cell">
            <dt>Workspace status</dt>
            <dd class="capitalize">{{ ws.status }}</dd>
          </div>
        </dl>

        <p class="register-note">
          Company, role, and seniority are fixed when a workspace is created. Create a new workspace to change them.
        </p>
      </section>

      <form class="wb-panel objective-form" @submit.prevent="handleSave">
        <div class="wb-section-head">
          <h2>Research focus</h2>
          <span class="dirty-stamp" :data-dirty="isDirty" aria-live="polite">
            {{ isDirty ? 'Unsaved changes' : 'No unsaved changes' }}
          </span>
        </div>

        <div class="form-body">
          <p id="objective-hint" class="section-hint">
            Saved as the workspace objective and used the next time research resumes.
          </p>

          <div v-if="saveError" role="alert" class="wb-state wb-state-error">
            {{ saveError }}
          </div>
          <div v-if="saveSuccess" role="status" class="wb-state wb-state-success">
            Research focus saved.
          </div>

          <div class="field">
            <label for="workspace-objective">Current focus</label>
            <textarea
              id="workspace-objective"
              v-model="objective"
              rows="4"
              aria-describedby="objective-hint"
              placeholder="Describe an architecture topic or question the research should look into next."
              class="wb-textarea"
              @input="handleObjectiveInput"
            />
          </div>

          <div class="form-footer">
            <span class="footer-note">Saved focus applies the next time research resumes.</span>
            <div class="form-actions">
              <AppButton
                variant="outline"
                size="sm"
                type="button"
                :disabled="!isDirty || isSaving"
                @click="handleReset"
              >
                Reset
              </AppButton>
              <AppButton
                type="submit"
                size="sm"
                :disabled="!canSave"
                :loading="isSaving"
              >
                Save focus
              </AppButton>
            </div>
          </div>
        </div>
      </form>

      <nav class="page-links" aria-label="Workspace links">
        <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/overview`" class="text-link">
          Back to workspace overview
        </NuxtLink>
        <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/company`" class="text-link">
          Company research
        </NuxtLink>
      </nav>
    </template>

    <section v-else class="wb-state">
      <h2>Workspace not found.</h2>
    </section>
  </div>
</template>

<style scoped>
.settings-page { max-width: 52rem; }
.settings-loading { display: grid; gap: 0.75rem; }
.loading-register { height: 7rem; }
.loading-line { height: 0.85rem; }

.register-count {
  color: var(--ink-muted);
  font: 500 0.68rem/1.3 "JetBrains Mono", ui-monospace, monospace;
}

.fact-register {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin: 0;
  padding: 0;
}

.fact-cell {
  display: grid;
  gap: 0.25rem;
  min-width: 0;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.fact-cell:nth-child(odd) { border-right: 1px solid var(--border-hairline); }
.fact-cell dt { color: var(--ink-muted); font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; letter-spacing: 0.05em; }
.fact-cell dd { margin: 0; font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }
.capitalize { text-transform: capitalize; }

.register-note {
  margin: 0;
  padding: 0.75rem 1rem;
  color: var(--ink-muted);
  font-size: 0.78rem;
}

.dirty-stamp {
  color: var(--ink-muted);
  font: 600 0.64rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.dirty-stamp[data-dirty="true"] { color: var(--accent-amber); }

.form-body {
  padding: 1rem;
  display: grid;
  gap: 0.85rem;
}

.section-hint { margin: 0; color: var(--ink-muted); font-size: 0.8rem; line-height: 1.5; }
.field { display: grid; gap: 0.35rem; }
.field label { font-size: 0.78rem; font-weight: 600; color: var(--ink-secondary); }

.form-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.footer-note { color: var(--ink-muted); font-size: 0.75rem; }
.form-actions { display: flex; gap: 0.55rem; }

.page-links { display: flex; gap: 1.25rem; flex-wrap: wrap; }
.text-link { color: var(--accent-teal); font-size: 0.8125rem; font-weight: 600; text-decoration: underline; }

@media (max-width: 640px) {
  .fact-register { grid-template-columns: minmax(0, 1fr); }
  .fact-cell:nth-child(odd) { border-right: 0; }
}
</style>
