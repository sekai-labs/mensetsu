<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { VideoResource } from '~/features/interviews/models/interview.model'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import SkillPracticePanel from '~/components/learning/SkillPracticePanel.vue'
import WorkspaceChatPanel from '~/components/learning/WorkspaceChatPanel.vue'
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Circle,
  Clock,
  ExternalLink,
  Maximize2,
  MessageSquare,
  Minimize2,
  PlayCircle,
  X,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const lessonId = computed(() => String(route.params.lessonId))
const sessionId = computed(() => String(route.params.sessionId))
const { getWorkspaceLearningSession, toggleLearningSessionCompleted } = useInterviewService()

const { data: sessionPayload, pending, error, refresh } = await useAsyncData(
  () => `learning-session-${workspaceId.value}-${lessonId.value}-${sessionId.value}`,
  () => getWorkspaceLearningSession(workspaceId.value, lessonId.value, sessionId.value),
  { watch: [workspaceId, lessonId, sessionId] }
)

const activeSession = computed(() => sessionPayload.value?.session || null)
const isDone = ref(false)
const isToggling = ref(false)
const toggleError = ref(false)

watch(
  activeSession,
  (ses) => {
    if (!ses) return
    if (typeof ses.completed === 'boolean') {
      isDone.value = ses.completed
      return
    }
    if (typeof window !== 'undefined') {
      try {
        const raw = window.localStorage.getItem(
          `mensetsu:study:${workspaceId.value}:${lessonId.value}:session:${sessionId.value}:done`
        )
        isDone.value = raw === 'true'
      } catch {
        isDone.value = false
      }
    }
  },
  { immediate: true }
)

const handleToggleDone = async () => {
  if (!activeSession.value || isToggling.value) return
  isToggling.value = true
  toggleError.value = false
  const prev = isDone.value
  const next = !prev
  isDone.value = next
  const storageKey = `mensetsu:study:${workspaceId.value}:${lessonId.value}:session:${sessionId.value}:done`
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(storageKey, String(next))
  }
  const targetSessionId = activeSession.value.id || activeSession.value.session_id || sessionId.value
  try {
    const res = await toggleLearningSessionCompleted(
      workspaceId.value,
      lessonId.value,
      targetSessionId
    )
    isDone.value = res.completed
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(storageKey, String(res.completed))
    }
  } catch {
    isDone.value = prev
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(storageKey, String(prev))
    }
    toggleError.value = true
  } finally {
    isToggling.value = false
  }
}

const videoList = computed<VideoResource[]>(() => {
  const p = sessionPayload.value
  if (!p) return []
  if (p.video_resources?.length) return p.video_resources
  if (p.video_url) return [{ title: p.video_title || `${p.lesson_title} Video`, url: p.video_url }]
  return []
})

const studyPlanPath = computed(() => `/interviews/${encodeURIComponent(workspaceId.value)}/learning`)
const lessonOverviewPath = computed(
  () => `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId.value)}`
)
const sessionRoute = (sid: string) =>
  `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId.value)}/${encodeURIComponent(sid)}`

// Draggable Lesson Tutor Drawer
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
    const nextW = Math.min(maxW, Math.max(360, window.innerWidth - e.clientX))
    drawerWidth.value = nextW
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

const askTutorAboutSession = () => {
  const title = activeSession.value?.title || sessionPayload.value?.lesson_title || ''
  pendingChatPrompt.value = `Walk me through "${title}" step by step, including common interview traps.`
  isChatOpen.value = true
}
</script>

