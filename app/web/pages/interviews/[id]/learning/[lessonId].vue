<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import LearningDiagram from '~/components/learning/LearningDiagram.vue'
import SkillPracticePanel from '~/components/learning/SkillPracticePanel.vue'
import WorkspaceChatPanel from '~/components/learning/WorkspaceChatPanel.vue'
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Circle,
  Loader2,
  MessageSquare,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const router = useRouter()
const workspaceId = computed(() => String(route.params.id))
const lessonId = computed(() => String(route.params.lessonId))
const {
  getWorkspaceLearning,
  getWorkspaceLearningUnit,
  toggleLearningUnitCompleted,
  deepenLearningUnit,
} = useInterviewService()

const { data: currentLesson, pending, error, refresh } = await useAsyncData(
  `learning-unit-${workspaceId.value}-${lessonId.value}`,
  () => getWorkspaceLearningUnit(workspaceId.value, lessonId.value)
)

const { data: allUnits } = await useAsyncData(
  `learning-plan-nav-${workspaceId.value}`,
  () => getWorkspaceLearning(workspaceId.value)
)

const activeSessionIndex = ref<number>(0)
const isToggling = ref(false)
const toggleError = ref(false)
const isDeepening = ref(false)
const deepenError = ref<string | null>(null)
const deepenNotice = ref<string | null>(null)
let deepenPollTimer: ReturnType<typeof setInterval> | null = null

const stopDeepenPoll = () => {
  if (deepenPollTimer) {
    clearInterval(deepenPollTimer)
    deepenPollTimer = null
  }
}

onUnmounted(stopDeepenPoll)
const summaryOpen = ref(false)
const isChatOpen = ref(false)
const pendingChatPrompt = ref('')
const focusedSectionContext = ref('')

// Local study state (sessions checked, concept recall, personal notes)
const checkedSessions = ref<Record<number, boolean>>({})
const conceptRatings = ref<Record<number, 'confident' | 'review'>>({})
const personalNotes = ref('')
const notesSavedStamp = ref(false)

const storagePrefix = computed(() => `mensetsu:study:${workspaceId.value}:${lessonId.value}`)

const loadLocalStudyState = () => {
  if (typeof window === 'undefined') return
  try {
    const rawS = window.localStorage.getItem(`${storagePrefix.value}:sessions`)
    checkedSessions.value = rawS ? JSON.parse(rawS) : {}
  } catch {
    checkedSessions.value = {}
  }
  try {
    const rawC = window.localStorage.getItem(`${storagePrefix.value}:concepts`)
    conceptRatings.value = rawC ? JSON.parse(rawC) : {}
  } catch {
    conceptRatings.value = {}
  }
  try {
    personalNotes.value = window.localStorage.getItem(`${storagePrefix.value}:notes`) || ''
  } catch {
    personalNotes.value = ''
  }
}

onMounted(loadLocalStudyState)
watch(storagePrefix, loadLocalStudyState)

const toggleSessionChecked = (idx: number) => {
  checkedSessions.value[idx] = !checkedSessions.value[idx]
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(`${storagePrefix.value}:sessions`, JSON.stringify(checkedSessions.value))
  }
}

const setConceptRating = (idx: number, rating: 'confident' | 'review') => {
  if (conceptRatings.value[idx] === rating) {
    delete conceptRatings.value[idx]
  } else {
    conceptRatings.value[idx] = rating
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(`${storagePrefix.value}:concepts`, JSON.stringify(conceptRatings.value))
  }
}

let notesTimer: ReturnType<typeof setTimeout> | null = null
watch(personalNotes, (val) => {
  if (typeof window === 'undefined') return
  if (notesTimer) clearTimeout(notesTimer)
  notesTimer = setTimeout(() => {
    window.localStorage.setItem(`${storagePrefix.value}:notes`, val)
    notesSavedStamp.value = true
    setTimeout(() => {
      notesSavedStamp.value = false
    }, 1400)
  }, 300)
})

const chapters = computed(() => currentLesson.value?.chapters ?? [])
const activeChapter = computed(() => chapters.value[activeSessionIndex.value] ?? null)
const checkedSessionsCount = computed(() =>
  chapters.value.filter((_, idx) => Boolean(checkedSessions.value[idx])).length
)
const isComplete = computed(() => Boolean(currentLesson.value?.completed || currentLesson.value?.is_completed))
const lessonContent = computed(() => currentLesson.value?.content_markdown || currentLesson.value?.deep_dive_markdown || '')

