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
const resumeFileName = computed(() => resumeFile.value?.name ?? null)
const isDragging = ref<boolean>(false)
const notes = ref<string>('')

const libraryCvs = ref<ResumeUploadItemDto[]>([])
const isLoadingLibrary = ref<boolean>(false)
const libraryError = ref<string>('')
const selectedLibraryUploadId = ref<string>('')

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

const setResumeMode = (mode: 'paste' | 'upload' | 'library') => {
  resumeMode.value = mode
  if (mode === 'library') {
    fetchLibraryCvs()
  }
}

const formatBytes = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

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

const isCurrentResumeValid = computed(() => {
  if (resumeMode.value === 'paste') return resumeText.value.trim().length > 0
  if (resumeMode.value === 'upload') return resumeFile.value !== null
  if (resumeMode.value === 'library') return selectedLibraryUploadId.value.trim().length > 0
  return false
})

const hasResume = computed(() => isCurrentResumeValid.value)
const step1Valid = computed(() => companyName.value.trim().length > 0 && roleTitle.value.trim().length > 0)
const step3Valid = computed(() => isCurrentResumeValid.value)
const canSubmit = computed(() => step1Valid.value && isCurrentResumeValid.value && !isSubmitting.value)

const canNavigateToStep = (step: number) => {
  if (step <= currentStep.value) return true
  if (step > 1 && !step1Valid.value) return false
  if (step > 3 && !isCurrentResumeValid.value) return false
  return true
}

const goToStep = (step: number) => {
  if (!canNavigateToStep(step)) return
  errorMessage.value = ''
  currentStep.value = step
}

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

const handleDragOver = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = true
}

const handleDragLeave = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = false
}

const handleDrop = (e: DragEvent) => {
  e.preventDefault()
  isDragging.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return
  const file = files[0]
  if (file) validateAndSetFile(file)
}

const handleFileUpload = (e: Event) => {
  const target = e.target
  if (!target || !(target instanceof HTMLInputElement) || !target.files || target.files.length === 0) return
  const file = target.files[0]
  if (file) validateAndSetFile(file)
}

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
  if (currentStep.value < 4) currentStep.value += 1
}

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
      if (!file) throw new Error('Select a PDF resume.')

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
      if (!selectedLibraryUploadId.value) throw new Error('Select a CV from your library.')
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
  <div class="wizard-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('wizard.title') }}</h1>
        <p class="wb-page-lede">{{ $t('wizard.description') }}</p>
      </div>
      <span class="step-pill">Step {{ currentStep }} of 4</span>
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
          <span v-else>1</span>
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
        <span class="step-number">2</span>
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
          <span v-else>3</span>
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
        <span class="step-number">4</span>
        <span class="step-label">{{ $t('wizard.step4') }}</span>
      </button>
    </nav>

    <p v-if="errorMessage" class="wb-state wb-state-error" role="alert">
      {{ errorMessage }}
    </p>

    <form class="wizard-form" @submit.prevent="handleSubmit">
      <section v-show="currentStep === 1" class="step-sheet" aria-labelledby="step-1-title">
        <header class="sheet-header">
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
              class="wb-input"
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
              class="wb-input"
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
            class="wb-btn wb-btn-primary"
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
          <div>
            <div class="title-row">
              <h2 id="step-2-title">{{ $t('wizard.sourcesTitle') }}</h2>
              <span class="optional-tag">Optional</span>
            </div>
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
            class="wb-textarea is-mono"
          ></textarea>
        </div>

        <div class="field">
          <label class="field-label" for="wizard-notes">{{ $t('wizard.notesLabel') }}</label>
          <textarea
            id="wizard-notes"
            v-model="notes"
            rows="3"
            :placeholder="$t('wizard.notesPlaceholder')"
            class="wb-textarea"
          ></textarea>
        </div>

        <footer class="sheet-footer">
          <button type="button" class="wb-btn wb-btn-ghost" @click="currentStep = 1">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="button"
            data-testid="wizard-continue"
            class="wb-btn wb-btn-primary"
            @click="goToNextStep"
          >
            <span>{{ $t('wizard.continueResume') }}</span>
            <ChevronRight class="action-icon" aria-hidden="true" />
          </button>
        </footer>
      </section>

      <section v-show="currentStep === 3" class="step-sheet" aria-labelledby="step-3-title">
        <header class="sheet-header">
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
            class="wb-textarea is-mono"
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
            {{ $t('wizard.loadingLibrary') }}
          </div>

          <div v-else-if="libraryError" class="wb-state wb-state-error" role="alert">
            <span>{{ libraryError }}</span>
            <button type="button" class="wb-btn wb-btn-outline" @click="fetchLibraryCvs">{{ $t('common.retry') }}</button>
          </div>

          <div v-else-if="libraryCvs.length === 0" class="empty-library">
            <FileText class="empty-icon" aria-hidden="true" />
            <p class="empty-title">{{ $t('wizard.noLibraryCvs') }}</p>
            <p class="empty-hint">{{ $t('wizard.uploadCvFirst') }}</p>
            <div class="empty-actions">
              <button type="button" class="wb-btn wb-btn-primary" @click="setResumeMode('upload')">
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
          <button type="button" class="wb-btn wb-btn-ghost" @click="currentStep = 2">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="button"
            data-testid="wizard-continue"
            class="wb-btn wb-btn-primary"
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
            class="wb-textarea is-mono"
          ></textarea>
        </div>

        <div class="review-sheet">
          <div>
            <p class="review-title">{{ companyName || 'Company' }} · {{ roleTitle || 'Role' }}</p>
            <p class="review-meta">
              Seniority: <span>{{ seniority }}</span>
              <span aria-hidden="true">·</span>
              Resume:
              <span :class="hasResume ? 'is-ok' : 'is-missing'">{{ hasResume ? 'Added' : 'Not added' }}</span>
            </p>
          </div>
          <button type="button" class="wb-btn wb-btn-outline" @click="currentStep = 1">{{ $t('common.edit') }}</button>
        </div>

        <footer class="sheet-footer">
          <button type="button" class="wb-btn wb-btn-ghost" @click="currentStep = 3">
            ← {{ $t('common.back') }}
          </button>
          <button
            type="submit"
            data-testid="wizard-submit"
            class="wb-btn wb-btn-primary"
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
.wizard-page {
  display: grid;
  gap: 1.5rem;
  max-width: 62rem;
  margin: 0 auto;
  color: var(--ink-primary);
}

