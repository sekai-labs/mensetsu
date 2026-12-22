<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { ResumeUploadItemDto } from '~/features/interviews/models/interview.model'
import {
  FileText,
  UploadCloud,
  Download,
  Trash2,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  X,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const { t } = useI18n()
const {
  listResumeUploads,
  deleteResumeUpload,
  getResumeDownloadUrl,
  createResumeUpload,
  uploadResumeFileToSignedUrl,
  completeResumeUpload,
} = useInterviewService()

const MAX_FILE_SIZE = 5 * 1024 * 1024

const cvList = ref<ResumeUploadItemDto[]>([])
const isLoading = ref<boolean>(true)
const fetchError = ref<string>('')

const cvUploadInput = ref<HTMLInputElement | null>(null)
const isDragging = ref<boolean>(false)
const isProcessingUploads = ref<boolean>(false)

/**
 * Opens the hidden file picker unless an upload batch is already processing.
 */
const openCvFilePicker = () => {
  if (!isProcessingUploads.value) cvUploadInput.value?.click()
}

interface FileUploadStatus {
  id: string
  name: string
  size: number
  status: 'pending' | 'uploading' | 'success' | 'error'
  error?: string
}
const uploadQueue = ref<FileUploadStatus[]>([])

const deleteTarget = ref<ResumeUploadItemDto | null>(null)
const deleteDialogRef = ref<HTMLElement | null>(null)
const deleteTrigger = ref<HTMLElement | null>(null)
const isDeleting = ref<boolean>(false)
const deleteError = ref<string>('')

/**
 * Number of queued uploads currently in the `error` state.
 *
 * @returns Count of failed upload items.
 */
const uploadFailureCount = computed(
  () => uploadQueue.value.filter((item) => item.status === 'error').length,
)

/**
 * Formats a byte count as B/KB/MB for display.
 *
 * @param bytes Size in bytes.
 * @returns Human-readable size with 1-2 decimals for larger units.
 */
const formatBytes = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

/**
 * Formats an ISO date string as a localized date/time for display.
 *
 * @param dateStr Raw date string from the API.
 * @returns Localized date/time text, or the input on parse failure.
 */
const formatDate = (dateStr: string): string => {
  try {
    return new Date(dateStr).toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return dateStr
  }
}

/**
 * Loads the user's resume uploads into `cvList`.
 *
 * Toggles `isLoading`, clears `fetchError`, maps 401 to session-expired, and
 * falls back to a generic fetch error for other failures.
 *
 * @returns Resolves when the request settles.
 */
const loadCvList = async () => {
  isLoading.value = true
  fetchError.value = ''
  try {
    cvList.value = await listResumeUploads()
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { statusCode?: number; data?: { error?: { message?: string } }; message?: string }
      if (apiErr.statusCode === 401) {
        fetchError.value = t('cvs.unauthorizedError') || 'Session expired. Please sign in.'
      } else {
        fetchError.value = apiErr.data?.error?.message || apiErr.message || t('cvs.fetchError')
      }
    } else {
      fetchError.value = t('cvs.fetchError')
    }
  } finally {
    isLoading.value = false
  }
}

/**
 * Validates a candidate resume file before upload.
 *
 * @param file File selected or dropped by the user.
 * @returns A translated validation message, or `null` when the file is a
 * non-empty PDF no larger than 5 MiB.
 */
const validatePdfFile = (file: File): string | null => {
  if (!file.name.toLowerCase().endsWith('.pdf')) {
    return t('cvs.invalidExtension')
  }
  if (file.type && file.type !== 'application/pdf') {
    return t('cvs.invalidMimeType')
  }
  if (file.size <= 0) {
    return t('cvs.fileEmpty')
  }
  if (file.size > MAX_FILE_SIZE) {
    return t('cvs.fileTooLarge')
  }
  return null
}

/**
 * Uploads a batch of files sequentially through presign, PUT, and completion.
 *
 * Skips when the batch is empty or another batch is processing. Adds a queue
 * row per file and mutates its status through pending/uploading/success/error.
 * Refreshes `cvList` after the batch finishes.
 *
 * @param files FileList or array from the picker or drop handler.
 * @returns Resolves after all files are attempted and the list reloads.
 */