const cleanUnitId = (id: string) => id.replace(/^learning_unit:/, '').replace(/`/g, '')

const unitNeighbors = computed(() => {
  const list = allUnits.value || []
  const idx = list.findIndex((u) => cleanUnitId(u.id) === cleanUnitId(lessonId.value))
  return {
    prev: idx > 0 ? list[idx - 1] : null,
    next: idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null,
  }
})

const lessonUrl = (id: string) =>
  `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(cleanUnitId(id))}`

const sections = computed(() => {
  const list: Array<{ id: string; label: string }> = []
  list.push({ id: 'lesson-notes', label: 'Lesson notes' })
  if (chapters.value.length) list.push({ id: 'lesson-sessions', label: 'Sessions' })
  if (currentLesson.value?.visual_diagram) list.push({ id: 'lesson-diagram', label: 'Visual diagram' })
  if (currentLesson.value?.core_concepts?.length) list.push({ id: 'lesson-concepts', label: 'Active recall' })
  list.push({ id: 'lesson-practice', label: 'Practice questions' })
  return list.map((section, index) => ({
    ...section,
    number: String(index + 1).padStart(2, '0'),
  }))
})

const sectionNumbers = computed(() => {
  const numbers: Record<string, string> = {}
  for (const section of sections.value) numbers[section.id] = section.number
  return numbers
})

const selectChapter = async (index: number) => {
  activeSessionIndex.value = index
  await nextTick()
  if (typeof document !== 'undefined') {
    document.getElementById('lesson-sessions')?.scrollIntoView({ block: 'start' })
  }
}

const onChapterKeydown = (event: KeyboardEvent, index: number) => {
  const total = chapters.value.length
  if (!total) return
  let next = index
  if (event.key === 'ArrowRight') next = (index + 1) % total
  else if (event.key === 'ArrowLeft') next = (index - 1 + total) % total
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = total - 1
  else return
  event.preventDefault()
  activeSessionIndex.value = next
  const tablist = (event.currentTarget as HTMLElement | null)?.parentElement
  nextTick(() => {
    const tabs = tablist?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    tabs?.[next]?.focus()
  })
}

watch(chapters, (list) => {
  if (activeSessionIndex.value >= list.length) activeSessionIndex.value = 0
})

const askTutorAbout = (prompt: string, contextText = '') => {
  focusedSectionContext.value = contextText
  pendingChatPrompt.value = prompt
  isChatOpen.value = true
}

const handleToggle = async () => {
  if (!currentLesson.value || isToggling.value) return
  isToggling.value = true
  toggleError.value = false
  let toggled = false
  try {
    await toggleLearningUnitCompleted(workspaceId.value, currentLesson.value.id)
    toggled = true
  } catch {
    toggleError.value = true
  }
  if (toggled) {
    try {
      await refresh()
    } catch {
    }
  }
  isToggling.value = false
}

const handleCompleteAndNext = async () => {
  if (currentLesson.value && !isComplete.value) {
    await handleToggle()
  }
  if (unitNeighbors.value.next) {
    await router.push(lessonUrl(unitNeighbors.value.next.id))
  }
}

const handleDeepenLesson = async () => {
  if (!currentLesson.value || isDeepening.value) return
  isDeepening.value = true
  deepenError.value = null
  deepenNotice.value = null
  const beforeContent = lessonContent.value
  const beforeChapters = chapters.value.length

  try {
    await deepenLearningUnit(workspaceId.value, currentLesson.value.id)
    let attempts = 0
    stopDeepenPoll()
    deepenPollTimer = setInterval(async () => {
      attempts += 1
      try {
        const updated = await getWorkspaceLearningUnit(workspaceId.value, lessonId.value)
        const updatedContent = updated.content_markdown || updated.deep_dive_markdown || ''
        const updatedChapters = updated.chapters?.length ?? 0
        if (updatedContent !== beforeContent || updatedChapters !== beforeChapters) {
          currentLesson.value = updated
          isDeepening.value = false
          deepenNotice.value = `Lesson deepened! Updated with ${updatedChapters} deep-dive sessions.`
          stopDeepenPoll()
          return
        }
      } catch {
      }
      if (attempts >= 30) {
        isDeepening.value = false
        stopDeepenPoll()
        deepenNotice.value = 'Background deepening is still running. Refresh in a moment to view the expanded lesson.'
      }
    }, 4000)
  } catch (err: unknown) {
    isDeepening.value = false
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    deepenError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not start lesson deepening.'
  }
}
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div class="heading-main">
        <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="back-link">
          {{ $t('learning.backToSyllabus') }}
        </NuxtLink>
        <h1>{{ currentLesson?.title || 'Lesson Overview' }}</h1>
        <div class="lesson-facts">
          <span>{{ $t('learning.mins', { count: currentLesson?.estimated_minutes || 30 }) }}</span>
          <span v-if="currentLesson?.skill" class="skill-pill">{{ currentLesson.skill }}</span>
          <span v-if="currentLesson" class="status-pill" :data-status="isComplete ? 'completed' : 'up_next'">
            {{ isComplete ? 'Completed' : 'In progress' }}
          </span>
        </div>
      </div>

      <div v-if="currentLesson" class="header-actions">
        <button
          type="button"
          class="wb-btn wb-btn-outline"
          :disabled="isDeepening"
          @click="handleDeepenLesson"
        >
          <Loader2 v-if="isDeepening" class="action-icon is-spinning" aria-hidden="true" />
          <Sparkles v-else class="action-icon" aria-hidden="true" />
          <span>{{ isDeepening ? 'Deepening lesson…' : 'Deepen lesson' }}</span>
        </button>

        <button
          type="button"
          class="wb-btn wb-btn-outline"
          :aria-expanded="isChatOpen"
          @click="isChatOpen = !isChatOpen"
        >
          <MessageSquare class="action-icon" aria-hidden="true" />
          <span>{{ isChatOpen ? 'Hide Tutor' : 'Ask Tutor' }}</span>
        </button>

        <button
          type="button"
          class="wb-btn wb-btn-outline toggle-button"
          :data-complete="isComplete"
          :disabled="isToggling"
          :aria-pressed="isComplete"
          @click="handleToggle"
        >
          <span class="complete-mark" aria-hidden="true">{{ isComplete ? '✓' : '○' }}</span>
          <span>
            {{ isToggling ? 'Updating…' : isComplete ? $t('learning.markIncomplete') : $t('learning.markCompleted') }}
          </span>
        </button>
      </div>
    </header>

    <div v-if="toggleError" class="wb-state wb-state-error" role="alert">
      {{ $t('learning.toggleError') }}
    </div>
    <div v-if="deepenError" class="wb-state wb-state-error" role="alert">
      {{ deepenError }}
    </div>
    <div v-if="isDeepening" class="deepen-banner is-running" role="status" aria-live="polite">
      <Loader2 class="action-icon is-spinning" aria-hidden="true" />
      <span>Deepening this lesson in the background… You can keep studying; we'll notify you as soon as it's ready.</span>
    </div>
    <div v-else-if="deepenNotice" class="deepen-banner is-done" role="status" aria-live="polite">
      <CheckCircle2 class="action-icon is-done" aria-hidden="true" />
      <span>{{ deepenNotice }}</span>
      <button type="button" class="wb-btn wb-btn-ghost" @click="deepenNotice = null">Dismiss</button>
    </div>

    <div v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>{{ $t('learning.lessonLoadError') }}</h2>
      <p>Could not load this lesson. Try again.</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">
        <RefreshCw class="action-icon" aria-hidden="true" />
        {{ $t('common.retry') }}
      </button>
    </div>

    <div v-else-if="pending" class="lesson-loading" role="status" aria-busy="true">
      <div class="wb-skeleton loading-line title" />
      <div class="wb-skeleton loading-line" />
      <div class="wb-skeleton loading-line short" />
    </div>

    <div v-else-if="currentLesson" class="lesson-layout">
      <article class="wb-panel lesson-sheet" aria-labelledby="lesson-title">
        <h2 id="lesson-title" class="sr-only">{{ currentLesson.title }}</h2>

        <div v-if="currentLesson.summary" class="summary-callout">
          <button
            type="button"
            class="summary-toggle"
            :aria-expanded="summaryOpen"
            @click="summaryOpen = !summaryOpen"
          >
            <span>Module summary</span>
            <ChevronDown class="action-icon" :class="{ 'is-open': summaryOpen }" aria-hidden="true" />
          </button>
          <div v-if="summaryOpen" class="summary-body">
            <MarkdownRenderer :content="currentLesson.summary" dense />
          </div>
        </div>

        <section id="lesson-notes" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-notes'] }}</span>
            <h3 class="section-title">Lesson notes</h3>
          </div>
          <div v-if="lessonContent" class="lesson-prose">
            <MarkdownRenderer :content="lessonContent" />
          </div>
          <p v-else class="empty-note">No lesson notes yet.</p>
        </section>

        <section v-if="chapters.length" id="lesson-sessions" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-sessions'] }}</span>
            <h3 class="section-title">Guided sessions</h3>
            <span class="section-count">{{ checkedSessionsCount }} / {{ chapters.length }} done</span>
          </div>

          <div class="session-stepper-list" role="tablist" aria-label="Lessons">
            <button
              v-for="(session, sIdx) in chapters"
              :id="`session-tab-${sIdx}`"
              :key="session.id || sIdx"
              type="button"
              role="tab"
              class="session-step-item"
              :data-checked="Boolean(checkedSessions[sIdx])"
              :aria-selected="activeSessionIndex === sIdx"
              :aria-controls="`session-panel-${sIdx}`"
              :tabindex="activeSessionIndex === sIdx ? 0 : -1"
              @click="activeSessionIndex = sIdx"
              @keydown="onChapterKeydown($event, sIdx)"
            >
              <span class="step-badge">
                <CheckCircle2 v-if="checkedSessions[sIdx]" class="tab-check is-done" aria-hidden="true" />
                <span v-else>{{ String(sIdx + 1).padStart(2, '0') }}</span>
              </span>
              <span class="step-info">
                <strong class="step-title">{{ session.title }}</strong>
                <span v-if="session.focus_area || session.estimated_minutes" class="step-meta">
                  {{ [session.focus_area, session.estimated_minutes ? `${session.estimated_minutes} min` : ''].filter(Boolean).join(' · ') }}
                </span>
              </span>
            </button>
          </div>

          <div
            v-for="(chapter, cIdx) in chapters"
            v-show="activeSessionIndex === cIdx"
            :id="`session-panel-${cIdx}`"
            :key="chapter.id || cIdx"
            role="tabpanel"
            :aria-labelledby="`session-tab-${cIdx}`"
            tabindex="0"
            class="session-panel"
          >
            <div class="session-panel-head">
              <h4>{{ chapter.title }}</h4>
              <div class="session-panel-meta">
                <span v-if="chapter.focus_area" class="focus-stamp">{{ chapter.focus_area }}</span>
                <span v-if="chapter.estimated_minutes || chapter.timestamp" class="session-time">
                  {{ chapter.estimated_minutes ? `${chapter.estimated_minutes} min` : chapter.timestamp }}
                </span>
              </div>
            </div>
            <p v-if="chapter.summary" class="session-summary">{{ chapter.summary }}</p>
            <div v-if="chapter.content || chapter.content_markdown" class="lesson-prose">
              <MarkdownRenderer :content="chapter.content || chapter.content_markdown || ''" />
            </div>
            <p v-else class="empty-note">No notes for this session yet.</p>

            <div class="session-footer-bar">
              <div class="session-footer-left">
                <button
                  type="button"
                  class="wb-btn wb-btn-outline"
                  @click="toggleSessionChecked(cIdx)"
                >
                  <CheckCircle2 v-if="checkedSessions[cIdx]" class="action-icon is-done" aria-hidden="true" />
                  <Circle v-else class="action-icon" aria-hidden="true" />
                  <span>{{ checkedSessions[cIdx] ? 'Session done' : 'Mark session done' }}</span>
                </button>
                <button
                  type="button"
                  class="wb-btn wb-btn-ghost"
                  @click="askTutorAbout(`Explain session '${chapter.title}' with a concrete production example.`, chapter.content_markdown || chapter.content || '')"
                >
                  <MessageSquare class="action-icon" aria-hidden="true" />
                  <span>Ask about this session</span>
                </button>
              </div>
              <div class="session-stepper">
                <button
                  type="button"
                  class="wb-btn wb-btn-ghost"
                  :disabled="cIdx === 0"
                  @click="selectChapter(cIdx - 1)"
                >
                  <ArrowLeft class="action-icon" aria-hidden="true" />
                  <span>Prev</span>
                </button>
                <button
                  type="button"
                  class="wb-btn wb-btn-outline"
                  :disabled="cIdx >= chapters.length - 1"
                  @click="selectChapter(cIdx + 1)"
                >
                  <span>Next session</span>
                  <ArrowRight class="action-icon" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </section>

        <section v-if="currentLesson.visual_diagram" id="lesson-diagram" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-diagram'] }}</span>
            <h3 class="section-title">Visual diagram</h3>
          </div>
          <LearningDiagram :diagram="currentLesson.visual_diagram" />
        </section>

        <section v-if="currentLesson.core_concepts?.length" id="lesson-concepts" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-concepts'] }}</span>
            <h3 class="section-title">Active recall: Core concepts</h3>
          </div>
          <ol class="concept-list">
            <li
              v-for="(concept, idx) in currentLesson.core_concepts"
              :key="idx"
              class="concept-card"
              :data-rating="conceptRatings[idx] || ''"
            >
              <div class="concept-main">
                <span class="concept-number" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
                <span class="concept-text">{{ concept }}</span>
              </div>
              <div class="concept-actions">
                <button
                  type="button"
                  class="recall-btn"
                  :class="{ 'is-confident': conceptRatings[idx] === 'confident' }"
                  @click="setConceptRating(idx, 'confident')"
                >
                  Confident
                </button>
                <button
                  type="button"
                  class="recall-btn"
                  :class="{ 'is-review': conceptRatings[idx] === 'review' }"
                  @click="setConceptRating(idx, 'review')"
                >
                  Needs review
                </button>
                <button
                  type="button"
                  class="recall-btn"
                  @click="askTutorAbout(`Explain '${concept}' and test my understanding.`, concept)"
                >
                  Ask tutor
                </button>
              </div>
            </li>
          </ol>
        </section>

        <section id="lesson-practice" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-practice'] }}</span>
            <h3 class="section-title">Practice interview questions</h3>
          </div>
          <SkillPracticePanel :workspace-id="workspaceId" :skill="currentLesson.skill" />
        </section>

        <footer class="module-nav-footer">
          <NuxtLink
            v-if="unitNeighbors.prev"
            :to="lessonUrl(unitNeighbors.prev.id)"
            class="wb-btn wb-btn-outline"
          >
            <ArrowLeft class="action-icon" aria-hidden="true" />
            <span>Previous: {{ unitNeighbors.prev.title }}</span>
          </NuxtLink>
          <span v-else />

          <button
            v-if="unitNeighbors.next"
            type="button"
            class="wb-btn wb-btn-primary"
            :disabled="isToggling"
            @click="handleCompleteAndNext"
          >
            <span>{{ isComplete ? `Next: ${unitNeighbors.next.title}` : `Complete & Next: ${unitNeighbors.next.title}` }}</span>
            <ArrowRight class="action-icon" aria-hidden="true" />
          </button>
        </footer>
      </article>

      <aside class="lesson-sidebar" aria-label="Study tools">
        <section class="wb-panel margin-panel">
          <div class="margin-block">
            <h2 class="margin-title">Contents</h2>
            <nav aria-label="Sections">
              <ol class="margin-index">
                <li v-for="section in sections" :key="section.id">
                  <a :href="`#${section.id}`">
                    <span aria-hidden="true">{{ section.number }}</span>
                    <span>{{ section.label }}</span>
                  </a>
                </li>
              </ol>
            </nav>
          </div>

          <div class="margin-block">
            <div class="notes-head">
              <h2 class="margin-title">My study notes</h2>
              <span v-if="notesSavedStamp" class="notes-saved">Saved</span>
            </div>
            <textarea
              v-model="personalNotes"
              rows="6"
              class="notes-textarea"
              placeholder="Write your own summary, failure modes, or CLI commands to remember…"
            />
          </div>
        </section>
      </aside>
    </div>

    <div v-else class="wb-state">
      This lesson is not available in the current study plan.
    </div>

    <div
      v-if="isChatOpen && currentLesson"
      class="tutor-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Lesson Tutor"
      @click.self="isChatOpen = false"
    >
      <div class="tutor-drawer">
        <div class="tutor-drawer-bar">
          <span class="tutor-drawer-label">Lesson Tutor</span>
          <button
            type="button"
            class="wb-btn wb-btn-ghost tutor-close-btn"
            aria-label="Close Lesson Tutor"
            @click="isChatOpen = false"
          >
            <X class="action-icon" aria-hidden="true" />
            <span>Close</span>
          </button>
        </div>
        <div class="tutor-drawer-body">
          <WorkspaceChatPanel
            :workspace-id="workspaceId"
            :lesson-id="cleanUnitId(currentLesson.id)"
            :lesson-title="currentLesson.title"
            :session-title="activeChapter?.title"
            :section-context="focusedSectionContext"
            :pending-prompt="pendingChatPrompt"
            drawer
            @consumed-pending="pendingChatPrompt = ''"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.heading-main { min-width: 0; }