.step-pill {
  display: inline-flex;
  align-items: center;
  padding: 0.4rem 0.9rem;
  border-radius: var(--radius-pill);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-size: 0.82rem;
  font-weight: 700;
  white-space: nowrap;
}

.step-rail {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.6rem;
}

.step-tab {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  min-height: 3rem;
  padding: 0.55rem 0.9rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font-size: 0.84rem;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}

.step-tab:hover:not(:disabled) {
  background: var(--bg-elevated);
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.step-tab.is-active {
  border-color: var(--brand-blue);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
}

.step-tab.is-complete {
  color: var(--ink-primary);
}

.step-tab:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.step-number {
  display: grid;
  place-items: center;
  width: 1.65rem;
  height: 1.65rem;
  border-radius: 9999px;
  flex: none;
  background: var(--bg-elevated);
  font-size: 0.75rem;
  font-weight: 700;
}

.step-tab.is-active .step-number {
  background: var(--brand-blue);
  color: var(--accent-teal-ink);
}

.step-tab.is-complete .step-number {
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.step-check {
  width: 0.9rem;
  height: 0.9rem;
}

.step-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.step-sheet {
  display: grid;
  gap: 1.35rem;
  padding: clamp(1.35rem, 3vw, 2rem);
  border-radius: var(--radius-xl);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
}

.sheet-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.title-row {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}

.optional-tag {
  padding: 0.16rem 0.55rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-size: 0.72rem;
  font-weight: 600;
}

.sheet-header h2 {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}

.sheet-header p {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
  line-height: 1.5;
}

.sheet-icon {
  width: 1.3rem;
  height: 1.3rem;
  color: var(--brand-blue);
  flex: none;
}

.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.field {
  display: grid;
  gap: 0.45rem;
}

.field-label {
  font-size: 0.82rem;
  font-weight: 650;
  color: var(--ink-secondary);
}

.required-mark { color: var(--accent-coral); }
.is-mono { font-family: var(--font-mono); font-size: 0.84rem; }

.seniority-field {
  border: 0;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.6rem;
}

.seniority-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.65rem;
}

.seniority-option {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.15rem;
  padding: 0.75rem 0.95rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  text-align: left;
  cursor: pointer;
  transition: border-color 150ms ease, background-color 150ms ease;
}

.seniority-option:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}

