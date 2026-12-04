<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceRole, importJobDescriptionUrl } = useInterviewService()

const { data: roleData, pending, error: roleError, refresh } = await useAsyncData(
  `role-spec-${workspaceId.value}`,
  () => getWorkspaceRole(workspaceId.value)
)

const importUrl = ref('')
const isImporting = ref(false)
const importError = ref('')
const importSuccess = ref('')

/**
 * Submits the pasted job-description URL for import.
 * No-op when the input is blank. On success shows a confirmation, clears the
 * field and reloads the role spec; failures display the API message (or a
 * generic fallback) in `importError`. `isImporting` always resets.
 */
const handleImportUrl = async () => {
  if (!importUrl.value.trim()) return
  isImporting.value = true
  importError.value = ''
  importSuccess.value = ''
  try {
    await importJobDescriptionUrl(workspaceId.value, importUrl.value.trim())
    importSuccess.value = 'Job description imported successfully from URL.'
    importUrl.value = ''
    await refresh()
  } catch (err: unknown) {
    importError.value = err && typeof err === 'object' && 'message' in err && typeof err.message === 'string'
      ? err.message
      : 'Failed to import job description URL.'
  } finally {
    isImporting.value = false
  }
}

type RoleRequirementView = {
  category?: string
  description?: string
  is_mandatory?: boolean
  skill?: string
  quote?: string
  required?: string
  level?: string
}

/**
 * Role requirements from the loaded role spec, cast to the view shape used by
 * the template. Empty while loading or when the spec has no requirements.
 */
const requirements = computed<RoleRequirementView[]>(() => {
  return (roleData.value?.requirements ?? []) as unknown as RoleRequirementView[]
})

/**
 * Display title for a requirement, preferring its category then skill.
 * @param req Requirement view model.
 * @returns Trimmed title, or an empty string when both fields are blank.
 */
const requirementTitle = (req: RoleRequirementView) => req.category?.trim() || req.skill?.trim() || ''
/**
 * Display description for a requirement, preferring its description then quote.
 * @param req Requirement view model.
 * @returns Trimmed description, or an empty string when both fields are blank.
 */
const requirementDescription = (req: RoleRequirementView) => req.description?.trim() || req.quote?.trim() || ''
/**
 * Whether a requirement is mandatory, honoring both the boolean flag and the
 * legacy `required === 'required'` string shape.
 * @param req Requirement view model.
 * @returns `true` when the requirement is mandatory.
 */
const requirementIsMandatory = (req: RoleRequirementView) => req.is_mandatory ?? req.required === 'required'
/**
 * Human-readable priority label for a requirement.
 * @param req Requirement view model.
 * @returns `Mandatory`, `Preferred`, or `Unspecified`.
 */
const requirementPriorityLabel = (req: RoleRequirementView) => {
  if (requirementIsMandatory(req)) return 'Mandatory'
  if (req.required === 'preferred') return 'Preferred'
  return 'Unspecified'
}
</script>

