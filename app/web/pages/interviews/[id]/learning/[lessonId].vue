<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key, requests and links. */
const workspaceId = computed(() => String(route.params.id))
/** Current lesson id from the route (`:lessonId`), stringified for the loader key and request. */
const lessonId = computed(() => String(route.params.lessonId))
const { getWorkspaceLearningUnit, toggleLearningUnitCompleted } = useInterviewService()

const { data: currentLesson, pending, error, refresh } = await useAsyncData(
  `learning-unit-${workspaceId.value}-${lessonId.value}`,
  () => getWorkspaceLearningUnit(workspaceId.value, lessonId.value)
)

const activeSessionIndex = ref<number>(0)
const isToggling = ref(false)
const toggleError = ref(false)

/** Chapter/session list for the loaded lesson; empty while loading or when absent. */
const chapters = computed(() => currentLesson.value?.chapters ?? [])
/** Whether the lesson is marked complete via either the `completed` or legacy `is_completed` flag. */
const isComplete = computed(() => Boolean(currentLesson.value?.completed || currentLesson.value?.is_completed))
/** Main lesson body, preferring `content_markdown` and falling back to `deep_dive_markdown`; empty when neither exists. */
const lessonContent = computed(() => currentLesson.value?.content_markdown || currentLesson.value?.deep_dive_markdown || '')

/**
 * In-page table of contents derived from available lesson data.
 * Includes the abstract only when a summary exists, always includes lesson notes,
 * and adds sessions/concepts only when chapters/core concepts are present; each
 * entry gets a zero-padded 1-based `number`.
 */
const sections = computed(() => {
  const list: Array<{ id: string; label: string }> = []
  if (currentLesson.value?.summary) list.push({ id: 'lesson-abstract', label: 'Abstract' })
  list.push({ id: 'lesson-notes', label: 'Lesson notes' })
  if (chapters.value.length) list.push({ id: 'lesson-sessions', label: 'Technical sessions' })
  if (currentLesson.value?.core_concepts?.length) list.push({ id: 'lesson-concepts', label: 'Core concepts' })
  return list.map((section, index) => ({
    ...section,
    number: String(index + 1).padStart(2, '0'),
  }))
})

/** Lookup of section id → zero-padded section number for the article headings. */
const sectionNumbers = computed(() => {
  const numbers: Record<string, string> = {}
  for (const section of sections.value) numbers[section.id] = section.number
  return numbers
})

/**
 * Activates a lesson session tab and scrolls the sessions section into view.
 * @param index Zero-based chapter index to select.
 */
const selectChapter = async (index: number) => {
  activeSessionIndex.value = index
  await nextTick()
  if (typeof document !== 'undefined') {
    document.getElementById('lesson-sessions')?.scrollIntoView({ block: 'start' })
  }
}

/**
 * Keyboard handler for the ARIA session tablist.
 * ArrowRight/ArrowLeft move to the next/previous tab with wrap-around, Home/End
 * jump to the first/last; other keys are ignored. Selection follows focus and the
 * matching tab button receives DOM focus on the next tick.
 * @param event `keydown` event from a session tab.
 * @param index Zero-based index of the tab that received the event.
 */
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

