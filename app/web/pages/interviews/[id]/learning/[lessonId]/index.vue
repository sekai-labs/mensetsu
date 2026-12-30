<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { VideoResource } from '~/features/interviews/models/interview.model'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import LearningDiagram from '~/components/learning/LearningDiagram.vue'
import WorkspaceChatPanel from '~/components/learning/WorkspaceChatPanel.vue'
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock,
  ExternalLink,
  Layers,
  Loader2,
  Maximize2,
  MessageSquare,
  Minimize2,
  PlayCircle,
  Sparkles,
  X,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const lessonId = computed(() => String(route.params.lessonId))
const {
  getWorkspaceLearning,
  getWorkspaceLearningUnit,
  toggleLearningUnitCompleted,
  deepenLearningUnit,
} = useInterviewService()

const cleanLessonId = (id: string) => id.replace(/^learning_unit:/, '').replace(/`/g, '')

const { data: currentLesson, pending, error, refresh } = await useAsyncData(
  () => `learning-unit-${workspaceId.value}-${lessonId.value}`,
  () => getWorkspaceLearningUnit(workspaceId.value, lessonId.value),
  { watch: [workspaceId, lessonId] }
)

const { data: allUnits, refresh: refreshAllUnits } = await useAsyncData(
  () => `learning-plan-nav-${workspaceId.value}`,
  () => getWorkspaceLearning(workspaceId.value),
  { watch: [workspaceId] }
)

const isToggling = ref(false)
const toggleError = ref(false)
const isDeepening = ref(false)
const deepenError = ref<string | null>(null)
const deepenNotice = ref<string | null>(null)
const isChatOpen = ref(false)
const pendingChatPrompt = ref('')
const drawerWidth = ref(520)
const isResizingDrawer = ref(false)

onMounted(() => {
  if (typeof window === 'undefined') return
  const saved = Number(window.localStorage.getItem('mensetsu:tutor:drawer-width'))
  if (Number.isFinite(saved) && saved >= 360 && saved <= window.innerWidth * 0.85) {
    drawerWidth.value = saved
  }
})

const startResize = (event: MouseEvent) => {
  event.preventDefault()
  isResizingDrawer.value = true
  const onMove = (e: MouseEvent) => {
    const maxW = Math.max(420, Math.floor(window.innerWidth * 0.85))
    drawerWidth.value = Math.min(maxW, Math.max(360, window.innerWidth - e.clientX))
  }
  const onUp = () => {
    isResizingDrawer.value = false
    window.localStorage.setItem('mensetsu:tutor:drawer-width', String(drawerWidth.value))
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

const toggleExpandDrawer = () => {
  if (typeof window === 'undefined') return
  const expanded = Math.min(920, Math.floor(window.innerWidth * 0.72))
  drawerWidth.value = drawerWidth.value >= expanded - 40 ? 500 : expanded
  window.localStorage.setItem('mensetsu:tutor:drawer-width', String(drawerWidth.value))
}

onBeforeUnmount(() => {
  isResizingDrawer.value = false
})

let deepenPollTimer: ReturnType<typeof setInterval> | null = null
const stopDeepenPoll = () => {
  if (deepenPollTimer) {
    clearInterval(deepenPollTimer)
    deepenPollTimer = null
  }
}
onUnmounted(stopDeepenPoll)

const personalNotes = ref('')
const notesSavedStamp = ref(false)
const conceptRatings = ref<Record<number, 'confident' | 'review'>>({})

const storagePrefix = computed(() => `mensetsu:study:${workspaceId.value}:${lessonId.value}`)
const loadLocalStudyState = () => {
  if (typeof window === 'undefined') return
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

const saveNotes = () => {
  if (typeof window === 'undefined') return
  window.localStorage.setItem(`${storagePrefix.value}:notes`, personalNotes.value)
  notesSavedStamp.value = true
  setTimeout(() => { notesSavedStamp.value = false }, 1800)
}

const setConceptRating = (idx: number, rating: 'confident' | 'review') => {
  const next = { ...conceptRatings.value }
  if (next[idx] === rating) delete next[idx]
  else next[idx] = rating
  conceptRatings.value = next
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(`${storagePrefix.value}:concepts`, JSON.stringify(next))
  }
}

const isCompleted = computed(() => Boolean(currentLesson.value?.completed ?? currentLesson.value?.is_completed))
const sessions = computed(() => currentLesson.value?.chapters || [])
const sessionListPage = ref(1)
const sessionListPageSize = 4
const sessionListTotalPages = computed(() => Math.max(1, Math.ceil(sessions.value.length / sessionListPageSize)))
const paginatedSessionsPreview = computed(() => {
  const safe = Math.min(sessionListPage.value, sessionListTotalPages.value)
  const start = (safe - 1) * sessionListPageSize
  return sessions.value.slice(start, start + sessionListPageSize).map((ses, offset) => ({
    ses,
    globalIndex: start + offset,
  }))
})
const sessionRoute = (ses: { id?: string; session_id?: string }, idx: number) => {
  const sid = ses.id || ses.session_id || `ses_${idx + 1}`
  return `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId.value)}/${encodeURIComponent(sid)}`
}
const firstSessionPath = computed(() => {
  if (!sessions.value.length) return ''
  return sessionRoute(sessions.value[0], 0)
})

const lessonNotesMarkdown = computed(() => {
  const l = currentLesson.value
  if (!l) return ''
  return l.lesson_notes || l.deep_dive_markdown || l.content_markdown || l.summary || ''
})

const visualDiagram = computed(() => currentLesson.value?.visual_diagram ?? null)
const hasVisualDiagram = computed(() => {
  const nodes = visualDiagram.value?.data?.nodes
  return Array.isArray(nodes) && nodes.length > 0
})

const videoList = computed<VideoResource[]>(() => {
  const l = currentLesson.value
  if (!l) return []
  if (l.video_resources?.length) return l.video_resources
  if (l.video_url) {
    return [{ title: l.video_title || `${l.title} — Reference Video`, url: l.video_url }]
  }
  return []
})

const adjacentLessons = computed(() => {
  const list = allUnits.value || []
  const targetId = cleanLessonId(lessonId.value)
  const idx = list.findIndex((u) => cleanLessonId(u.id) === targetId)
  return {
    prev: idx > 0 ? list[idx - 1] : null,
    next: idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null,
  }
})

const handleToggleComplete = async () => {
  if (!currentLesson.value || isToggling.value) return
  isToggling.value = true
  toggleError.value = false
  try {
    await toggleLearningUnitCompleted(workspaceId.value, currentLesson.value.id)
    await refresh()
  } catch {
    toggleError.value = true
  } finally {
    isToggling.value = false
  }
}

const handleDeepenLesson = async () => {
  if (!currentLesson.value || isDeepening.value) return
  isDeepening.value = true
  deepenError.value = null
  deepenNotice.value = null
  const prevStamp = currentLesson.value.deepened_at || ''
  const prevLen = (currentLesson.value.deep_dive_markdown || currentLesson.value.content_markdown || '').length
  const prevSessions = sessions.value.length

  try {
    await deepenLearningUnit(workspaceId.value, currentLesson.value.id)
    deepenNotice.value = 'Deep-dive expansion queued in background. Notes, sessions, and videos will update automatically when ready.'
    let ticks = 0
    let pollInFlight = false
    stopDeepenPoll()
    deepenPollTimer = setInterval(async () => {
      if (pollInFlight) return
      pollInFlight = true
      ticks += 1
      try {
        await Promise.all([refresh(), refreshAllUnits()])
        const nextStamp = currentLesson.value?.deepened_at || ''
        const nextLen = (currentLesson.value?.deep_dive_markdown || currentLesson.value?.content_markdown || '').length
        const nextSessions = (currentLesson.value?.chapters || []).length
        if ((nextStamp && nextStamp !== prevStamp) || nextLen > prevLen + 200 || nextSessions > prevSessions) {
          stopDeepenPoll()
          isDeepening.value = false
          deepenNotice.value = 'Lesson expanded and study plan synced.'
          return
        }
      } catch {
        // Keep polling until max ticks on transient refresh errors
      } finally {
        pollInFlight = false
      }
      if (ticks >= 60) {
        stopDeepenPoll()
        isDeepening.value = false
      }
    }, 4000)
  } catch (err: unknown) {
    isDeepening.value = false
    deepenError.value = err instanceof Error ? err.message : 'Could not queue deep-dive expansion.'
  }
}

const openTutorWithPrompt = (prompt: string) => {
  pendingChatPrompt.value = prompt
  isChatOpen.value = true
}
</script>

<template>
  <div class="wb-page lesson-overview-page">
    <nav class="lesson-breadcrumb" aria-label="Breadcrumb">
      <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/learning`" class="back-link">
        <ArrowLeft class="btn-icon" aria-hidden="true" />
        <span>Study Plan</span>
      </NuxtLink>
      <div class="adjacent-links">
        <NuxtLink
          v-if="adjacentLessons.prev"
          :to="`/interviews/${encodeURIComponent(workspaceId)}/learning/${encodeURIComponent(cleanLessonId(adjacentLessons.prev.id))}`"
          class="adj-link"
        >
          ← {{ adjacentLessons.prev.title }}
        </NuxtLink>
        <NuxtLink
          v-if="adjacentLessons.next"
          :to="`/interviews/${encodeURIComponent(workspaceId)}/learning/${encodeURIComponent(cleanLessonId(adjacentLessons.next.id))}`"
          class="adj-link"
        >
          {{ adjacentLessons.next.title }} →
        </NuxtLink>
      </div>
    </nav>

    <section v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>Could not load lesson</h2>
      <p>{{ error.message || String(error) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">Retry</button>
    </section>

    <section v-else-if="pending && !currentLesson" class="lesson-loading" aria-busy="true">
      <div class="wb-skeleton loading-hero" />
      <div class="wb-skeleton loading-body" />
    </section>

    <template v-else-if="currentLesson">
      <header class="wb-panel lesson-hero">
        <div class="hero-top">
          <div class="hero-badges">
            <span v-if="currentLesson.skill" class="meta-chip is-skill">{{ currentLesson.skill }}</span>
            <span v-if="currentLesson.depth_tier" class="meta-chip">{{ currentLesson.depth_tier.replace(/_/g, ' ') }}</span>
            <span class="meta-chip">
              <Clock class="chip-icon" aria-hidden="true" />
              {{ currentLesson.estimated_minutes }} min
            </span>
            <span class="meta-chip">
              <Layers class="chip-icon" aria-hidden="true" />
              {{ sessions.length }} guided sessions
            </span>
          </div>

          <div class="hero-actions">
            <button type="button" class="wb-btn wb-btn-outline" :disabled="isDeepening" @click="handleDeepenLesson">
              <Loader2 v-if="isDeepening" class="btn-icon spin" aria-hidden="true" />
              <Sparkles v-else class="btn-icon" aria-hidden="true" />
              <span>{{ isDeepening ? 'Deepening…' : 'Deepen Lesson' }}</span>
            </button>
            <button type="button" class="wb-btn wb-btn-outline" @click="isChatOpen = true">
              <MessageSquare class="btn-icon" aria-hidden="true" />
              <span>Lesson Tutor</span>
            </button>
            <button type="button" class="wb-btn wb-btn-outline" :disabled="isToggling" @click="handleToggleComplete">
              <CheckCircle2 v-if="isCompleted" class="btn-icon done-icon" aria-hidden="true" />
              <Circle v-else class="btn-icon" aria-hidden="true" />
              <span>{{ isCompleted ? 'Completed' : 'Mark Complete' }}</span>
            </button>
          </div>
        </div>

        <h1>{{ currentLesson.title }}</h1>
        <p v-if="currentLesson.summary" class="hero-summary">{{ currentLesson.summary }}</p>

        <div class="hero-cta-row">
          <NuxtLink v-if="firstSessionPath" :to="firstSessionPath" class="wb-btn wb-btn-primary begin-sessions-btn">
            <BookOpen class="btn-icon" aria-hidden="true" />
            <span>Start Guided Sessions ({{ sessions.length }})</span>
            <ArrowRight class="btn-icon" aria-hidden="true" />
          </NuxtLink>
          <span v-if="currentLesson.deepened_at" class="deepened-stamp">
            Deepened {{ new Date(currentLesson.deepened_at).toLocaleDateString() }}
          </span>
        </div>

        <p v-if="deepenNotice" class="status-notice is-info" role="status">{{ deepenNotice }}</p>
        <p v-if="deepenError" class="status-notice is-error" role="alert">{{ deepenError }}</p>
        <p v-if="toggleError" class="status-notice is-error" role="alert">Could not update completion status.</p>
      </header>

      <div class="lesson-grid">
        <div class="lesson-main-col">
          <section class="wb-panel content-card" aria-labelledby="lesson-notes-title">
            <div class="wb-section-head">
              <h2 id="lesson-notes-title">Lesson Notes</h2>
              <button
                type="button"
                class="text-link"
                @click="openTutorWithPrompt(`Summarize the key interview takeaways and edge cases for ${currentLesson.title}.`)"
              >
                Ask Tutor about these notes →
              </button>
            </div>
            <div class="notes-prose">
              <MarkdownRenderer v-if="lessonNotesMarkdown" :content="lessonNotesMarkdown" />
              <p v-else class="empty-copy">No lesson notes recorded yet. Click Deepen Lesson to generate detailed notes.</p>
            </div>
          </section>

          <section
            v-if="visualDiagram && hasVisualDiagram"
            class="wb-panel content-card"
            aria-label="Architecture diagram"
          >
            <div class="wb-section-head">
              <h2>Architecture &amp; Flow</h2>
            </div>
            <LearningDiagram :diagram="visualDiagram" />
          </section>

          <section v-if="currentLesson.core_concepts?.length" class="wb-panel content-card" aria-label="Active recall checklist">
            <div class="wb-section-head">
              <h2>Active Recall Checklist</h2>
            </div>
            <ul class="recall-list">
              <li v-for="(concept, idx) in currentLesson.core_concepts" :key="idx" class="recall-row">
                <span>{{ concept }}</span>
                <div class="recall-btns">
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
                    Review
                  </button>
                </div>
              </li>
            </ul>
          </section>
        </div>

        <aside class="lesson-side-col">
          <section class="wb-panel side-card" aria-labelledby="sessions-preview-title">
            <div class="wb-section-head">
              <h2 id="sessions-preview-title">Guided Sessions</h2>
              <span class="count-pill">{{ sessions.length }}</span>
            </div>
            <p class="side-hint">Sessions open in a dedicated distraction-free workspace.</p>
            <ol v-if="paginatedSessionsPreview.length" class="session-preview-list">
              <li v-for="entry in paginatedSessionsPreview" :key="entry.ses.id || entry.globalIndex">
                <NuxtLink :to="sessionRoute(entry.ses, entry.globalIndex)" class="session-preview-link">
                  <span class="ses-num">{{ String(entry.globalIndex + 1).padStart(2, '0') }}</span>
                  <div class="ses-copy">
                    <strong>{{ entry.ses.title }}</strong>
                    <small v-if="entry.ses.timestamp || entry.ses.estimated_minutes">
                      {{ entry.ses.timestamp || `${entry.ses.estimated_minutes}m` }}
                    </small>
                  </div>
                </NuxtLink>
              </li>
            </ol>
            <div v-if="sessions.length > sessionListPageSize" class="sessions-pager">
              <button
                type="button"
                class="pager-mini-btn"
                :disabled="sessionListPage <= 1"
                @click="sessionListPage = Math.max(1, sessionListPage - 1)"
              >
                Prev
              </button>
              <span class="pager-mini-info">{{ Math.min(sessionListPage, sessionListTotalPages) }} / {{ sessionListTotalPages }}</span>
              <button
                type="button"
                class="pager-mini-btn"
                :disabled="sessionListPage >= sessionListTotalPages"
                @click="sessionListPage = Math.min(sessionListTotalPages, sessionListPage + 1)"
              >
                Next
              </button>
            </div>
            <NuxtLink v-if="firstSessionPath" :to="firstSessionPath" class="wb-btn wb-btn-primary full-width-btn">
              <span>Begin Session 01</span>
              <ArrowRight class="btn-icon" aria-hidden="true" />
            </NuxtLink>
          </section>

          <section v-if="videoList.length" class="wb-panel side-card" aria-labelledby="videos-title">
            <div class="wb-section-head">
              <h2 id="videos-title">YouTube References</h2>
              <span class="count-pill">{{ videoList.length }}</span>
            </div>
            <ul class="video-list">
              <li v-for="(vid, vIdx) in videoList" :key="vid.video_id || vIdx">
                <a
                  v-if="safeExternalHttpUrl(vid.url)"
                  :href="safeExternalHttpUrl(vid.url)"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="video-card"
                >
                  <PlayCircle class="video-icon" aria-hidden="true" />
                  <div class="video-copy">
                    <strong>{{ vid.title }}</strong>
                    <span>
                      {{ vid.channel || 'YouTube' }}
                      <template v-if="vid.duration"> · {{ vid.duration }}</template>
                    </span>
                  </div>
                  <ExternalLink class="ext-icon" aria-hidden="true" />
                </a>
              </li>
            </ul>
          </section>

          <section class="wb-panel side-card" aria-labelledby="my-notes-title">
            <div class="wb-section-head">
              <h2 id="my-notes-title">My Study Notes</h2>
              <span v-if="notesSavedStamp" class="saved-badge">Saved</span>
            </div>
            <textarea
              v-model="personalNotes"
              class="notes-textarea"
              rows="5"
              placeholder="Write your own takeaways, formulas, or follow-up questions…"
              @blur="saveNotes"
            />
            <button type="button" class="wb-btn wb-btn-outline full-width-btn" @click="saveNotes">
              Save Notes
            </button>
          </section>
        </aside>
      </div>
    </template>

    <Teleport to="body">
      <div v-if="isChatOpen" class="tutor-backdrop" @click="isChatOpen = false" />
      <aside
        v-if="isChatOpen"
        class="tutor-drawer"
        :class="{ 'is-resizing': isResizingDrawer }"
        :style="{ width: `${drawerWidth}px` }"
        aria-label="Lesson Tutor"
      >
        <div
          class="drawer-resize-handle"
          role="separator"
          aria-orientation="vertical"
          aria-label="Drag to resize Lesson Tutor"
          @mousedown="startResize"
        />
        <header class="tutor-drawer-head">
          <h2>Lesson Tutor</h2>
          <div class="drawer-head-actions">
            <button
              type="button"
              class="drawer-close"
              title="Toggle wide view"
              aria-label="Toggle wide view"
              @click="toggleExpandDrawer"
            >
              <Minimize2 v-if="drawerWidth >= 680" class="btn-icon" aria-hidden="true" />
              <Maximize2 v-else class="btn-icon" aria-hidden="true" />
            </button>
            <button type="button" class="drawer-close" aria-label="Close Lesson Tutor" @click="isChatOpen = false">
              <X class="btn-icon" aria-hidden="true" />
            </button>
          </div>
        </header>
        <div class="tutor-drawer-body">
          <WorkspaceChatPanel
            :workspace-id="workspaceId"
            :lesson-id="lessonId"
            :lesson-title="currentLesson?.title"
            :initial-prompt="pendingChatPrompt"
            drawer
            @consumed-pending="pendingChatPrompt = ''"
          />
        </div>
      </aside>
    </Teleport>
  </div>
</template>

<style scoped>
.lesson-overview-page { display: grid; gap: 1.15rem; }
.lesson-breadcrumb { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; }
.back-link, .adj-link { display: inline-flex; align-items: center; gap: 0.4rem; color: var(--ink-secondary); font-size: 0.82rem; font-weight: 600; text-decoration: none; }
.back-link:hover, .adj-link:hover { color: var(--brand-blue); }
.adjacent-links { display: flex; gap: 1rem; flex-wrap: wrap; }
.btn-icon, .chip-icon { width: 0.95rem; height: 0.95rem; }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.lesson-hero { padding: 1.4rem; display: grid; gap: 0.85rem; }
.hero-top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; }
.hero-badges { display: flex; flex-wrap: wrap; gap: 0.45rem; }
.meta-chip { display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.25rem 0.6rem; border-radius: var(--radius-pill); border: 1px solid var(--border-hairline); background: var(--bg-elevated); font-family: var(--font-mono); font-size: 0.7rem; color: var(--ink-secondary); text-transform: capitalize; }
.meta-chip.is-skill { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.hero-actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.lesson-hero h1 { margin: 0; font-size: clamp(1.35rem, 2.5vw, 1.85rem); letter-spacing: -0.02em; }
.hero-summary { margin: 0; color: var(--ink-secondary); line-height: 1.6; max-width: 72ch; }
.hero-cta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.85rem; padding-top: 0.25rem; }
.deepened-stamp { font-family: var(--font-mono); font-size: 0.72rem; color: var(--accent-teal); }
.done-icon { color: var(--accent-green-ink); }
.status-notice { margin: 0; padding: 0.6rem 0.85rem; border-radius: var(--radius-md); font-size: 0.82rem; }
.status-notice.is-info { background: var(--bg-active); color: var(--brand-blue); }
.status-notice.is-error { background: var(--accent-coral-dim); color: var(--accent-coral); }

.lesson-grid { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(18rem, 1fr); gap: 1.15rem; align-items: start; }
.lesson-main-col, .lesson-side-col { display: grid; gap: 1rem; }
.content-card, .side-card { padding: 1.25rem; display: grid; gap: 0.85rem; }
.text-link { background: transparent; border: 0; padding: 0; color: var(--brand-blue); font-size: 0.8rem; font-weight: 600; cursor: pointer; }
.notes-prose { line-height: 1.65; }
.empty-copy, .side-hint { margin: 0; font-size: 0.82rem; color: var(--ink-muted); }
.count-pill { padding: 0.15rem 0.5rem; border-radius: var(--radius-pill); background: var(--bg-elevated); font-family: var(--font-mono); font-size: 0.72rem; color: var(--ink-secondary); }

.session-preview-list, .video-list, .recall-list { margin: 0; padding: 0; list-style: none; display: grid; gap: 0.55rem; }
.session-preview-link, .video-card { display: flex; align-items: flex-start; gap: 0.65rem; padding: 0.65rem 0.75rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); text-decoration: none; transition: border-color 140ms ease; }
.session-preview-link:hover, .video-card:hover { border-color: var(--brand-blue); }
.ses-num { font-family: var(--font-mono); font-size: 0.72rem; font-weight: 700; color: var(--brand-blue); padding-top: 0.1rem; }
.ses-copy, .video-copy { display: grid; gap: 0.15rem; min-width: 0; flex: 1; }
.ses-copy strong, .video-copy strong { font-size: 0.84rem; line-height: 1.35; }
.ses-copy small, .video-copy span { font-size: 0.72rem; color: var(--ink-muted); }
.video-icon { width: 1.15rem; height: 1.15rem; color: var(--accent-coral); flex: none; margin-top: 0.1rem; }
.ext-icon { width: 0.85rem; height: 0.85rem; color: var(--ink-muted); flex: none; }
.sessions-pager { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.pager-mini-btn { padding: 0.25rem 0.6rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font-size: 0.74rem; cursor: pointer; }
.pager-mini-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.pager-mini-info { font-family: var(--font-mono); font-size: 0.72rem; color: var(--ink-muted); }
.full-width-btn { width: 100%; justify-content: center; }

.recall-row { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.6rem 0.75rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); font-size: 0.84rem; }
.recall-btns { display: flex; gap: 0.35rem; flex: none; }
.recall-btn { padding: 0.25rem 0.55rem; border-radius: var(--radius-pill); border: 1px solid var(--border-hairline); background: var(--bg-panel); color: var(--ink-secondary); font-size: 0.72rem; font-weight: 600; cursor: pointer; }
.recall-btn.is-confident { border-color: var(--accent-green-border); background: var(--accent-green-dim); color: var(--accent-green-ink); }
.recall-btn.is-review { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }

.notes-textarea { width: 100%; padding: 0.65rem 0.75rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font: inherit; font-size: 0.84rem; resize: vertical; }
.saved-badge { font-family: var(--font-mono); font-size: 0.7rem; color: var(--accent-green-ink); }

.tutor-backdrop { position: fixed; inset: 0; z-index: 80; background: rgba(15, 23, 42, 0.45); }
.tutor-drawer { position: fixed; top: 0; right: 0; bottom: 0; z-index: 85; max-width: 92vw; min-width: 340px; height: 100dvh; display: flex; flex-direction: column; background: var(--bg-panel); border-left: 1px solid var(--border-strong); box-shadow: var(--shadow-media); }
.tutor-drawer.is-resizing { user-select: none; }
.drawer-resize-handle { position: absolute; top: 0; left: -4px; bottom: 0; width: 8px; cursor: ew-resize; z-index: 2; }
.drawer-resize-handle:hover { background: color-mix(in srgb, var(--brand-blue) 28%, transparent); }
.tutor-drawer-head { display: flex; align-items: center; justify-content: space-between; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border-hairline); }
.drawer-head-actions { display: flex; gap: 0.35rem; flex: none; }
.tutor-drawer-head h2 { margin: 0; font-size: 1rem; }
.drawer-close { display: inline-flex; align-items: center; justify-content: center; width: 2rem; height: 2rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); cursor: pointer; }
.tutor-drawer-body { flex: 1 1 auto; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }

.lesson-loading { display: grid; gap: 1rem; }
.loading-hero { height: 10rem; }
.loading-body { height: 20rem; }

@media (max-width: 980px) {
  .lesson-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