.back-link { display: inline-flex; align-items: center; min-height: 2rem; font-size: 0.82rem; color: var(--brand-blue); text-decoration: none; font-weight: 600; }
.back-link:hover { text-decoration: underline; }
.lesson-facts { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-top: 0.35rem; font-size: 0.82rem; color: var(--ink-muted); }
.skill-pill { padding: 0.14rem 0.55rem; border-radius: var(--radius-pill); background: var(--accent-teal-dim); border: 1px solid var(--accent-teal-border); color: var(--brand-blue); font-weight: 650; font-size: 0.74rem; }
.status-pill { padding: 0.14rem 0.55rem; border-radius: var(--radius-pill); font-size: 0.74rem; font-weight: 700; border: 1px solid var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--brand-blue); }
.status-pill[data-status="completed"] { border-color: color-mix(in srgb, var(--accent-green) 45%, transparent); background: color-mix(in srgb, var(--accent-green) 14%, transparent); color: var(--accent-green); }

.header-actions { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
.action-icon { width: 0.9rem; height: 0.9rem; flex: none; transition: transform 150ms ease; }
.action-icon.is-open { transform: rotate(180deg); }
.action-icon.is-done { color: var(--accent-green); }
.is-spinning { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.lesson-layout { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1rem; align-items: start; }
@media (min-width: 68rem) {
  .lesson-layout { grid-template-columns: minmax(0, 1fr) 22rem; }
}

.lesson-sheet { padding: 1.25rem; display: grid; gap: 1.4rem; min-width: 0; }
.summary-callout { border: 1px solid var(--border-hairline); border-radius: var(--radius-sm); background: var(--bg-canvas); }
.summary-toggle { width: 100%; display: flex; align-items: center; justify-content: space-between; padding: 0.65rem 0.85rem; background: transparent; border: 0; color: var(--ink-primary); font-size: 0.82rem; font-weight: 700; cursor: pointer; }
.summary-body { padding: 0 0.85rem 0.85rem; }

.lesson-section { display: grid; gap: 0.75rem; min-width: 0; }
.section-heading-row { display: flex; align-items: center; gap: 0.5rem; padding-bottom: 0.45rem; border-bottom: 1px solid var(--border-hairline); }
.section-number { font-family: var(--font-mono); font-size: 0.74rem; font-weight: 700; color: var(--brand-blue); }
.section-title { margin: 0; font-size: 0.98rem; font-weight: 750; color: var(--ink-primary); }
.section-count { margin-left: auto; font-size: 0.74rem; color: var(--ink-muted); font-family: var(--font-mono); }

.session-stepper-list {
  display: grid;
  gap: 0.45rem;
}
.session-step-item {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  width: 100%;
  padding: 0.65rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  border-left: 3px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  text-align: left;
  cursor: pointer;
}
.session-step-item:hover { border-color: var(--border-strong); }
.session-step-item[aria-selected="true"] {
  border-color: var(--brand-blue);
  border-left-color: var(--brand-blue);
  background: color-mix(in srgb, var(--accent-teal-dim) 45%, var(--bg-canvas));
  color: var(--ink-primary);
}
.session-step-item[data-checked="true"] {
  border-left-color: var(--accent-green);
}
.step-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.8rem;
  height: 1.8rem;
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  border: 1px solid var(--border-hairline);
  font-family: var(--font-mono);
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--brand-blue);
}
.step-info { display: grid; gap: 0.12rem; min-width: 0; }
.step-title { font-size: 0.86rem; font-weight: 650; color: var(--ink-primary); }
.step-meta { font-size: 0.74rem; color: var(--ink-muted); }
.tab-check { width: 0.9rem; height: 0.9rem; color: var(--accent-green); }

