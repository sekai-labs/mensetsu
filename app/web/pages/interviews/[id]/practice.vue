<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const { t } = useI18n()
const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceQuestions } = useInterviewService()

const { data: questions, pending, error, refresh } = await useAsyncData(
  `practice-questions-${workspaceId.value}`,
  () => getWorkspaceQuestions(workspaceId.value)
)

const currentIndex = ref<number>(0)
const candidateNotes = ref<string>('')
const isTimerRunning = ref<boolean>(false)
const secondsElapsed = ref<number>(0)
let timerInterval: ReturnType<typeof setInterval> | null = null

type DraftStatus = 'idle' | 'saving' | 'saved' | 'unavailable'
const draftStatus = ref<DraftStatus>('idle')
let saveTimer: ReturnType<typeof setTimeout> | null = null
let pendingSave: { questionId: string; value: string } | null = null

/** Question currently shown, selected by `currentIndex`; null while loading or empty. */
const activeQuestion = computed(() => {
  const list = questions.value || []
  return list[currentIndex.value] || null
})

/** All practice questions returned by the loader; empty while loading. */
const questionList = computed(() => questions.value || [])
/** Number of loaded practice questions. */
const questionCount = computed(() => questionList.value.length)

/**
 * Builds the localStorage key for a question's draft in this workspace.
 * @param questionId Question identifier within the workspace.
 * @returns Namespaced key of the form `mensetsu:practice:<workspaceId>:<questionId>`.
 */
const draftStorageKey = (questionId: string) =>
  `mensetsu:practice:${workspaceId.value}:${questionId}`

/**
 * Writes the pending draft to localStorage, if any.
 * Stores non-blank text; blank text deletes the key. Updates `draftStatus` to
 * `saved` on success or `unavailable` when storage is blocked/full. No-op in SSR.
 */
const flushDraft = () => {
  if (!pendingSave) return
  if (typeof window === 'undefined') {
    pendingSave = null
    return
  }
  const { questionId, value } = pendingSave
  pendingSave = null
  try {
    if (value.trim()) window.localStorage.setItem(draftStorageKey(questionId), value)
    else window.localStorage.removeItem(draftStorageKey(questionId))
    draftStatus.value = 'saved'
  } catch {
    draftStatus.value = 'unavailable'
  }
}

/**
 * Switches the notes editor to a question and restores its saved draft.
 * Cancels any pending debounce timer, clears the textarea, then reads
 * localStorage (setting `saved` when text existed, `unavailable` on storage error).
 * @param questionId Question to load; omitting it clears the editor without reading storage.
 */
const loadDraft = (questionId?: string) => {
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
  candidateNotes.value = ''
  draftStatus.value = 'idle'
  if (!questionId || typeof window === 'undefined') return
  try {
    candidateNotes.value = window.localStorage.getItem(draftStorageKey(questionId)) ?? ''
    draftStatus.value = candidateNotes.value ? 'saved' : 'idle'
  } catch {
    draftStatus.value = 'unavailable'
  }
}

watch(
  () => activeQuestion.value?.id,
  (questionId, previousQuestionId) => {
    if (previousQuestionId) flushDraft()
    loadDraft(questionId)
  },
  { immediate: true }
)

watch(
  () => questions.value?.length ?? 0,
  (length) => {
    if (length > 0 && currentIndex.value >= length) currentIndex.value = length - 1
  }
)

/**
 * Debounced draft-save handler for the notes textarea.
 * Marks the draft `saving`, queues the current text and schedules {@link flushDraft}
 * 350 ms after the last keystroke; ignores input when no question is active.
 */
const handleNotesInput = () => {
  const question = activeQuestion.value
  if (!question) return
  draftStatus.value = 'saving'
  pendingSave = { questionId: question.id, value: candidateNotes.value }
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    saveTimer = null
    flushDraft()
  }, 350)
}