.seniority-option.is-selected {
  border-color: var(--brand-blue);
  background: var(--bg-active);
}

.option-label { font-size: 0.875rem; font-weight: 700; }
.option-desc { font-size: 0.76rem; color: var(--ink-muted); }

.mode-switch {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  padding: 0.25rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
}

.mode-button {
  min-height: 2.2rem;
  padding: 0.35rem 0.85rem;
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 140ms ease, color 140ms ease;
}

.mode-button.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
  box-shadow: var(--shadow-low);
}

.dropzone {
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-canvas);
  transition: border-color 150ms ease, background-color 150ms ease;
}

.dropzone.is-dragging {
  border-color: var(--brand-blue);
  background: var(--bg-active);
}

.dropzone-label {
  display: grid;
  justify-items: center;
  gap: 0.45rem;
  padding: 2.5rem 1.5rem;
  text-align: center;
  cursor: pointer;
}

.dropzone-icon { width: 2rem; height: 2rem; color: var(--brand-blue); }
.dropzone-title, .dropzone-file { font-size: 0.92rem; font-weight: 650; color: var(--ink-primary); }
.dropzone-hint { font-size: 0.8rem; color: var(--ink-muted); }

.empty-library {
  display: grid;
  justify-items: center;
  gap: 0.5rem;
  padding: 2rem 1.25rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  text-align: center;
}

.empty-icon { width: 1.85rem; height: 1.85rem; color: var(--ink-muted); }
.empty-title { margin: 0; font-size: 0.95rem; font-weight: 650; }
.empty-hint { margin: 0; font-size: 0.84rem; color: var(--ink-muted); }
.empty-actions { display: flex; align-items: center; gap: 1rem; margin-top: 0.5rem; flex-wrap: wrap; }

.library-list {
  border: 0;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.5rem;
}

.library-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  cursor: pointer;
}

.library-row.is-selected {
  border-color: var(--brand-blue);
  background: var(--bg-active);
}

.library-label { display: flex; align-items: center; gap: 0.7rem; cursor: pointer; min-width: 0; }
.library-icon { width: 1.05rem; height: 1.05rem; color: var(--brand-blue); flex: none; }
.library-text { display: grid; min-width: 0; }
.library-name { font-size: 0.875rem; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.library-meta { font-size: 0.76rem; color: var(--ink-muted); }
.selected-stamp {
  padding: 0.2rem 0.6rem;
  border-radius: var(--radius-pill);
  background: var(--accent-green-dim);
  color: var(--accent-green-ink);
  font-size: 0.72rem;
  font-weight: 700;
}

.review-sheet {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 1rem 1.15rem;
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
}

.review-title { margin: 0; font-size: 0.95rem; font-weight: 700; color: var(--ink-primary); }
.review-meta { margin: 0.25rem 0 0; display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; font-size: 0.82rem; color: var(--ink-muted); }
.review-meta .is-ok { color: var(--accent-green); font-weight: 700; }
.review-meta .is-missing { color: var(--accent-coral); font-weight: 700; }

.sheet-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-top: 1rem;
  border-top: 1px solid var(--border-hairline);
}

.sheet-hint { font-size: 0.82rem; color: var(--ink-muted); }
.action-icon { width: 1rem; height: 1rem; flex: none; }
.text-link { color: var(--brand-blue); font-size: 0.84rem; font-weight: 600; text-decoration: none; }
.text-link:hover { text-decoration: underline; }
.state-inline { padding: 1rem; color: var(--ink-muted); font-size: 0.875rem; }

.submit-spinner {
  width: 0.9rem;
  height: 0.9rem;
  border: 2px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 780px) {
  .step-rail { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .field-grid { grid-template-columns: minmax(0, 1fr); }
  .seniority-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
