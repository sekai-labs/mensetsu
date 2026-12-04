<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { SeniorityLevel } from '~/models/common.model'
import type { CreateWorkspaceRequest, ResumeUploadItemDto } from '~/features/interviews/models/interview.model'
import { Briefcase, FileText, Link2, UploadCloud, ChevronRight, Check } from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const router = useRouter()
const {
  createWorkspace,
  createResumeUpload,
  completeResumeUpload,
  uploadResumeFileToSignedUrl,
  listResumeUploads,
} = useInterviewService()

const isSubmitting = ref<boolean>(false)
const errorMessage = ref<string>('')

const currentStep = ref<number>(1)
const companyName = ref<string>('')
const roleTitle = ref<string>('')
const seniority = ref<SeniorityLevel>('senior')
const urlsInput = ref<string>('')
const resumeMode = ref<'paste' | 'upload' | 'library'>('paste')
const resumeText = ref<string>('')
const jdText = ref<string>('')
const resumeFile = ref<File | null>(null)
/** Filename of the selected resume file, or null when no file is chosen. */
const resumeFileName = computed(() => resumeFile.value?.name ?? null)
const isDragging = ref<boolean>(false)
const notes = ref<string>('')

const libraryCvs = ref<ResumeUploadItemDto[]>([])
const isLoadingLibrary = ref<boolean>(false)
const libraryError = ref<string>('')
const selectedLibraryUploadId = ref<string>('')

/**
 * Loads the signed-in user's saved CV library and auto-selects the first entry.
 * Sets `isLoadingLibrary` around the request; on failure stores a user-facing
 * message in `libraryError` (401 → session expired, 409 → retry hint).
 */
const fetchLibraryCvs = async () => {
  isLoadingLibrary.value = true
  libraryError.value = ''
  try {
    const list = await listResumeUploads()
    libraryCvs.value = list
    if (list.length > 0 && !selectedLibraryUploadId.value) {
      selectedLibraryUploadId.value = list[0].upload_id
    }
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { statusCode?: number; data?: { error?: { message?: string } }; message?: string }
      if (apiErr.statusCode === 401) {
        libraryError.value = 'Session expired. Please sign in to view your CV library.'
      } else if (apiErr.statusCode === 409) {
        libraryError.value = 'Could not load your CVs. Refresh the page and try again.'
      } else {
        libraryError.value = apiErr.data?.error?.message || apiErr.message || 'Could not load your CVs.'
      }
    } else {
      libraryError.value = 'Could not load your CVs.'
    }
  } finally {
    isLoadingLibrary.value = false
  }
}

/**
 * Switches the resume input mode. Entering `library` lazily triggers the CV
 * library fetch so network work only happens when that tab is opened.
 * @param mode Resume source to activate: pasted text, a new PDF upload, or a saved CV.
 */
const setResumeMode = (mode: 'paste' | 'upload' | 'library') => {
  resumeMode.value = mode
  if (mode === 'library') {
    fetchLibraryCvs()
  }
}

/**
 * Formats a byte count using binary (1024-based) units, e.g. `1.5 KB`, `2.00 MB`.
 * @param bytes Size in bytes; values below 1 KiB render as whole bytes.
 * @returns Human-readable size string with one decimal for KB and two for MB.
 */
const formatBytes = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

/**
 * Formats an ISO date string for display using the runtime locale's short-month format.
 * @param dateStr Date string accepted by `Date`; returned unchanged if parsing fails.
 * @returns Localized `Mon D, YYYY`-style string.
 */
const formatDate = (dateStr: string): string => {
  try {
    return new Date(dateStr).toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    })
  } catch {
    return dateStr
  }
}

const MAX_FILE_SIZE = 5 * 1024 * 1024

const seniorityLevels: Array<{ value: SeniorityLevel; label: string; desc: string }> = [
  { value: 'junior', label: 'Junior', desc: '0-2 yrs' },
  { value: 'mid', label: 'Mid-Level', desc: '3-5 yrs' },
  { value: 'senior', label: 'Senior', desc: '5-8 yrs' },
  { value: 'staff', label: 'Staff', desc: '8-12 yrs' },
  { value: 'principal', label: 'Principal', desc: '12+ yrs' },
  { value: 'lead', label: 'Lead', desc: 'Management' },
]

/**
 * Whether the currently selected resume source is filled in.
 * Validates pasted text non-empty, an uploaded file present, or a library id chosen.
 */