.tutor-backdrop {
  position: fixed;
  inset: 0;
  z-index: 70;
  background: rgb(0 0 0 / 45%);
  display: flex;
  justify-content: flex-end;
}
.tutor-drawer {
  width: min(32rem, 100vw);
  height: 100dvh;
  background: var(--bg-panel);
  border-left: 1px solid var(--border-strong);
  box-shadow: var(--shadow-float);
  display: flex;
  flex-direction: column;
}
.tutor-drawer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.65rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}
.tutor-drawer-label { font-size: 0.84rem; font-weight: 700; color: var(--ink-primary); }
.tutor-close-btn { font-size: 0.78rem; }
.tutor-drawer-body {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.session-panel { padding: 1rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-md); background: var(--bg-canvas); display: grid; gap: 0.75rem; }
.session-panel-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 0.5rem; }
.session-panel-head h4 { margin: 0; font-size: 0.95rem; font-weight: 700; color: var(--ink-primary); }
.session-panel-meta { display: flex; gap: 0.4rem; font-size: 0.74rem; color: var(--ink-muted); }
.focus-stamp { padding: 0.12rem 0.48rem; border-radius: var(--radius-pill); background: var(--bg-panel); border: 1px solid var(--border-hairline); }
.session-summary { margin: 0; font-size: 0.85rem; color: var(--ink-secondary); }
.session-footer-bar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 0.5rem; padding-top: 0.75rem; border-top: 1px solid var(--border-hairline); }
.session-footer-left, .session-stepper { display: flex; flex-wrap: wrap; gap: 0.45rem; }