/** Localized status label for the current draft state; empty when idle. */
const draftStatusLabel = computed(() => {
  switch (draftStatus.value) {
    case 'saving': return t('practice.savingDraft')
    case 'saved': return t('practice.autoSaved')
    case 'unavailable': return t('practice.draftSaveFailed')
    default: return ''
  }
})

/**
 * Starts or stops the practice stopwatch.
 * Runs a 1 s interval that increments `secondsElapsed`; stopping clears it.
 * Does not reset elapsed time.
 */
const toggleTimer = () => {
  if (isTimerRunning.value) {
    if (timerInterval) clearInterval(timerInterval)
    timerInterval = null
    isTimerRunning.value = false
  } else {
    isTimerRunning.value = true
    timerInterval = setInterval(() => {
      secondsElapsed.value++
    }, 1000)
  }
}

/** Elapsed stopwatch time as zero-padded `MM:SS` (minutes are not capped at 99). */
const formattedTime = computed(() => {
  const mins = Math.floor(secondsElapsed.value / 60)
  const secs = secondsElapsed.value % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
})

/** Advances to the next question; no-op on the last one. */
const nextQuestion = () => {
  const list = questions.value || []
  if (currentIndex.value < list.length - 1) currentIndex.value++
}

/** Moves to the previous question; no-op on the first one. */
const prevQuestion = () => {
  if (currentIndex.value > 0) currentIndex.value--
}

/**
 * Selects a question by index, ignoring out-of-range values.
 * @param index Zero-based position within the loaded question list.
 */
const jumpToQuestion = (index: number) => {
  const list = questions.value || []
  if (index >= 0 && index < list.length) currentIndex.value = index
}

/**
 * Maps a question difficulty to the UI tone token used for its badge.
 * @param difficulty Raw difficulty string from the API (`easy`, `hard`, anything else).
 * @returns `teal` for easy, `coral` for hard, `amber` as the default.
 */
const difficultyTone = (difficulty: string) => {
  if (difficulty === 'easy') return 'teal'
  if (difficulty === 'hard') return 'coral'
  return 'amber'
}