const isCurrentResumeValid = computed(() => {
  if (resumeMode.value === 'paste') {
    return resumeText.value.trim().length > 0
  }
  if (resumeMode.value === 'upload') {
    return resumeFile.value !== null
  }
  if (resumeMode.value === 'library') {
    return selectedLibraryUploadId.value.trim().length > 0
  }
  return false
})

/** Alias for {@link isCurrentResumeValid}, used by the step rail to mark step 3 complete. */
const hasResume = computed(() => isCurrentResumeValid.value)

/** Step 1 is valid when both the target company name and role title are non-empty. */
const step1Valid = computed(() => companyName.value.trim().length > 0 && roleTitle.value.trim().length > 0)
/** Step 3 is valid when the active resume source passed its own check. */
const step3Valid = computed(() => isCurrentResumeValid.value)

/** Submission is allowed only when steps 1 and 3 are valid and no request is in flight. */
const canSubmit = computed(() => {
  return step1Valid.value && isCurrentResumeValid.value && !isSubmitting.value
})

/**
 * Whether the wizard may jump to a step.
 * Going backward is always allowed; forward requires the prerequisite step's data.
 * @param step 1-based target step index.
 * @returns `true` when navigation to `step` is permitted.
 */
const canNavigateToStep = (step: number) => {
  if (step <= currentStep.value) return true
  if (step > 1 && !step1Valid.value) return false
  if (step > 3 && !isCurrentResumeValid.value) return false
  return true
}

/**
 * Activates a wizard step after checking {@link canNavigateToStep}.
 * Clears any stale error message when navigation succeeds.
 * @param step 1-based target step index.
 */
const goToStep = (step: number) => {
  if (!canNavigateToStep(step)) return
  errorMessage.value = ''
  currentStep.value = step
}

/**
 * Validates a chosen resume file and stores it on success.
 * Requires a PDF (by MIME type or `.pdf` extension), non-zero size and at most 5 MiB;
 * on violation writes a user-facing message to `errorMessage` and leaves `resumeFile` untouched.
 * @param file File selected via drag-and-drop or the file input.
 */
const validateAndSetFile = (file: File) => {
  const isPdfMime = file.type === 'application/pdf'
  const hasPdfExt = file.name.toLowerCase().endsWith('.pdf')
  if (!isPdfMime && !hasPdfExt) {
    errorMessage.value = 'Please select a PDF document (.pdf).'
    return
  }
  if (file.size <= 0) {
    errorMessage.value = 'File cannot be empty.'
    return
  }
  if (file.size > MAX_FILE_SIZE) {
    errorMessage.value = 'File size exceeds maximum limit of 5 MiB.'
    return
  }

  errorMessage.value = ''
  resumeFile.value = file
}

/**
 * Drag-enter/over handler for the drop zone: prevents the browser's default
 * open-file behavior and highlights the zone.
 * @param e `dragover` event from the drop zone.
 */
const handleDragOver = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = true
}

/**
 * Drag-leave handler that removes the drop-zone highlight.
 * @param e `dragleave` event from the drop zone.
 */
const handleDragLeave = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = false
}

/**
 * Drop handler: accepts the first dropped file, clears the highlight and passes
 * it through {@link validateAndSetFile}. No-op when the transfer has no files.
 * @param e `drop` event carrying `dataTransfer.files`.
 */
const handleDrop = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return
  const file = files[0]
  if (file) {
    validateAndSetFile(file)
  }
}

/**
 * File-input change handler: validates the first selected file.
 * Ignores events whose target is not an `HTMLInputElement` with files.
 * @param e `change` event from the hidden `<input type="file">`.
 */
const handleFileUpload = (e: Event) => {
  const target = e.target
  if (!target || !(target instanceof HTMLInputElement) || !target.files || target.files.length === 0) {
    return
  }
  const file = target.files[0]
  if (!file) return
  validateAndSetFile(file)
}

/**
 * Advances the wizard one step, gating step 1 on company/role and step 3 on a
 * valid resume; writes a mode-specific error and stays put when a gate fails.
 */
const goToNextStep = () => {
  if (currentStep.value === 1 && !step1Valid.value) {
    errorMessage.value = 'Please enter both company name and role title.'
    return
  }
  if (currentStep.value === 3 && !isCurrentResumeValid.value) {
    if (resumeMode.value === 'paste') {
      errorMessage.value = 'Please provide candidate resume text.'
    } else if (resumeMode.value === 'upload') {
      errorMessage.value = 'Please upload a PDF document (up to 5 MiB).'
    } else {
      errorMessage.value = 'Please select a CV from your library.'
    }
    return
  }
  errorMessage.value = ''
  if (currentStep.value < 4) {
    currentStep.value += 1
  }
}