.concept-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.55rem; }
.concept-card {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.6rem;
  padding: 0.65rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  border-left: 3px solid var(--border-strong);
  background: var(--bg-canvas);
}
.concept-card[data-rating="confident"] { border-left-color: var(--accent-green); background: color-mix(in srgb, var(--accent-green) 7%, var(--bg-canvas)); }
.concept-card[data-rating="review"] { border-left-color: var(--accent-amber); background: var(--accent-amber-dim); }
.concept-main { display: flex; align-items: baseline; gap: 0.5rem; flex: 1 1 16rem; }
.concept-number { font-family: var(--font-mono); font-size: 0.72rem; font-weight: 700; color: var(--brand-blue); }
.concept-text { font-size: 0.86rem; font-weight: 600; color: var(--ink-primary); }
.concept-actions { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.recall-btn {
  padding: 0.22rem 0.55rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.72rem;
  font-weight: 600;
  cursor: pointer;
}
.recall-btn.is-confident { border-color: var(--accent-green); color: var(--accent-green); }
.recall-btn.is-review { border-color: var(--accent-amber); color: var(--accent-amber); }

.module-nav-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.6rem;
  padding-top: 1rem;
  border-top: 1px solid var(--border-hairline);
}

.lesson-sidebar { display: grid; gap: 1rem; position: sticky; top: 1rem; }
.margin-panel { padding: 1rem; display: grid; gap: 1rem; }
.margin-block { display: grid; gap: 0.45rem; }
.margin-title { margin: 0; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--ink-muted); font-weight: 700; }
.margin-index { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.3rem; }
.margin-index a { display: flex; gap: 0.45rem; text-decoration: none; color: var(--ink-secondary); font-size: 0.82rem; padding: 0.2rem 0; }
.margin-index a:hover { color: var(--brand-blue); }

.notes-head { display: flex; justify-content: space-between; align-items: center; }
.notes-saved { font-size: 0.72rem; color: var(--accent-green); font-weight: 600; }
.deepen-banner {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.7rem 1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
  font-size: 0.84rem;
  font-weight: 600;
}
.deepen-banner.is-done {
  border-color: color-mix(in srgb, var(--accent-green) 45%, transparent);
  background: color-mix(in srgb, var(--accent-green) 12%, transparent);
  color: var(--accent-green);
}
.deepen-banner button { margin-left: auto; }
.notes-textarea {
  width: 100%;
  resize: vertical;
  padding: 0.6rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.82rem;
  line-height: 1.5;
}
.lesson-loading { display: grid; gap: 0.75rem; padding: 1.5rem; }
.loading-line { height: 1.2rem; border-radius: var(--radius-sm); }
.loading-line.title { height: 2rem; width: 60%; }
.loading-line.short { width: 40%; }
.empty-note { margin: 0; color: var(--ink-muted); font-size: 0.85rem; }
</style>