const processFiles = async (files: FileList | File[]) => {
  if (files.length === 0 || isProcessingUploads.value) return

  const fileArray = Array.from(files)
  const newStatuses: FileUploadStatus[] = fileArray.map((f, idx) => ({
    id: `${Date.now()}-${idx}-${f.name}`,
    name: f.name,
    size: f.size,
    status: 'pending',
  }))
  uploadQueue.value = [...uploadQueue.value, ...newStatuses]

  isProcessingUploads.value = true

  for (let i = 0; i < fileArray.length; i++) {
    const file = fileArray[i]
    const statusItem = uploadQueue.value.find((item) => item.id === newStatuses[i]!.id)
    if (!statusItem) continue
    statusItem.status = 'uploading'

    const validationError = validatePdfFile(file)
    if (validationError) {
      statusItem.status = 'error'
      statusItem.error = validationError
      continue
    }

    try {
      const presign = await createResumeUpload({
        filename: file.name,
        size_bytes: file.size,
        content_type: 'application/pdf',
      })

      await uploadResumeFileToSignedUrl(presign.upload_url, file)

      const completeRes = await completeResumeUpload(presign.upload_id)
      if (completeRes.status !== 'completed') {
        throw new Error(t('cvs.completionFailed') || 'Upload could not be confirmed')
      }

      statusItem.status = 'success'
    } catch (err: unknown) {
      statusItem.status = 'error'
      if (err && typeof err === 'object') {
        const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
        statusItem.error = apiErr.data?.error?.message || apiErr.message || t('cvs.uploadFailed')
      } else {
        statusItem.error = t('cvs.uploadFailed')
      }
    }
  }

  isProcessingUploads.value = false
  await loadCvList()
}

/**
 * Handles the hidden file input's change event.
 *
 * Forwards selected files to `processFiles` and resets the input so the same
 * file can be re-selected.
 *
 * @param e Change event from the file input.
 */
const handleFileSelect = (e: Event) => {
  const target = e.target as HTMLInputElement
  if (target?.files) {
    processFiles(target.files)
    target.value = ''
  }
}

let dragDepth = 0

/**
 * Tracks dragenter depth and marks the drop zone active.
 *
 * @param e Drag event; default action is prevented.
 */
const handleDragEnter = (e: DragEvent) => {
  e.preventDefault()
  dragDepth += 1
  isDragging.value = true
}

/**
 * Prevents the browser default and advertises a copy drop effect.
 *
 * @param e Drag event over the drop zone.
 */
const handleDragOver = (e: DragEvent) => {
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
}

/**
 * Decrements drag depth and clears the active state once all children are left.
 *
 * @param e Drag event leaving the drop zone.
 */
const handleDragLeave = (e: DragEvent) => {
  e.preventDefault()
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) isDragging.value = false
}

/**
 * Handles a file drop, resetting drag state and uploading the dropped files.
 *
 * @param e Drop event carrying `dataTransfer.files`.
 */
const handleDrop = (e: DragEvent) => {
  e.preventDefault()
  dragDepth = 0
  isDragging.value = false
  if (e.dataTransfer?.files) {
    processFiles(e.dataTransfer.files)
  }
}

/**
 * Empties the upload status queue.
 */
const clearUploadQueue = () => {
  uploadQueue.value = []
}

/**
 * Opens the delete-confirmation dialog for a resume upload.
 *
 * Remembers the triggering element so focus can return after close and clears
 * any previous delete error.
 *
 * @param cv Upload row targeted for deletion.
 * @param event Optional click event used to capture the trigger element.
 */
const openDeleteConfirm = (cv: ResumeUploadItemDto, event?: MouseEvent) => {
  deleteTrigger.value = (event?.currentTarget as HTMLElement | null) ?? null
  deleteTarget.value = cv
  deleteError.value = ''
}

/**
 * Closes the delete dialog, clears its error, and restores focus to the trigger.
 */
const closeDeleteConfirm = () => {
  deleteTarget.value = null
  deleteError.value = ''
  void nextTick(() => deleteTrigger.value?.focus())
}

watch(deleteTarget, async (target) => {
  if (!target) return
  await nextTick()
  deleteDialogRef.value?.querySelector<HTMLElement>('[data-dialog-autofocus]')?.focus()
})

/**
 * Deletes the targeted resume upload and reloads the list.
 *
 * No-ops without a target or while a delete is already running. Maps 409 to a
 * conflict message and shows API/generic errors in `deleteError`.
 *
 * @returns Resolves when deletion and refresh finish.
 */