/**
 * Creates the interview workspace from the wizard state.
 * For upload mode it performs the full presign → PUT → complete handshake and
 * requires the upload to reach `completed`; library mode reuses the selected
 * upload id. Builds `company_urls` by splitting the textarea on newlines and
 * trimming blanks, then navigates to the new workspace overview (stripping the
 * `workspace:` prefix and backticks from the returned id). `isSubmitting` is
 * always reset; API error messages are surfaced on the form.
 * @throws {Error} When upload mode lacks a file or the completion status is not `completed`.
 * @throws {Error} When library mode has no selected upload id.
 */
const handleSubmit = async () => {
  if (isSubmitting.value) return
  errorMessage.value = ''
  if (!step1Valid.value) {
    errorMessage.value = 'Please provide target company and role title.'
    currentStep.value = 1
    return
  }
  if (!isCurrentResumeValid.value) {
    if (resumeMode.value === 'paste') {
      errorMessage.value = 'Please provide candidate resume text.'
    } else if (resumeMode.value === 'upload') {
      errorMessage.value = 'Please upload a resume PDF (up to 5 MiB).'
    } else {
      errorMessage.value = 'Please select a CV from your library.'
    }
    currentStep.value = 3
    return
  }

  isSubmitting.value = true
  try {
    const urls = urlsInput.value
      .split('\n')
      .map((u) => u.trim())
      .filter((u) => u.length > 0)

    let resumeUploadId: string | undefined = undefined

    if (resumeMode.value === 'upload') {
      const file = resumeFile.value
      if (!file) {
        throw new Error('Select a PDF resume.')
      }

      const presignRes = await createResumeUpload({
        filename: file.name,
        size_bytes: file.size,
        content_type: 'application/pdf',
      })

      await uploadResumeFileToSignedUrl(presignRes.upload_url, file)

      const completeRes = await completeResumeUpload(presignRes.upload_id)
      if (completeRes.status !== 'completed') {
        throw new Error('The upload could not be confirmed. Try again.')
      }
      resumeUploadId = completeRes.upload_id
    } else if (resumeMode.value === 'library') {
      if (!selectedLibraryUploadId.value) {
        throw new Error('Select a CV from your library.')
      }
      resumeUploadId = selectedLibraryUploadId.value
    }

    const payload: CreateWorkspaceRequest = {
      company_name: companyName.value.trim(),
      role_title: roleTitle.value.trim(),
      workflow_mode: 'hybrid',
      company_urls: urls,
      seniority: seniority.value,
      resume_text: resumeMode.value === 'paste' ? resumeText.value.trim() : undefined,
      resume_upload_id: (resumeMode.value === 'upload' || resumeMode.value === 'library') ? resumeUploadId : undefined,
      job_description: jdText.value.trim() || undefined,
      prompt: notes.value.trim() || undefined,
    }

    const ws = await createWorkspace(payload)
    const cleanId = ws.id.replace(/^workspace:/, '').replace(/`/g, '')
    router.push(`/interviews/${encodeURIComponent(cleanId)}/overview`)
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      errorMessage.value =
        apiErr.data?.error?.message || apiErr.message || 'Could not create the workspace. Check the fields and try again.'
    } else {
      errorMessage.value = 'Could not create the workspace. Check the fields and try again.'
    }
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <div class="notebook-page wizard-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('wizard.title') }}</h1>
        <p class="page-lede">{{ $t('wizard.description') }}</p>
      </div>

      <div class="intake-stamp">
        <span>New workspace</span>
        <strong>Step {{ currentStep }} / 4</strong>
        <small>{{ step1Valid ? 'Target added' : 'Target needed' }}</small>
      </div>
    </header>

    <nav class="step-rail" role="group" aria-label="Preparation steps">
      <button
        type="button"
        class="step-tab"
        :class="{ 'is-active': currentStep === 1, 'is-complete': step1Valid && currentStep !== 1 }"
        :aria-current="currentStep === 1 ? 'step' : undefined"
        @click="goToStep(1)"
      >
        <span class="step-number">
          <Check v-if="step1Valid && currentStep !== 1" class="step-check" aria-hidden="true" />
          <span v-else>01</span>
        </span>
        <span class="step-label">{{ $t('wizard.step1') }}</span>
      </button>

      <button
        type="button"
        class="step-tab"
        :class="{ 'is-active': currentStep === 2 }"
        :aria-current="currentStep === 2 ? 'step' : undefined"
        :disabled="!canNavigateToStep(2)"
        @click="goToStep(2)"
      >
        <span class="step-number">02</span>
        <span class="step-label">{{ $t('wizard.step2') }}</span>
      </button>

      <button
        type="button"
        class="step-tab"
        :class="{ 'is-active': currentStep === 3, 'is-complete': step3Valid && currentStep !== 3 }"
        :aria-current="currentStep === 3 ? 'step' : undefined"
        :disabled="!canNavigateToStep(3)"
        @click="goToStep(3)"
      >
        <span class="step-number">
          <Check v-if="step3Valid && currentStep !== 3" class="step-check" aria-hidden="true" />
          <span v-else>03</span>
        </span>
        <span class="step-label">{{ $t('wizard.step3') }}</span>
      </button>

      <button
        type="button"
        class="step-tab"
        :class="{ 'is-active': currentStep === 4 }"
        :aria-current="currentStep === 4 ? 'step' : undefined"
        :disabled="!canNavigateToStep(4)"
        @click="goToStep(4)"
      >
        <span class="step-number">04</span>
        <span class="step-label">{{ $t('wizard.step4') }}</span>
      </button>
    </nav>

    <p v-if="errorMessage" class="form-error" role="alert">
      <span>Error</span>
      {{ errorMessage }}
    </p>

    <form class="wizard-form" @submit.prevent="handleSubmit">
      <section v-show="currentStep === 1" class="step-sheet" aria-labelledby="step-1-title">
        <header class="sheet-header">
          <span class="sheet-index" aria-hidden="true">01</span>
          <div>
            <h2 id="step-1-title">{{ $t('wizard.step1') }}</h2>
            <p>{{ $t('wizard.subtitle') }}</p>
          </div>
        </header>

        <div class="field-grid">
          <div class="field">
            <label class="field-label" for="company-name">
              {{ $t('wizard.companyName') }} <span class="required-mark" aria-hidden="true">*</span>
            </label>
            <input
              id="company-name"
              v-model="companyName"
              type="text"
              required
              :placeholder="$t('wizard.companyNamePlaceholder')"
              class="text-input"
            >
          </div>

          <div class="field">
            <label class="field-label" for="role-title">
              {{ $t('wizard.roleTitle') }} <span class="required-mark" aria-hidden="true">*</span>
            </label>
            <input
              id="role-title"
              v-model="roleTitle"
              type="text"
              required
              :placeholder="$t('wizard.roleTitlePlaceholder')"
              class="text-input"
            >
          </div>
        </div>

        <fieldset class="seniority-field">
          <legend class="field-label">{{ $t('wizard.seniorityLevel') }}</legend>
          <div class="seniority-grid">
            <button
              v-for="lvl in seniorityLevels"
              :key="lvl.value"
              type="button"
              class="seniority-option"
              :class="{ 'is-selected': seniority === lvl.value }"
              :aria-pressed="seniority === lvl.value"
              @click="seniority = lvl.value"
            >
              <span class="option-label">{{ lvl.label }}</span>
              <span class="option-desc">{{ lvl.desc }}</span>
            </button>
          </div>
        </fieldset>

        <footer class="sheet-footer">
          <span class="sheet-hint">Company name and role title are required to continue.</span>
          <button
            type="button"
            data-testid="wizard-continue"
            class="primary-action"
            :disabled="!step1Valid"
            @click="goToNextStep"
          >
            <span>{{ $t('wizard.continueSources') }}</span>
            <ChevronRight class="action-icon" aria-hidden="true" />
          </button>
        </footer>
      </section>

      <section v-show="currentStep === 2" class="step-sheet" aria-labelledby="step-2-title">
        <header class="sheet-header">
          <span class="sheet-index" aria-hidden="true">02</span>
          <div>
            <h2 id="step-2-title">{{ $t('wizard.sourcesTitle') }}</h2>
            <p>{{ $t('wizard.sourcesDesc') }}</p>
          </div>
          <Link2 class="sheet-icon" aria-hidden="true" />
        </header>

        <div class="field">
          <label class="field-label" for="wizard-urls">{{ $t('wizard.urlsLabel') }}</label>
          <textarea
            id="wizard-urls"
            data-testid="urls-text"
            v-model="urlsInput"
            rows="4"
            placeholder="https://blog.cloudflare.com/&#10;https://stripe.com/blog/engineering"
            class="text-area is-mono"
          ></textarea>
        </div>

        <div class="field">
          <label class="field-label" for="wizard-notes">{{ $t('wizard.notesLabel') }}</label>
          <textarea
            id="wizard-notes"
            v-model="notes"
            rows="3"
            :placeholder="$t('wizard.notesPlaceholder')"
            class="text-area"
          ></textarea>
        </div>

        <footer class="sheet-footer">
          <button type="button" class="text-action" @click="currentStep = 1">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="button"
            data-testid="wizard-continue"
            class="primary-action"
            @click="goToNextStep"
          >
            <span>{{ $t('wizard.continueResume') }}</span>
            <ChevronRight class="action-icon" aria-hidden="true" />
          </button>
        </footer>
      </section>

      <section v-show="currentStep === 3" class="step-sheet" aria-labelledby="step-3-title">
        <header class="sheet-header">
          <span class="sheet-index" aria-hidden="true">03</span>
          <div>
            <h2 id="step-3-title">
              {{ $t('wizard.resumeTitle') }}
              <span class="required-mark" aria-hidden="true">*</span>
            </h2>
            <p>{{ $t('wizard.resumeDesc') }}</p>
          </div>

          <div class="mode-switch" role="group" aria-label="Resume input mode">
            <button
              type="button"
              class="mode-button"
              :class="{ 'is-active': resumeMode === 'paste' }"
              :aria-pressed="resumeMode === 'paste'"
              @click="setResumeMode('paste')"
            >
              {{ $t('wizard.plainText') }}
            </button>
            <button
              type="button"
              class="mode-button"
              :class="{ 'is-active': resumeMode === 'upload' }"
              :aria-pressed="resumeMode === 'upload'"
              @click="setResumeMode('upload')"
            >
              {{ $t('wizard.pdfUpload') }}
            </button>
            <button
              type="button"
              class="mode-button"
              data-testid="wizard-resume-mode-library"
              :class="{ 'is-active': resumeMode === 'library' }"
              :aria-pressed="resumeMode === 'library'"
              @click="setResumeMode('library')"
            >
              {{ $t('wizard.fromLibrary') }}
            </button>
          </div>
        </header>

        <div v-if="resumeMode === 'paste'" class="field">
          <label class="field-label" for="wizard-resume-text">{{ $t('wizard.resumeTitle') }}</label>
          <textarea
            id="wizard-resume-text"
            data-testid="resume-text"
            v-model="resumeText"
            rows="10"
            :placeholder="$t('wizard.resumePlaceholder')"
            class="text-area is-mono"
          ></textarea>
        </div>

        <div v-else-if="resumeMode === 'upload'" class="field">
          <div
            class="dropzone"
            :class="{ 'is-dragging': isDragging }"
            @dragover="handleDragOver"
            @dragleave="handleDragLeave"
            @drop="handleDrop"
          >
            <input
              id="resume-upload"
              data-testid="resume-file-input"
              type="file"
              accept=".pdf,application/pdf"
              class="sr-only"
              @change="handleFileUpload"
            >
            <label for="resume-upload" class="dropzone-label">
              <UploadCloud class="dropzone-icon" aria-hidden="true" />
              <span v-if="resumeFileName" class="dropzone-file">{{ resumeFileName }}</span>
              <span v-else class="dropzone-title">{{ $t('wizard.dropzone') }}</span>
              <span class="dropzone-hint">{{ $t('wizard.dropzoneLimit') }}</span>
            </label>
          </div>
        </div>

        <div v-else class="field">
          <p class="field-label">{{ $t('wizard.selectCvFromLibrary') }}</p>

          <div v-if="isLoadingLibrary" class="state-inline" role="status">
            <span class="loading-dot" aria-hidden="true"></span>
            {{ $t('wizard.loadingLibrary') }}
          </div>

          <div v-else-if="libraryError" class="state-inline state-error" role="alert">
            <span>{{ libraryError }}</span>
            <button type="button" class="text-action" @click="fetchLibraryCvs">{{ $t('common.retry') }}</button>
          </div>

          <div v-else-if="libraryCvs.length === 0" class="empty-library">
            <FileText class="empty-icon" aria-hidden="true" />
            <p class="empty-title">{{ $t('wizard.noLibraryCvs') }}</p>
            <p class="empty-hint">{{ $t('wizard.uploadCvFirst') }}</p>
            <div class="empty-actions">
              <button type="button" class="primary-action" @click="setResumeMode('upload')">
                {{ $t('wizard.pdfUpload') }}
              </button>
              <NuxtLink to="/cvs" class="text-link">{{ $t('navigation.items.cvLibrary') }} →</NuxtLink>
            </div>
          </div>

          <fieldset v-else class="library-list">
            <legend class="sr-only">{{ $t('wizard.selectCvFromLibrary') }}</legend>
            <div
              v-for="cv in libraryCvs"
              :key="cv.upload_id"
              class="library-row"
              :class="{ 'is-selected': selectedLibraryUploadId === cv.upload_id }"
              @click="selectedLibraryUploadId = cv.upload_id"
            >
              <label :for="`cv-${cv.upload_id}`" class="library-label">
                <input
                  :id="`cv-${cv.upload_id}`"
                  v-model="selectedLibraryUploadId"
                  type="radio"
                  name="library-cv"
                  :value="cv.upload_id"
                  class="library-radio"
                >
                <FileText class="library-icon" aria-hidden="true" />
                <span class="library-text">
                  <span class="library-name">{{ cv.filename }}</span>
                  <span class="library-meta">{{ formatBytes(cv.size_bytes) }} · {{ formatDate(cv.created_at) }}</span>
                </span>
              </label>
              <span v-if="selectedLibraryUploadId === cv.upload_id" class="selected-stamp">{{ $t('wizard.selectedCv') }}</span>
            </div>
          </fieldset>
        </div>

        <footer class="sheet-footer">
          <button type="button" class="text-action" @click="currentStep = 2">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="button"
            data-testid="wizard-continue"
            class="primary-action"
            :disabled="!step3Valid"
            @click="goToNextStep"
          >
            <span>{{ $t('wizard.continueJd') }}</span>
            <ChevronRight class="action-icon" aria-hidden="true" />
          </button>
        </footer>
      </section>

      <section v-show="currentStep === 4" class="step-sheet" aria-labelledby="step-4-title">
        <header class="sheet-header">
          <span class="sheet-index" aria-hidden="true">04</span>
          <div>
            <h2 id="step-4-title">{{ $t('wizard.jdTitle') }}</h2>
            <p>{{ $t('wizard.jdDesc') }}</p>
          </div>
          <Briefcase class="sheet-icon" aria-hidden="true" />
        </header>

        <div class="field">
          <label class="field-label" for="wizard-jd">{{ $t('wizard.jdTitle') }}</label>
          <textarea
            id="wizard-jd"
            data-testid="jd-text"
            v-model="jdText"
            rows="10"
            :placeholder="$t('wizard.jdPlaceholder')"
            class="text-area is-mono"
          ></textarea>
        </div>

        <div class="review-sheet">
          <div>
            <p class="review-kicker">Review</p>
            <p class="review-title">{{ companyName || 'Company' }} · {{ roleTitle || 'Role' }}</p>
            <p class="review-meta">
              Seniority: <span>{{ seniority }}</span>
              <span aria-hidden="true">·</span>
              Resume:
              <span :class="hasResume ? 'is-ok' : 'is-missing'">{{ hasResume ? 'Added' : 'Not added' }}</span>
            </p>
          </div>
          <button type="button" class="text-action" @click="currentStep = 1">{{ $t('common.edit') }}</button>
        </div>

        <footer class="sheet-footer">
          <button type="button" class="text-action" @click="currentStep = 3">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="submit"
            data-testid="wizard-submit"
            class="primary-action is-submit"
            :disabled="!canSubmit"
          >
            <span v-if="isSubmitting" class="submit-spinner" aria-hidden="true"></span>
            <span>{{ isSubmitting ? $t('wizard.submitting') : $t('wizard.submit') }}</span>
          </button>
        </footer>
      </section>
    </form>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.1rem;
  max-width: 66rem;
  margin: 0 auto;
  color: var(--ink-primary);
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 {
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.page-lede {
  max-width: 68ch;
  margin-top: 0.35rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
  line-height: 1.5;
}
.intake-stamp {
  display: grid;
  gap: 0.14rem;
  flex: none;
  min-width: 8.5rem;
  padding: 0.45rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  text-align: right;
}
.intake-stamp span { color: var(--ink-muted); font: 600 0.65rem/1.2 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.intake-stamp strong { color: var(--ink-primary); font: 650 0.8125rem/1.3 var(--font-mono); }
.intake-stamp small { color: var(--ink-muted); font: 500 0.6875rem/1.3 var(--font-mono); }
.step-rail {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--bg-panel);
}
.step-tab {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-height: 3.1rem;
  padding: 0.55rem 0.75rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  text-align: left;
  cursor: pointer;
}
.step-tab:last-child { border-right: 0; }
.step-tab:hover:not(:disabled) { background: var(--bg-elevated); color: var(--ink-primary); }
.step-tab:disabled { opacity: 0.45; cursor: not-allowed; }
.step-tab.is-active { background: var(--bg-active); color: var(--ink-primary); box-shadow: inset 0 -2px 0 var(--accent-teal); }
.step-tab.is-complete .step-number { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.step-number {
  display: grid;
  place-items: center;
  flex: none;
  width: 1.7rem;
  height: 1.7rem;
  border: 1px solid currentColor;
  border-radius: 50%;
  font: 600 0.6875rem/1 var(--font-mono);
}
.step-tab.is-active .step-number { border-color: var(--accent-teal); color: var(--accent-teal); }
.step-check { width: 0.85rem; height: 0.85rem; }
.step-label { font: 600 0.6875rem/1.3 var(--font-mono); letter-spacing: 0.03em; text-transform: uppercase; }
.form-error {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.65rem 0.8rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.8125rem;
  line-height: 1.5;
}
.form-error span { font: 700 0.6875rem/1.4 var(--font-mono); letter-spacing: 0.04em; text-transform: uppercase; color: var(--accent-coral); }
.wizard-form { display: grid; }
.step-sheet {
  display: grid;
  gap: 1.1rem;
  padding: 1.15rem clamp(1rem, 2vw, 1.4rem);
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.sheet-header {
  display: flex;
  align-items: flex-start;
  gap: 0.85rem;
  padding-bottom: 0.8rem;
  border-bottom: 1px solid var(--border-hairline);
}
.sheet-index {
  flex: none;
  display: grid;
  place-items: center;
  width: 2.35rem;
  height: 2.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--accent-teal);
  font: 650 0.8125rem/1 var(--font-mono);
}
.sheet-header > div { flex: 1; min-width: 0; }
.sheet-header h2 { font-size: 1.05rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.sheet-header p { margin-top: 0.2rem; color: var(--ink-muted); font-size: 0.8125rem; line-height: 1.5; }
.sheet-icon { flex: none; width: 1rem; height: 1rem; color: var(--accent-teal); margin-top: 0.2rem; }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.9rem; }
.field { display: grid; gap: 0.3rem; min-width: 0; }
.field-label { color: var(--ink-secondary); font: 600 0.6875rem/1.3 var(--font-mono); letter-spacing: 0.04em; text-transform: uppercase; }
.required-mark { color: var(--accent-coral); }
.text-input,
.text-area {
  width: 100%;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.875rem;
  line-height: 1.5;
}
.text-input { min-height: 2.6rem; padding: 0.45rem 0.65rem; }
.text-area { padding: 0.6rem 0.7rem; resize: vertical; min-height: 5.5rem; }
.text-input.is-mono,
.text-area.is-mono { font-family: var(--font-mono); font-size: 0.8125rem; }
.text-input::placeholder,
.text-area::placeholder { color: var(--ink-muted); }
.seniority-field { display: grid; gap: 0.45rem; margin: 0; padding: 0; border: 0; }
.seniority-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 0.45rem; }
.seniority-option {
  display: grid;
  gap: 0.14rem;
  padding: 0.5rem 0.55rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  text-align: left;
  cursor: pointer;
}
.seniority-option:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.seniority-option.is-selected { border-color: var(--accent-teal); background: var(--accent-teal-dim); color: var(--ink-primary); }
.option-label { font-size: 0.75rem; font-weight: 600; line-height: 1.3; }
.option-desc { color: var(--ink-muted); font: 500 0.65rem/1.3 var(--font-mono); }
.seniority-option.is-selected .option-desc { color: var(--accent-teal); }
.sheet-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-top: 0.85rem;
  border-top: 1px solid var(--border-hairline);
}
.sheet-hint { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  min-height: 2.55rem;
  padding: 0.45rem 0.9rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.8rem;
  font-weight: 650;
  cursor: pointer;
}
.primary-action:hover:not(:disabled) { filter: brightness(1.06); }
.primary-action:disabled { opacity: 0.45; cursor: not-allowed; }
.action-icon { width: 0.85rem; height: 0.85rem; flex: none; }
.text-action {
  min-height: 2.2rem;
  padding: 0.2rem 0.1rem;
  border: 0;
  background: transparent;
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.mode-switch {
  display: flex;
  flex: none;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-canvas);
}
.mode-button {
  min-height: 2.2rem;
  padding: 0.3rem 0.6rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.2 var(--font-mono);
  letter-spacing: 0.03em;
  cursor: pointer;
}
.mode-button:last-child { border-right: 0; }
.mode-button:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.mode-button.is-active { background: var(--accent-teal-dim); color: var(--accent-teal); }
.dropzone {
  display: grid;
  place-items: center;
  padding: 2rem 1rem;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  text-align: center;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.dropzone.is-dragging { border-color: var(--accent-teal); background: var(--accent-teal-dim); }
.dropzone-label { display: grid; justify-items: center; gap: 0.3rem; cursor: pointer; width: 100%; }
.dropzone-icon { width: 2rem; height: 2rem; color: var(--ink-muted); }
.dropzone.is-dragging .dropzone-icon { color: var(--accent-teal); }
.dropzone-file { color: var(--accent-teal); font: 600 0.78rem/1.4 var(--font-mono); overflow-wrap: anywhere; }
.dropzone-title { color: var(--ink-primary); font-size: 0.84rem; font-weight: 600; }
.dropzone-hint { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.state-inline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  padding: 0.7rem 0.8rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.8rem;
}
.state-error { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.loading-dot { width: 0.6rem; height: 0.6rem; border-radius: 50%; background: var(--accent-teal); animation: pulse 1.1s ease-in-out infinite; }
.empty-library {
  display: grid;
  justify-items: center;
  gap: 0.3rem;
  padding: 1.6rem 1rem;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  text-align: center;
}
.empty-icon { width: 1.6rem; height: 1.6rem; color: var(--ink-muted); }
.empty-title { font-size: 0.84rem; font-weight: 600; color: var(--ink-primary); }
.empty-hint { color: var(--ink-muted); font-size: 0.75rem; }
.empty-actions { display: flex; align-items: center; gap: 0.8rem; margin-top: 0.45rem; flex-wrap: wrap; justify-content: center; }
.text-link { color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; text-decoration: underline; text-underline-offset: 3px; }
.library-list { display: grid; gap: 0.45rem; margin: 0; padding: 0; border: 0; max-height: 18rem; overflow-y: auto; }
.library-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  cursor: pointer;
}
.library-row:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.library-row.is-selected { border-color: var(--accent-teal); background: var(--accent-teal-dim); }
.library-label { display: flex; align-items: center; gap: 0.6rem; min-width: 0; cursor: pointer; flex: 1; }
.library-radio { width: 1rem; height: 1rem; accent-color: var(--accent-teal); flex: none; }
.library-icon { width: 1rem; height: 1rem; color: var(--ink-muted); flex: none; }
.library-text { display: grid; gap: 0.1rem; min-width: 0; }
.library-name { font-size: 0.8125rem; font-weight: 600; color: var(--ink-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.library-meta { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.selected-stamp {
  flex: none;
  padding: 0.12rem 0.38rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-xs);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.review-sheet {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 0.75rem 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}
.review-kicker { color: var(--ink-muted); font: 600 0.65rem/1.3 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.review-title { margin-top: 0.15rem; font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); }
.review-meta { display: flex; gap: 0.4rem; flex-wrap: wrap; margin-top: 0.15rem; color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); text-transform: capitalize; }
.review-meta .is-ok { color: var(--accent-teal); font-weight: 600; }
.review-meta .is-missing { color: var(--accent-coral); font-weight: 600; }
.primary-action.is-submit { min-width: 10rem; }
.submit-spinner { width: 0.85rem; height: 0.85rem; border: 2px solid rgb(255 255 255 / 0.4); border-top-color: var(--accent-teal-ink); border-radius: 50%; animation: spin 0.8s linear infinite; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
@media (max-width: 820px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .intake-stamp { text-align: left; }
  .step-rail { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .step-tab:nth-child(2) { border-right: 0; }
  .step-tab:nth-child(-n+2) { border-bottom: 1px solid var(--border-hairline); }
  .seniority-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .sheet-header { flex-wrap: wrap; }
  .mode-switch { order: 3; flex-basis: 100%; }
  .mode-button { flex: 1; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .field-grid { grid-template-columns: minmax(0, 1fr); }
  .seniority-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .step-tab, .primary-action, .mode-button, .text-input, .text-action { min-height: 44px; }
  .sheet-footer { align-items: stretch; flex-direction: column; }
  .sheet-footer .primary-action { width: 100%; }
  .sheet-hint { order: 2; }
  .library-row { flex-wrap: wrap; }
  .selected-stamp { margin-left: 1.6rem; }
}
@media (prefers-reduced-motion: reduce) {
  .loading-dot, .submit-spinner { animation: none; }
  .dropzone { transition: none; }
}
</style>