<template>
  <div class="wb-page session-detail-page">
    <header class="sessions-topbar">
      <div class="topbar-left">
        <nav class="breadcrumb-links" aria-label="Breadcrumb">
          <NuxtLink :to="studyPlanPath" class="back-link">
            <ArrowLeft class="btn-icon" aria-hidden="true" />
            <span>Study Plan</span>
          </NuxtLink>
          <span class="crumb-sep">/</span>
          <NuxtLink :to="lessonOverviewPath" class="back-link">
            <span>{{ sessionPayload?.lesson_title || 'Lesson Notes' }}</span>
          </NuxtLink>
        </nav>
        <div v-if="activeSession && sessionPayload" class="topbar-title-block">
          <h1>{{ activeSession.title }}</h1>
          <span class="progress-text">
            Session {{ String(sessionPayload.position).padStart(2, '0') }} of {{ String(sessionPayload.total_sessions).padStart(2, '0') }}
          </span>
        </div>
      </div>

      <button type="button" class="wb-btn wb-btn-outline" @click="isChatOpen = true">
        <MessageSquare class="btn-icon" aria-hidden="true" />
        <span>Lesson Tutor</span>
      </button>
    </header>

    <section v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>Could not load session</h2>
      <p>{{ error.message || String(error) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">Retry</button>
    </section>

    <section v-else-if="pending && !activeSession" class="sessions-loading" aria-busy="true">
      <div class="wb-skeleton loading-box" />
    </section>

    <main v-else-if="activeSession && sessionPayload" class="session-detail-main">
      <article class="wb-panel session-card">
        <header class="session-header">
          <div class="session-meta">
            <span class="session-pill">Session {{ String(sessionPayload.position).padStart(2, '0') }}</span>
            <span v-if="activeSession.timestamp || activeSession.estimated_minutes" class="time-pill">
              <Clock class="chip-icon" aria-hidden="true" />
              {{ activeSession.timestamp || `${activeSession.estimated_minutes}m` }}
            </span>
            <span v-if="activeSession.focus_area" class="focus-pill">{{ activeSession.focus_area }}</span>
          </div>
          <h2>{{ activeSession.title }}</h2>
        </header>

        <div class="session-body">
          <MarkdownRenderer
            :content="activeSession.content_markdown || activeSession.content || activeSession.summary || ''"
          />
        </div>

        <div v-if="videoList.length" class="session-videos">
          <h3>YouTube References</h3>
          <div class="video-chips">
            <template v-for="(vid, vIdx) in videoList" :key="vid.video_id || vIdx">
              <a
                v-if="safeExternalHttpUrl(vid.url)"
                :href="safeExternalHttpUrl(vid.url)"
                target="_blank"
                rel="noopener noreferrer"
                class="mini-video-link"
              >
                <PlayCircle class="video-icon" aria-hidden="true" />
                <span>{{ vid.title }}</span>
                <ExternalLink class="ext-icon" aria-hidden="true" />
              </a>
            </template>
          </div>
        </div>

        <footer class="session-footer">
          <div class="session-actions-left">
            <button type="button" class="wb-btn wb-btn-outline" :disabled="isToggling" @click="handleToggleDone">
              <CheckCircle2 v-if="isDone" class="btn-icon is-done" aria-hidden="true" />
              <Circle v-else class="btn-icon" aria-hidden="true" />
              <span>{{ isDone ? 'Completed' : 'Mark Session Done' }}</span>
            </button>

            <button type="button" class="wb-btn wb-btn-outline" @click="askTutorAboutSession">
              <MessageSquare class="btn-icon" aria-hidden="true" />
              <span>Quiz me on this session</span>
            </button>
          </div>

          <nav class="session-pagination" aria-label="Session navigation">
            <NuxtLink
              v-if="sessionPayload.prev_session_id"
              :to="sessionRoute(sessionPayload.prev_session_id)"
              class="wb-btn wb-btn-outline"
            >
              <ArrowLeft class="btn-icon" aria-hidden="true" />
              <span>Previous Session</span>
            </NuxtLink>
            <NuxtLink
              v-if="sessionPayload.next_session_id"
              :to="sessionRoute(sessionPayload.next_session_id)"
              class="wb-btn wb-btn-primary"
            >
              <span>Next Session</span>
              <ArrowRight class="btn-icon" aria-hidden="true" />
            </NuxtLink>
            <NuxtLink
              v-else
              :to="lessonOverviewPath"
              class="wb-btn wb-btn-primary"
            >
              <span>Finish Lesson</span>
              <ArrowRight class="btn-icon" aria-hidden="true" />
            </NuxtLink>
          </nav>
        </footer>
        <p v-if="toggleError" class="status-notice is-error" role="alert">Could not update session status.</p>
      </article>

      <section v-if="sessionPayload.skill" class="wb-panel practice-card" aria-label="Skill practice">
        <SkillPracticePanel
          :workspace-id="workspaceId"
          :skill="sessionPayload.skill"
        />
      </section>
    </main>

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
          <h2>Lesson Tutor — {{ activeSession?.title }}</h2>
          <div class="drawer-head-actions">
            <button
              type="button"
              class="drawer-icon-btn"
              title="Toggle wide view"
              aria-label="Toggle wide view"
              @click="toggleExpandDrawer"
            >
              <Minimize2 v-if="drawerWidth >= 680" class="btn-icon" aria-hidden="true" />
              <Maximize2 v-else class="btn-icon" aria-hidden="true" />
            </button>
            <button type="button" class="drawer-icon-btn" aria-label="Close Lesson Tutor" @click="isChatOpen = false">
              <X class="btn-icon" aria-hidden="true" />
            </button>
          </div>
        </header>
        <div class="tutor-drawer-body">
          <WorkspaceChatPanel
            :workspace-id="workspaceId"
            :lesson-id="lessonId"
            :lesson-title="sessionPayload?.lesson_title"
            :session-title="activeSession?.title"
            :section-context="activeSession?.content_markdown || activeSession?.content || ''"
            :pending-prompt="pendingChatPrompt"
            drawer
            @consumed-pending="pendingChatPrompt = ''"
          />
        </div>
      </aside>
    </Teleport>
  </div>
</template>

<style scoped>
.session-detail-page { display: grid; gap: 1.1rem; }
.sessions-topbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; }
.topbar-left { display: grid; gap: 0.35rem; }
.breadcrumb-links { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
.crumb-sep { color: var(--ink-muted); font-size: 0.8rem; }
.back-link { display: inline-flex; align-items: center; gap: 0.35rem; color: var(--ink-secondary); font-size: 0.82rem; font-weight: 600; text-decoration: none; }
.back-link:hover { color: var(--brand-blue); }
.topbar-title-block h1 { margin: 0; font-size: clamp(1.3rem, 2.2vw, 1.7rem); letter-spacing: -0.015em; }
.progress-text { font-family: var(--font-mono); font-size: 0.72rem; color: var(--ink-muted); }
.btn-icon, .chip-icon { width: 0.95rem; height: 0.95rem; }
.is-done { color: var(--accent-green-ink); }

.session-detail-main { display: grid; gap: 1rem; }
.session-card, .practice-card { padding: 1.45rem; display: grid; gap: 1.1rem; }
.session-header { display: grid; gap: 0.5rem; padding-bottom: 0.85rem; border-bottom: 1px solid var(--border-hairline); }
.session-meta { display: flex; flex-wrap: wrap; gap: 0.45rem; align-items: center; }
.session-pill { padding: 0.2rem 0.55rem; border-radius: var(--radius-pill); background: var(--bg-active); color: var(--brand-blue); font-family: var(--font-mono); font-size: 0.7rem; font-weight: 700; }
.time-pill, .focus-pill { display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.2rem 0.55rem; border-radius: var(--radius-pill); border: 1px solid var(--border-hairline); background: var(--bg-elevated); font-size: 0.72rem; color: var(--ink-secondary); }
.session-header h2 { margin: 0; font-size: 1.35rem; }
.session-body { line-height: 1.7; max-width: 82ch; }

.session-videos { display: grid; gap: 0.5rem; padding-top: 0.75rem; border-top: 1px solid var(--border-hairline); }
.session-videos h3 { margin: 0; font-family: var(--font-mono); font-size: 0.7rem; text-transform: uppercase; color: var(--ink-muted); }
.video-chips { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.mini-video-link { display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.45rem 0.65rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font-size: 0.78rem; text-decoration: none; }
.mini-video-link:hover { border-color: var(--brand-blue); }
.video-icon { width: 0.95rem; height: 0.95rem; color: var(--accent-coral); flex: none; }
.ext-icon { width: 0.75rem; height: 0.75rem; color: var(--ink-muted); flex: none; }

.session-footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.85rem; padding-top: 1rem; border-top: 1px solid var(--border-hairline); }
.session-actions-left, .session-pagination { display: flex; flex-wrap: wrap; gap: 0.5rem; }

.tutor-backdrop { position: fixed; inset: 0; z-index: 80; background: rgba(15, 23, 42, 0.45); }
.tutor-drawer { position: fixed; top: 0; right: 0; bottom: 0; z-index: 85; max-width: 92vw; min-width: 340px; height: 100dvh; display: flex; flex-direction: column; background: var(--bg-panel); border-left: 1px solid var(--border-strong); box-shadow: var(--shadow-media); }
.tutor-drawer.is-resizing { user-select: none; }
.drawer-resize-handle { position: absolute; top: 0; left: -4px; bottom: 0; width: 8px; cursor: ew-resize; z-index: 2; }
.drawer-resize-handle:hover { background: color-mix(in srgb, var(--brand-blue) 28%, transparent); }
.tutor-drawer-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border-hairline); }
.tutor-drawer-head h2 { margin: 0; font-size: 0.95rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.drawer-head-actions { display: flex; gap: 0.35rem; flex: none; }
.drawer-icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 2rem; height: 2rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); cursor: pointer; }
.tutor-drawer-body { flex: 1 1 auto; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
.sessions-loading .loading-box { height: 24rem; }
</style>