const executeDelete = async () => {
  if (!deleteTarget.value || isDeleting.value) return
  isDeleting.value = true
  deleteError.value = ''
  try {
    await deleteResumeUpload(deleteTarget.value.upload_id)
    closeDeleteConfirm()
    await loadCvList()
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { statusCode?: number; data?: { error?: { message?: string } }; message?: string }
      if (apiErr.statusCode === 409) {
        deleteError.value = t('cvs.deleteConflict')
      } else {
        deleteError.value = apiErr.data?.error?.message || apiErr.message || t('cvs.deleteFailed')
      }
    } else {
      deleteError.value = t('cvs.deleteFailed')
    }
  } finally {
    isDeleting.value = false
  }
}

onMounted(() => {
  loadCvList()
})
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('cvs.title') }}</h1>
        <p class="page-lede">{{ $t('cvs.description') }}</p>
      </div>
    </header>

    <section
      class="upload-sheet"
      :class="{ 'is-dragging': isDragging }"
      aria-labelledby="cv-upload-title"
      @dragenter="handleDragEnter"
      @dragover="handleDragOver"
      @dragleave="handleDragLeave"
      @drop="handleDrop"
    >
      <div class="upload-copy">
        <h2 id="cv-upload-title" class="upload-title">{{ $t('cvs.badge') }}</h2>
        <span id="cv-upload-limit" class="upload-limit">{{ $t('cvs.dropzoneLimit') }}</span>
      </div>

      <input
        ref="cvUploadInput"
        type="file"
        multiple
        accept=".pdf,application/pdf"
        class="sr-only"
        id="cv-upload-input"
        tabindex="-1"
        aria-hidden="true"
        data-testid="cv-multi-upload-input"
        @change="handleFileSelect"
      >

      <button
        type="button"
        class="upload-button"
        :disabled="isProcessingUploads"
        aria-controls="cv-upload-input"
        aria-describedby="cv-upload-limit"
        @click="openCvFilePicker"
      >
        <UploadCloud class="action-icon" aria-hidden="true" />
        <span>{{ isProcessingUploads ? $t('cvs.uploading') : $t('cvs.dropzone') }}</span>
      </button>
    </section>

    <section v-if="uploadQueue.length > 0" class="upload-register" aria-live="polite">
      <div class="register-head">
        <span>
          {{ $t('cvs.uploadStatus') }}
          <span class="register-count">
            · {{ uploadQueue.length }} {{ uploadQueue.length === 1 ? 'file' : 'files' }}
            <template v-if="uploadFailureCount > 0"> · {{ uploadFailureCount }} failed</template>
          </span>
        </span>
        <button
          v-if="!isProcessingUploads"
          type="button"
          class="text-button"
          @click="clearUploadQueue"
        >
          {{ $t('common.clear') }}
        </button>
      </div>

      <ol class="upload-rows">
        <li v-for="item in uploadQueue" :key="item.id" class="upload-row">
          <FileText class="row-icon" aria-hidden="true" />
          <div class="row-main">
            <span class="upload-name">{{ item.name }}</span>
            <span class="upload-size">{{ formatBytes(item.size) }}</span>
          </div>
          <div class="row-state">
            <span v-if="item.status === 'pending'" class="state-stamp is-pending" role="status">
              {{ $t('cvs.queued') }}
            </span>
            <span v-else-if="item.status === 'uploading'" class="state-stamp is-progress" role="status">
              <span class="state-mark" aria-hidden="true"></span>
              {{ $t('cvs.uploading') }}
            </span>
            <span v-else-if="item.status === 'success'" class="state-stamp is-success" role="status">
              <CheckCircle2 class="stamp-icon" aria-hidden="true" />
              {{ $t('cvs.uploaded') }}
            </span>
            <span v-else-if="item.status === 'error'" class="state-stamp is-error" role="alert">
              <AlertCircle class="stamp-icon" aria-hidden="true" />
              {{ item.error }}
            </span>
          </div>
        </li>
      </ol>
    </section>

    <section class="library-register" aria-labelledby="cv-library-title">
      <div class="section-heading">
        <div>
          <h2 id="cv-library-title">
            {{ $t('cvs.libraryTitle') }}
            <span v-if="!isLoading" class="register-count">({{ cvList.length }})</span>
          </h2>
        </div>
        <button
          type="button"
          class="icon-button"
          :disabled="isLoading"
          :aria-label="$t('common.refresh')"
          @click="loadCvList"
        >
          <RefreshCw class="action-icon" :class="{ 'is-spinning': isLoading }" aria-hidden="true" />
        </button>
      </div>

      <div v-if="isLoading" class="loading-register" role="status" aria-busy="true">
        <span class="sr-only">{{ $t('cvs.loading') }}</span>
        <div v-for="n in 3" :key="n" class="loading-row">
          <span class="loading-line loading-index"></span>
          <span class="loading-line loading-main"></span>
          <span class="loading-line loading-side"></span>
        </div>
      </div>

      <div v-else-if="fetchError" class="state-message state-error" role="alert">
        <p>{{ fetchError }}</p>
        <button type="button" class="text-button" @click="loadCvList">
          {{ $t('common.retry') }}
        </button>
      </div>

      <div v-else-if="cvList.length === 0" class="state-message state-empty">
        <div>
          <p class="empty-title">{{ $t('cvs.noCvs') }}</p>
          <p class="empty-hint">{{ $t('cvs.noCvsHint') }}</p>
        </div>
      </div>

      <ol v-else class="cv-rows">
        <li v-for="(cv, index) in cvList" :key="cv.upload_id" class="cv-row">
          <span class="row-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="row-main">
            <FileText class="row-icon" aria-hidden="true" />
            <div class="row-copy">
              <span class="cv-name">{{ cv.filename }}</span>
              <span class="row-meta">
                <span>{{ $t('cvs.tableSize') }} <b>{{ formatBytes(cv.size_bytes) }}</b></span>
                <span aria-hidden="true" class="meta-sep">/</span>
                <span>{{ $t('cvs.tableUploaded') }} <time :datetime="cv.created_at">{{ formatDate(cv.created_at) }}</time></span>
              </span>
            </div>
          </div>
          <div class="row-actions">
            <a
              :href="getResumeDownloadUrl(cv.upload_id)"
              download
              class="row-action"
              :aria-label="`${$t('cvs.download')} ${cv.filename}`"
            >
              <Download class="action-icon" aria-hidden="true" />
              {{ $t('cvs.download') }}
            </a>
            <button
              type="button"
              class="row-action is-danger"
              :aria-label="`${$t('cvs.delete')} ${cv.filename}`"
              @click="openDeleteConfirm(cv, $event)"
            >
              <Trash2 class="action-icon" aria-hidden="true" />
              {{ $t('cvs.delete') }}
            </button>
          </div>
        </li>
      </ol>
    </section>

    <div
      v-if="deleteTarget"
      class="delete-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-dialog-title"
      aria-describedby="delete-dialog-description"
      @keydown.esc="closeDeleteConfirm"
      @click.self="closeDeleteConfirm"
    >
      <div ref="deleteDialogRef" class="delete-sheet">
        <div class="sheet-head">
          <div class="sheet-title">
            <AlertCircle class="stamp-icon" aria-hidden="true" />
            <h2 id="delete-dialog-title">{{ $t('cvs.deleteModalTitle') }}</h2>
          </div>
          <button
            type="button"
            class="icon-button"
            aria-label="Close dialog"
            @click="closeDeleteConfirm"
          >
            <X class="action-icon" aria-hidden="true" />
          </button>
        </div>

        <p id="delete-dialog-description" class="sheet-desc">
          {{ $t('cvs.deleteModalDesc', { filename: deleteTarget.filename }) }}
        </p>

        <div v-if="deleteError" class="state-message state-error" role="alert">
          {{ deleteError }}
        </div>

        <div class="sheet-actions">
          <button
            type="button"
            class="button-secondary"
            :disabled="isDeleting"
            @click="closeDeleteConfirm"
          >
            {{ $t('common.cancel') }}
          </button>
          <button
            type="button"
            class="button-danger"
            data-dialog-autofocus
            :disabled="isDeleting"
            :aria-busy="isDeleting"
            @click="executeDelete"
          >
            {{ $t('common.delete') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.15rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 { font-size: 1.5rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.page-lede { max-width: 62ch; margin-top: 0.35rem; color: var(--ink-secondary); font-size: 0.875rem; }
.upload-sheet {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 1.1rem 1.2rem;
}
.upload-sheet.is-dragging { border: 2px dashed var(--accent-teal); background: var(--accent-teal-dim); }
.upload-copy { display: grid; gap: 0.25rem; min-width: 0; }
.upload-title { font-size: 0.9375rem; font-weight: 600; color: var(--ink-primary); margin: 0; }
.upload-limit { color: var(--ink-muted); font-size: 0.78rem; line-height: 1.5; }
.upload-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  flex: none;
  min-height: 2.4rem;
  padding: 0.45rem 1rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.84rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 140ms ease;
}
.upload-button:hover:not(:disabled) { background: var(--btn-primary-hover); }
.upload-button:disabled { opacity: 0.55; cursor: not-allowed; }
.action-icon { width: 0.95rem; height: 0.95rem; flex: none; }
.upload-register,
.library-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 1rem 0;
}
.register-head,
.section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 0.7rem;
  border-bottom: 1px solid var(--border-hairline);
}
.register-head { font-size: 0.8125rem; font-weight: 600; color: var(--ink-primary); }
.section-heading h2 { display: flex; align-items: baseline; gap: 0.4rem; font-size: 1rem; line-height: 1.25; font-weight: 600; letter-spacing: -0.01em; color: var(--ink-primary); }
.register-count { color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.upload-rows,
.cv-rows { margin: 0; padding: 0; list-style: none; }
.upload-row { display: grid; grid-template-columns: 1rem minmax(0, 1fr) auto; gap: 0.65rem; align-items: center; padding: 0.65rem 0.1rem; border-bottom: 1px solid var(--border-hairline); }
.upload-row:last-child { border-bottom: 0; }
.row-icon { width: 0.95rem; height: 0.95rem; color: var(--accent-teal); flex: none; }
.row-main { display: flex; align-items: center; gap: 0.6rem; min-width: 0; }
.upload-row .row-main { display: grid; gap: 0.15rem; }
.upload-name { font-size: 0.8125rem; font-weight: 600; color: var(--ink-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.upload-size { color: var(--ink-muted); font: 500 0.6875rem/1.3 var(--font-mono); }
.row-state { justify-self: end; text-align: right; min-width: 0; max-width: 55%; }
.state-stamp { display: inline-flex; align-items: center; gap: 0.3rem; color: var(--ink-muted); font: 600 0.6875rem/1.3 var(--font-mono); text-transform: uppercase; letter-spacing: 0.03em; }
.state-mark { width: 0.42rem; height: 0.42rem; border-radius: 50%; background: var(--accent-amber); }
.state-stamp.is-progress { color: var(--accent-amber); }
.state-stamp.is-success { color: var(--accent-teal); }
.state-stamp.is-error { color: var(--accent-coral); text-transform: none; text-align: left; }
.stamp-icon { width: 0.85rem; height: 0.85rem; flex: none; }
.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  min-width: 2.2rem;
  min-height: 2.2rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  cursor: pointer;
}
.icon-button:hover:not(:disabled) { border-color: var(--border-strong); color: var(--ink-primary); background: var(--bg-elevated); }
.icon-button:disabled { opacity: 0.45; cursor: not-allowed; }
.is-spinning { animation: spin 1s linear infinite; }
.cv-row { display: grid; grid-template-columns: 2.25rem minmax(0, 1fr) auto; gap: 0.75rem; align-items: center; padding: 0.8rem 0.25rem; border-bottom: 1px solid var(--border-hairline); }
.cv-row:hover { background: var(--bg-elevated); }
.cv-row:last-child { border-bottom: 0; }
.row-index { color: var(--ink-muted); font: 600 0.72rem/1.4 var(--font-mono); align-self: start; padding-top: 0.1rem; font-variant-numeric: tabular-nums; }
.cv-row .row-main { align-items: flex-start; min-width: 0; }
.row-copy { display: grid; gap: 0.22rem; min-width: 0; }
.cv-name { font-size: 0.875rem; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }
.row-meta { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; color: var(--ink-muted); font-size: 0.75rem; }
.row-meta b { font-weight: 600; color: var(--ink-secondary); font-family: var(--font-mono); }
.row-meta time { font-family: var(--font-mono); font-size: 0.6875rem; font-variant-numeric: tabular-nums; }
.meta-sep { color: var(--border-strong); }
.row-actions { display: flex; align-items: center; gap: 0.4rem; flex: none; }
.row-action {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  min-height: 2rem;
  padding: 0.3rem 0.55rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  white-space: nowrap;
}
.row-action:hover { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); text-decoration: underline; text-underline-offset: 3px; }
.row-action.is-danger { color: var(--accent-coral); }
.row-action.is-danger:hover { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); }
.loading-register { padding-top: 0.1rem; }
.loading-row { display: grid; grid-template-columns: 2.25rem minmax(0, 1fr) 6rem; gap: 0.85rem; align-items: center; padding: 0.95rem 0.1rem; border-bottom: 1px solid var(--border-hairline); }
.loading-line { height: 0.75rem; border-radius: var(--radius-sm); background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%); background-size: 200% 100%; animation: loading-sweep 1.4s ease-in-out infinite; }
.loading-index { width: 1.4rem; }
.loading-main { width: min(100%, 26rem); }
.loading-side { width: 5rem; justify-self: end; }
.state-message { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin: 0.75rem 0; padding: 0.9rem 1rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-md); background: var(--bg-canvas); color: var(--ink-secondary); font-size: 0.84rem; line-height: 1.5; }
.state-error { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.state-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 2rem 1rem;
  text-align: center;
  gap: 0.35rem;
}
.empty-title { margin: 0; color: var(--ink-primary); font-weight: 600; font-size: 0.875rem; }
.empty-hint { margin: 0; max-width: 32rem; font-size: 0.78rem; color: var(--ink-muted); }
.text-button { border: 0; background: none; padding: 0; color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.delete-overlay { position: fixed; z-index: 60; inset: 0; display: grid; place-items: center; padding: 1rem; background: rgb(15 23 42 / 0.32); }
.delete-sheet { width: min(100%, 32rem); display: grid; gap: 0.85rem; padding: 1.2rem; background: var(--bg-panel); border: 1px solid var(--border-strong); border-radius: var(--radius-md); box-shadow: 0 18px 48px rgb(15 23 42 / 0.18); }
.sheet-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
.sheet-title { display: flex; align-items: center; gap: 0.45rem; color: var(--accent-coral); }
.sheet-title h2 { font-size: 1.05rem; font-weight: 600; color: var(--ink-primary); }
.sheet-desc { color: var(--ink-secondary); font-size: 0.84rem; line-height: 1.55; }
.sheet-actions { display: flex; justify-content: flex-end; gap: 0.55rem; padding-top: 0.25rem; }
.button-secondary,
.button-danger { min-height: 2.4rem; padding: 0.4rem 0.85rem; border-radius: var(--radius-sm); font-size: 0.78rem; font-weight: 600; cursor: pointer; }
.button-secondary { border: 1px solid var(--border-hairline); background: var(--bg-canvas); color: var(--ink-primary); }
.button-secondary:hover:not(:disabled) { border-color: var(--border-strong); background: var(--bg-elevated); }
.button-danger { border: 1px solid var(--accent-coral); background: var(--accent-coral); color: var(--bg-terminal); font-weight: 650; }
.button-danger:hover:not(:disabled) { filter: brightness(1.06); }
.button-secondary:disabled,
.button-danger:disabled { opacity: 0.55; cursor: not-allowed; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes loading-sweep { to { background-position: -200% 0; } }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 700px) {
  .cv-row { grid-template-columns: 2rem minmax(0, 1fr); gap: 0.55rem; }
  .row-actions { grid-column: 2; justify-self: start; gap: 0.5rem; }
  .row-action { min-height: 44px; padding-inline: 0.35rem; }
  .upload-sheet { align-items: flex-start; flex-direction: column; }
  .upload-button { width: 100%; min-height: 44px; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .register-head { align-items: flex-start; flex-wrap: wrap; }
  .upload-row { grid-template-columns: 1rem minmax(0, 1fr); gap: 0.5rem; }
  .row-state { grid-column: 2; justify-self: start; max-width: 100%; text-align: left; }
  .section-heading { align-items: flex-start; }
  .icon-button { min-width: 44px; min-height: 44px; }
  .sheet-actions { flex-direction: column-reverse; }
  .button-secondary, .button-danger { width: 100%; min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .loading-line, .is-spinning { animation: none; } }
</style>