<template>
  <div class="wb-page role-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('role.title') }}</h1>
        <p class="wb-page-lede">
          Structured decomposition of responsibilities and core technical competency requirements
          <template v-if="roleData?.seniority"> ({{ roleData.seniority }} level)</template>.
        </p>
      </div>

      <div class="heading-stamp">
        <span>Parsed Clauses</span>
        <strong>{{ roleData?.responsibilities?.length ?? 0 }} duties · {{ requirements.length }} reqs</strong>
      </div>
    </header>

    <section class="wb-panel" aria-labelledby="role-import-title">
      <div class="wb-section-head">
        <h2 id="role-import-title">{{ $t('role.importTitle') }}</h2>
        <span class="provider-note">Greenhouse · Lever · Ashby · Workday · JSON-LD</span>
      </div>

      <form class="import-body" @submit.prevent="handleImportUrl">
        <div class="import-row">
          <div class="field-wrap">
            <label class="field-label" for="role-import-url">Job posting URL</label>
            <input
              id="role-import-url"
              v-model="importUrl"
              type="url"
              :placeholder="$t('role.importPlaceholder')"
              class="wb-input wb-mono"
              :disabled="isImporting"
            >
          </div>
          <button type="submit" class="wb-btn wb-btn-primary" :disabled="isImporting || !importUrl.trim()">
            {{ isImporting ? $t('role.extractingButton') : $t('role.extractButton') }}
          </button>
        </div>

        <p v-if="importSuccess" class="wb-state wb-state-success" role="status">{{ importSuccess }}</p>
        <p v-if="importError" class="wb-state wb-state-error" role="alert">{{ importError }}</p>
      </form>
    </section>

    <section v-if="roleError" class="wb-state wb-state-error" role="alert">
      <h2>Could not load role details</h2>
      <p>{{ roleError.message || String(roleError) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">Retry</button>
    </section>

    <section v-else-if="pending" class="role-loading" aria-label="Loading role details" aria-busy="true">
      <div class="wb-skeleton loading-line w-1/3" />
      <div class="wb-skeleton loading-register" />
      <div class="wb-skeleton loading-register short" />
    </section>

    <template v-else>
      <section class="wb-panel" aria-labelledby="responsibilities-title">
        <div class="wb-section-head">
          <h2 id="responsibilities-title">{{ $t('role.responsibilitiesTitle') }}</h2>
          <span class="register-count">{{ roleData?.responsibilities?.length ?? 0 }} entries</span>
        </div>

        <div v-if="!roleData?.responsibilities?.length" class="state-inline">
          {{ $t('role.emptyResponsibilities') }}
        </div>
        <div v-else class="register-scroll" role="region" aria-label="Role responsibilities" tabindex="0">
          <ol class="register-list">
            <li v-for="(resp, idx) in roleData.responsibilities" :key="idx" class="duty-row">
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <p>{{ resp }}</p>
            </li>
          </ol>
        </div>
      </section>

      <section class="wb-panel" aria-labelledby="requirements-title">
        <div class="wb-section-head">
          <h2 id="requirements-title">{{ $t('role.requirementsTitle') }}</h2>
          <span class="register-count">{{ requirements.length }} entries</span>
        </div>

        <div v-if="!requirements.length" class="state-inline">
          Extracting requirements from the job posting...
        </div>
        <div v-else class="register-scroll" role="region" aria-label="Role requirements" tabindex="0">
          <ol class="register-list">
            <li
              v-for="(req, idx) in requirements"
              :key="idx"
              class="requirement-row"
              :data-mandatory="requirementIsMandatory(req) ? 'true' : 'false'"
            >
              <span class="row-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <div class="requirement-body">
                <div class="requirement-top">
                  <span class="priority-stamp">{{ requirementPriorityLabel(req) }}</span>
                  <h3>{{ requirementTitle(req) || 'Requirement' }}</h3>
                  <span v-if="req.level" class="level-stamp">{{ req.level }}</span>
                </div>
                <p v-if="requirementDescription(req)" class="requirement-text">{{ requirementDescription(req) }}</p>
                <p v-else class="requirement-text is-empty">No description.</p>
              </div>
            </li>
          </ol>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.role-page { max-width: 62rem; }

.heading-stamp {
  display: grid;
  gap: 0.2rem;
  flex: none;
  padding: 0.45rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  text-align: right;
}

.heading-stamp span {
  color: var(--ink-muted);
  font: 600 0.6rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.heading-stamp strong {
  font: 600 0.76rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  color: var(--ink-primary);
}

.provider-note,
.register-count {
  color: var(--ink-muted);
  font: 500 0.66rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

.import-body {
  padding: 0.95rem 1rem;
  display: grid;
  gap: 0.75rem;
}

.import-row {
  display: flex;
  align-items: flex-end;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.field-wrap {
  display: grid;
  gap: 0.3rem;
  flex: 1;
  min-width: 15rem;
}

.field-label {
  color: var(--ink-muted);
  font: 600 0.64rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.role-loading { display: grid; gap: 0.85rem; }
.loading-line { height: 0.85rem; }
.loading-register { height: 8rem; }
.loading-register.short { height: 5rem; }

.state-inline { padding: 1rem; color: var(--ink-muted); font-size: 0.8125rem; }

.register-scroll {
  max-height: min(26rem, calc(100vh - 28rem));
  overflow-y: auto;
  overscroll-behavior: contain;
}

.register-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.duty-row,
.requirement-row {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
  align-items: start;
}

.duty-row:last-child,
.requirement-row:last-child { border-bottom: 0; }
.duty-row:hover,
.requirement-row:hover { background: var(--bg-elevated); }

.row-index {
  color: var(--accent-teal);
  font: 600 0.7rem/1.5 "JetBrains Mono", ui-monospace, monospace;
}

.duty-row p {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.825rem;
  line-height: 1.55;
}

.requirement-body { display: grid; gap: 0.3rem; min-width: 0; }
.requirement-top { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.requirement-top h3 { margin: 0; font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); }

.priority-stamp {
  flex: none;
  padding: 0.14rem 0.38rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.requirement-row[data-mandatory="true"] .priority-stamp {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.level-stamp {
  color: var(--ink-muted);
  font: 500 0.64rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.requirement-text {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}

.requirement-text.is-empty {
  color: var(--ink-muted);
  font-style: italic;
}

@media (max-width: 700px) {
  .heading-stamp { text-align: left; }
  .import-row { flex-direction: column; align-items: stretch; }
  .register-scroll { max-height: none; overflow: visible; }
}
</style>