onUnmounted(() => {
  if (timerInterval) clearInterval(timerInterval)
  if (saveTimer) clearTimeout(saveTimer)
  flushDraft()
})
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('practice.title') }}</h1>
        <p class="wb-page-lede">One question at a time. Time yourself, answer in your own words, and keep the draft in this browser.</p>
      </div>

      <div class="practice-toolbar">
        <div class="timer" role="group" aria-label="Practice timer">
          <span class="timer-dot" :data-running="isTimerRunning" aria-hidden="true" />
          <span class="timer-value" role="timer" aria-live="off">{{ formattedTime }}</span>
          <button
            type="button"
            class="timer-button"
            :aria-pressed="isTimerRunning"
            :aria-label="isTimerRunning ? 'Pause practice timer' : 'Start practice timer'"
            @click="toggleTimer"
          >
            {{ isTimerRunning ? $t('practice.pause') : $t('practice.start') }}
          </button>
        </div>

        <div class="question-nav" role="group" aria-label="Question navigation">
          <button
            type="button"
            class="nav-button"
            :disabled="!activeQuestion || currentIndex <= 0"
            aria-label="Previous question"
            @click="prevQuestion"
          >
            ←
          </button>
          <span class="nav-count" aria-live="polite">
            {{ questionCount ? `${currentIndex + 1} / ${questionCount}` : '—' }}
          </span>
          <button
            type="button"
            class="nav-button"
            :disabled="currentIndex >= questionCount - 1"
            aria-label="Next question"
            @click="nextQuestion"
          >
            →
          </button>
        </div>
      </div>
    </header>

    <div v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>{{ $t('practice.loadError') }}</h2>
      <p>{{ error.message || String(error) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">
        <RefreshCw class="action-icon" aria-hidden="true" />
        {{ $t('common.retry') }}
      </button>
    </div>

    <div v-else-if="pending" class="practice-loading" role="status" aria-busy="true" aria-label="Loading practice questions">
      <div class="wb-skeleton loading-line title" />
      <div class="wb-skeleton loading-line" />
      <div class="wb-skeleton loading-block" />
    </div>

    <div v-else-if="!questionCount" class="wb-state">
      {{ $t('practice.empty') }}
    </div>

    <div v-else-if="activeQuestion" class="wb-panel practice-sheet">
      <div class="wb-section-head">
        <div class="sheet-index">
          <span class="sheet-label">Question</span>
          <strong>{{ String(currentIndex + 1).padStart(2, '0') }} <span>/ {{ String(questionCount).padStart(2, '0') }}</span></strong>
        </div>
        <div class="sheet-tags">
          <span class="tag">{{ activeQuestion.category.replace(/_/g, ' ') }}</span>
          <span class="tag" :data-tone="difficultyTone(activeQuestion.difficulty)">
            {{ activeQuestion.difficulty }}
          </span>
        </div>
      </div>

      <section class="sheet-section" aria-labelledby="practice-question">
        <span class="sheet-number" aria-hidden="true">01</span>
        <div class="sheet-section-body">
          <h2 id="practice-question" class="prompt-text">{{ activeQuestion.question }}</h2>

          <p v-if="activeQuestion.context_or_trigger" class="prompt-context">
            {{ activeQuestion.context_or_trigger }}
          </p>

          <div v-if="activeQuestion.interviewer_intent" class="intent-note">
            <span class="intent-label">{{ $t('practice.targetInvariants') }}</span>
            <p>{{ activeQuestion.interviewer_intent }}</p>
          </div>
        </div>
      </section>

      <section class="sheet-section" aria-labelledby="practice-notes-label">
        <span class="sheet-number" aria-hidden="true">02</span>
        <div class="sheet-section-body">
          <div class="notes-heading">
            <label id="practice-notes-label" for="practice-notes" class="notes-title">
              {{ $t('practice.scratchpadTitle') }}
            </label>
            <span class="draft-status" :data-unavailable="draftStatus === 'unavailable'" aria-live="polite">
              {{ draftStatusLabel }}
            </span>
          </div>

          <textarea
            id="practice-notes"
            v-model="candidateNotes"
            rows="10"
            aria-describedby="practice-notes-help"
            :placeholder="$t('practice.scratchpadPlaceholder')"
            class="wb-textarea practice-notes"
            @input="handleNotesInput"
          />
          <p id="practice-notes-help" class="notes-help">
            {{ $t('practice.draftLocalNotice') }}
          </p>
        </div>
      </section>
    </div>

    <nav v-if="!error && !pending && questionCount" class="question-register" aria-label="Questions">
      <span class="register-label">Questions</span>
      <ol>
        <li v-for="(question, idx) in questionList" :key="question.id">
          <button
            type="button"
            :aria-current="currentIndex === idx ? 'step' : undefined"
            :aria-label="`Question ${idx + 1} of ${questionCount}`"
            @click="jumpToQuestion(idx)"
          >
            {{ String(idx + 1).padStart(2, '0') }}
          </button>
        </li>
      </ol>
    </nav>
  </div>
</template>

<style scoped>
.practice-toolbar { display: flex; align-items: center; gap: 0.65rem; flex-wrap: wrap; }

.timer {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.3rem;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  padding: 0.3rem 0.6rem;
}

.timer-dot { width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--ink-muted); }
.timer-dot[data-running="true"] { background: var(--accent-teal); }
.timer-value { min-width: 3.2rem; color: var(--ink-primary); font: 650 0.92rem/1 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.timer-button { border: 0; background: transparent; color: var(--accent-teal); font-size: 0.76rem; font-weight: 600; text-decoration: underline; cursor: pointer; }

.question-nav { display: inline-flex; align-items: center; gap: 0.35rem; }
.nav-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 2.2rem;
  min-height: 2.2rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.9rem;
  cursor: pointer;
}
.nav-button:hover:not(:disabled) { border-color: var(--accent-teal); color: var(--accent-teal); }
.nav-button:disabled { opacity: 0.4; cursor: not-allowed; }
.nav-count { min-width: 3.4rem; color: var(--ink-muted); font: 600 0.72rem/1 "JetBrains Mono", ui-monospace, monospace; text-align: center; font-variant-numeric: tabular-nums; }

.practice-sheet { max-width: 68rem; }
.sheet-index { display: flex; align-items: baseline; gap: 0.5rem; }
.sheet-label { color: var(--ink-muted); font: 600 0.66rem/1 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.sheet-index strong { color: var(--accent-teal); font: 650 1.2rem/1 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.sheet-index strong span { color: var(--ink-muted); font-size: 0.8rem; font-weight: 500; }

.sheet-tags { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; }
.tag {
  border: 1px solid var(--border-hairline);
  border-radius: 2px;
  background: var(--bg-canvas);
  padding: 0.18rem 0.45rem;
  color: var(--ink-muted);
  font: 600 0.64rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}
.tag[data-tone="teal"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.tag[data-tone="amber"] { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.tag[data-tone="coral"] { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }

.sheet-section { display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: 0.75rem; padding: 1.1rem 1.2rem; align-items: start; }
.sheet-section + .sheet-section { border-top: 1px solid var(--border-hairline); }
.sheet-number { color: var(--accent-teal); font: 600 0.74rem/1.5 "JetBrains Mono", ui-monospace, monospace; }
.sheet-section-body { min-width: 0; }

.prompt-text { margin: 0; max-width: 65ch; color: var(--ink-primary); font-size: 1.05rem; font-weight: 600; line-height: 1.5; }
.prompt-context { max-width: 65ch; margin: 0.55rem 0 0; border-left: 1px solid var(--border-strong); padding-left: 0.7rem; color: var(--ink-muted); font-size: 0.825rem; line-height: 1.55; }
.intent-note { max-width: 65ch; margin-top: 0.85rem; border: 1px solid var(--border-hairline); border-radius: 3px; background: var(--bg-canvas); padding: 0.65rem 0.8rem; }
.intent-label { color: var(--accent-teal); font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.intent-note p { margin: 0.25rem 0 0; color: var(--ink-secondary); font-size: 0.82rem; line-height: 1.55; }

.notes-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.5rem; }
.notes-title { color: var(--ink-primary); font-size: 0.9rem; font-weight: 600; }
.draft-status { color: var(--ink-muted); font: 500 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace; }
.draft-status[data-unavailable="true"] { color: var(--accent-coral); }

.practice-notes {
  min-height: 16rem;
  resize: vertical;
  background: var(--bg-terminal);
  font: 400 0.86rem/1.6 "JetBrains Mono", ui-monospace, monospace;
}

.notes-help { margin: 0.45rem 0 0; color: var(--ink-muted); font-size: 0.74rem; }

.question-register { padding-top: 0.85rem; border-top: 1px solid var(--border-hairline); }
.register-label { color: var(--ink-muted); font: 600 0.64rem/1.2 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.question-register ol { display: flex; gap: 0.3rem; max-width: 100%; margin: 0.5rem 0 0; padding: 0 0 0.35rem; overflow-x: auto; list-style: none; }
.question-register li { flex: none; }
.question-register button {
  min-width: 2.2rem;
  min-height: 2.2rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font: 600 0.7rem/1 "JetBrains Mono", ui-monospace, monospace;
  cursor: pointer;
}
.question-register button:hover { border-color: var(--accent-teal); color: var(--accent-teal); }
.question-register button[aria-current="step"] { border-color: var(--accent-teal); background: var(--accent-teal-dim); color: var(--accent-teal); }

.action-icon { width: 0.85rem; height: 0.85rem; }
.practice-loading { display: grid; gap: 0.75rem; }
.loading-line { width: 100%; height: 0.8rem; }
.loading-line.title { width: 46%; }
.loading-block { width: 100%; height: 12rem; }

@media (max-width: 560px) {
  .sheet-section { grid-template-columns: 1.5rem minmax(0, 1fr); padding: 0.9rem; }
  .nav-button, .question-register button { min-width: 44px; min-height: 44px; }
}
</style>