/**
 * Toggles the current lesson's completed state, then refreshes the lesson.
 * No-op while a toggle is in flight or before the lesson loaded. A failed toggle
 * sets `toggleError`; a failed refresh is swallowed because the loader's own
 * error state covers it. `isToggling` always resets.
 */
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
      // Page-level error handles failed refresh.
    }
  }
  isToggling.value = false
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
          <span v-if="currentLesson?.skill">Skill · {{ currentLesson.skill }}</span>
          <span v-if="currentLesson" class="status-flag" :data-complete="isComplete">
            {{ isComplete ? 'Complete' : 'Open' }}
          </span>
        </div>
      </div>

      <button
        v-if="currentLesson"
        type="button"
        class="wb-btn wb-btn-outline toggle-button"
        :data-complete="isComplete"
        :disabled="isToggling"
        :aria-pressed="isComplete"
        :aria-busy="isToggling"
        @click="handleToggle"
      >
        <span class="complete-mark" aria-hidden="true">{{ isComplete ? '✓' : '○' }}</span>
        <span>
          {{ isToggling
            ? 'Updating…'
            : isComplete
              ? $t('learning.markIncomplete')
              : $t('learning.markCompleted') }}
        </span>
      </button>
    </header>

    <div v-if="toggleError" class="wb-state wb-state-error" role="alert">
      {{ $t('learning.toggleError') }}
    </div>

    <div v-if="error" class="wb-state wb-state-error" role="alert">
      <h2>{{ $t('learning.lessonLoadError') }}</h2>
      <p>Could not load this lesson. Try again.</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">
        <RefreshCw class="action-icon" aria-hidden="true" />
        {{ $t('common.retry') }}
      </button>
    </div>

    <div v-else-if="pending" class="lesson-loading" role="status" aria-busy="true" aria-label="Loading lesson">
      <div class="wb-skeleton loading-line title" />
      <div class="wb-skeleton loading-line" />
      <div class="wb-skeleton loading-line" />
      <div class="wb-skeleton loading-line short" />
    </div>

    <div v-else-if="currentLesson" class="lesson-layout">
      <article class="wb-panel lesson-sheet" aria-labelledby="lesson-title">
        <h2 id="lesson-title" class="sr-only">{{ currentLesson.title }}</h2>

        <section v-if="currentLesson.summary" id="lesson-abstract" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-abstract'] }}</span>
            <h3 class="section-title">Summary</h3>
          </div>
          <div class="lesson-abstract">
            <MarkdownRenderer :content="currentLesson.summary" dense />
          </div>
        </section>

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
            <h3 class="section-title">Lessons</h3>
            <span class="section-count">{{ chapters.length }} lessons</span>
          </div>

          <div class="session-tabs" role="tablist" aria-label="Lessons">
            <button
              v-for="(session, sIdx) in chapters"
              :id="`session-tab-${sIdx}`"
              :key="session.id || sIdx"
              type="button"
              role="tab"
              class="session-tab"
              :aria-selected="activeSessionIndex === sIdx"
              :aria-controls="`session-panel-${sIdx}`"
              :tabindex="activeSessionIndex === sIdx ? 0 : -1"
              @click="activeSessionIndex = sIdx"
              @keydown="onChapterKeydown($event, sIdx)"
            >
              <span aria-hidden="true">S{{ String(sIdx + 1).padStart(2, '0') }}</span>
              <span>{{ session.title }}</span>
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
                <span v-if="chapter.timestamp" class="session-time">{{ chapter.timestamp }}</span>
              </div>
            </div>
            <p v-if="chapter.summary" class="session-summary">{{ chapter.summary }}</p>
            <div v-if="chapter.content || chapter.content_markdown" class="lesson-prose">
              <MarkdownRenderer :content="chapter.content || chapter.content_markdown || ''" />
            </div>
            <p v-else class="empty-note">No notes for this lesson yet.</p>
          </div>
        </section>

        <section v-if="currentLesson.core_concepts?.length" id="lesson-concepts" class="lesson-section">
          <div class="section-heading-row">
            <span class="section-number" aria-hidden="true">{{ sectionNumbers['lesson-concepts'] }}</span>
            <h3 class="section-title">Core concepts</h3>
          </div>
          <ol class="concept-list">
            <li v-for="(concept, idx) in currentLesson.core_concepts" :key="idx">
              <span class="concept-number" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <span>{{ concept }}</span>
            </li>
          </ol>
        </section>
      </article>

      <aside class="wb-panel lesson-margin" aria-label="Lesson contents">
        <section class="margin-block" aria-labelledby="lesson-index-title">
          <h2 id="lesson-index-title" class="margin-title">Contents</h2>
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
        </section>

        <section v-if="chapters.length" class="margin-block" aria-labelledby="session-register-title">
          <h2 id="session-register-title" class="margin-title">Lessons</h2>
          <ol class="session-register">
            <li v-for="(session, sIdx) in chapters" :key="session.id || sIdx">
              <button
                type="button"
                :aria-current="activeSessionIndex === sIdx ? 'true' : undefined"
                @click="selectChapter(sIdx)"
              >
                <span aria-hidden="true">S{{ String(sIdx + 1).padStart(2, '0') }}</span>
                <span>{{ session.title }}</span>
              </button>
            </li>
          </ol>
        </section>

        <section class="margin-block">
          <h2 class="margin-title">Details</h2>
          <dl class="margin-facts">
            <div>
              <dt>Skill</dt>
              <dd>{{ currentLesson.skill || 'General' }}</dd>
            </div>
            <div>
              <dt>Est. time</dt>
              <dd>{{ currentLesson.estimated_minutes || 30 }} min</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>{{ isComplete ? 'Completed' : 'Open' }}</dd>
            </div>
          </dl>
        </section>
      </aside>
    </div>

    <div v-else class="wb-state">
      This lesson is not available in the current study plan.
    </div>
  </div>
</template>

<style scoped>
.heading-main { min-width: 0; }

.back-link {
  display: inline-flex;
  align-items: center;
  min-height: 2rem;
  margin-bottom: 0.4rem;
  color: var(--accent-teal);
  font: 600 0.72rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  text-decoration: none;
}

.back-link:hover { text-decoration: underline; }

.lesson-facts {
  display: flex;
  align-items: center;
  gap: 0.4rem 0.9rem;
  flex-wrap: wrap;
  margin-top: 0.5rem;
  color: var(--ink-muted);
  font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.status-flag {
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  border-radius: 2px;
  padding: 0.12rem 0.38rem;
  font: 600 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace;
}

.status-flag[data-complete="true"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}

.toggle-button[data-complete="true"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}

.complete-mark { font: 600 0.85rem/1 "JetBrains Mono", ui-monospace, monospace; }
.action-icon { width: 0.85rem; height: 0.85rem; }

.lesson-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 17rem;
  gap: 1.25rem;
  align-items: start;
}

.lesson-sheet {
  width: 100%;
  min-width: 0;
  padding: 1.35rem clamp(1rem, 2.5vw, 1.85rem);
}

.lesson-section + .lesson-section {
  margin-top: 1.5rem;
  padding-top: 1.25rem;
  border-top: 1px solid var(--border-hairline);
}

.section-heading-row {
  display: flex;
  align-items: baseline;
  gap: 0.55rem;
  flex-wrap: wrap;
  margin-bottom: 0.65rem;
}

.section-number {
  color: var(--accent-teal);
  font: 600 0.74rem/1.3 "JetBrains Mono", ui-monospace, monospace;
}

.section-title {
  margin: 0;
  color: var(--ink-primary);
  font-size: 1.05rem;
  font-weight: 650;
}

.section-count {
  margin-left: auto;
  color: var(--ink-muted);
  font: 500 0.68rem/1.3 "JetBrains Mono", ui-monospace, monospace;
}

.lesson-abstract {
  border-left: 1px solid var(--accent-teal);
  padding: 0.25rem 0 0.25rem 0.9rem;
}

.lesson-prose { max-width: 70ch; }
.empty-note { margin: 0; color: var(--ink-muted); font-size: 0.82rem; font-style: italic; }

.session-tabs {
  display: flex;
  gap: 0.25rem;
  margin-bottom: 0.85rem;
  overflow-x: auto;
  border-bottom: 1px solid var(--border-hairline);
}

.session-tab {
  display: inline-flex;
  flex: none;
  align-items: baseline;
  gap: 0.4rem;
  min-height: 2.5rem;
  padding: 0.5rem 0.65rem;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}

.session-tab:hover { color: var(--ink-primary); }
.session-tab[aria-selected="true"] {
  border-bottom-color: var(--accent-teal);
  background: var(--bg-active);
  color: var(--accent-teal);
}

.session-tab span:first-child { font: 600 0.66rem/1.3 "JetBrains Mono", ui-monospace, monospace; }

.session-panel {
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-canvas);
  padding: 1rem;
}

.session-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  margin-bottom: 0.6rem;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
}

.session-panel-head h4 { margin: 0; color: var(--ink-primary); font-size: 0.95rem; font-weight: 650; }
.session-panel-meta { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; }

.focus-stamp {
  border: 1px solid var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  border-radius: 2px;
  padding: 0.12rem 0.4rem;
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.session-time { color: var(--ink-muted); font: 500 0.66rem/1.3 "JetBrains Mono", ui-monospace, monospace; }
.session-summary { margin: 0 0 0.65rem; color: var(--ink-muted); font-size: 0.82rem; font-style: italic; }

.concept-list { margin: 0.3rem 0 0; padding: 0; list-style: none; border-top: 1px solid var(--border-hairline); }
.concept-list li {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  gap: 0.55rem;
  padding: 0.55rem 0;
  border-bottom: 1px solid var(--border-hairline);
  color: var(--ink-secondary);
  font-size: 0.85rem;
  line-height: 1.55;
}
.concept-number { color: var(--accent-teal); font: 600 0.7rem/1.5 "JetBrains Mono", ui-monospace, monospace; }

.lesson-margin {
  position: sticky;
  top: 4rem;
  display: grid;
  gap: 1rem;
  padding: 1rem;
  max-height: calc(100vh - 5rem);
  overflow-y: auto;
}

.margin-block + .margin-block { border-top: 1px solid var(--border-hairline); padding-top: 0.9rem; }
.margin-title {
  margin: 0 0 0.55rem;
  color: var(--ink-muted);
  font: 600 0.66rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.margin-index, .session-register { margin: 0; padding: 0; list-style: none; }
.margin-index li + li, .session-register li + li { border-top: 1px solid var(--border-hairline); }

.margin-index a {
  display: flex;
  gap: 0.55rem;
  padding: 0.42rem 0;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  text-decoration: none;
}

.margin-index a:hover { color: var(--accent-teal); text-decoration: underline; }
.margin-index a span:first-child { min-width: 1.4rem; color: var(--accent-teal); font: 600 0.68rem/1.45 "JetBrains Mono", ui-monospace, monospace; }

.session-register button {
  display: flex;
  gap: 0.55rem;
  width: 100%;
  min-height: 2.2rem;
  padding: 0.4rem 0;
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.76rem;
  text-align: left;
  cursor: pointer;
}

.session-register button:hover, .session-register button[aria-current="true"] { color: var(--accent-teal); }
.session-register button span:first-child { min-width: 1.7rem; color: var(--accent-teal); font: 600 0.66rem/1.45 "JetBrains Mono", ui-monospace, monospace; }

.margin-facts { display: grid; gap: 0.25rem; margin: 0; }
.margin-facts div { display: flex; align-items: baseline; justify-content: space-between; gap: 0.5rem; padding: 0.35rem 0; border-bottom: 1px solid var(--border-hairline); font-size: 0.76rem; }
.margin-facts dt { color: var(--ink-muted); font-weight: 600; }
.margin-facts dd { margin: 0; color: var(--ink-primary); font: 500 0.74rem/1.4 "JetBrains Mono", ui-monospace, monospace; text-align: right; }

.lesson-loading { display: grid; gap: 0.75rem; padding: 1rem 0; }
.loading-line { width: 100%; height: 0.8rem; }
.loading-line.title { width: 42%; }
.loading-line.short { width: 64%; }

@media (max-width: 960px) {
  .lesson-layout { grid-template-columns: minmax(0, 1fr); }
  .lesson-margin { position: static; order: -1; max-height: none; }
}

@media (max-width: 560px) {
  .session-tab, .toggle-button { min-height: 44px; }
}
</style>
