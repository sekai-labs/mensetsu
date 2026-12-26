<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { calculateLearningProgress } from '~/features/interviews/utils/interview.util'
import type { LearningUnitResponse } from '~/features/interviews/models/interview.model'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Circle,
  Clock,
  Layers,
  MessageSquare,
  RefreshCw,
  Target,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceLearning, toggleLearningUnitCompleted } = useInterviewService()

const { data: learningUnits, pending, error, refresh } = await useAsyncData(
  () => `learning-plan-${workspaceId.value}`,
  () => getWorkspaceLearning(workspaceId.value),
  { watch: [workspaceId] }
)

const statusFilter = ref<'all' | 'open' | 'completed'>('all')
const searchQuery = ref('')
const expandedPrereqs = ref<Record<string, boolean>>({})
const togglingId = ref<string | null>(null)
const toggleError = ref(false)

const units = computed(() => learningUnits.value || [])
const progress = computed(() => calculateLearningProgress(units.value))

const remainingMinutes = computed(() =>
  units.value
    .filter((unit) => !(unit.completed || unit.is_completed))
    .reduce((total, unit) => total + (unit.estimated_minutes || 0), 0)
)

const isComplete = (unit: LearningUnitResponse) => Boolean(unit.completed || unit.is_completed)

const normalizeReference = (value: string) =>
  value
    .trim()
    .toLowerCase()
    .replace(/^learning_unit:/, '')
    .replace(/`/g, '')
    .replace(/\s+/g, ' ')

const unitByReference = computed(() => {
  const map = new Map<string, LearningUnitResponse>()
  for (const unit of units.value) {
    map.set(normalizeReference(unit.title), unit)
    map.set(normalizeReference(unit.id), unit)
    if (unit.skill) map.set(normalizeReference(unit.skill), unit)
  }
  return map
})

const resolvedPrerequisites = (unit: LearningUnitResponse) => {
  return (unit.prerequisites ?? []).map((raw) => {
    const matched = unitByReference.value.get(normalizeReference(raw))
    return {
      label: matched?.title || raw,
      done: matched ? isComplete(matched) : false,
    }
  })
}

const hasPendingPrerequisites = (unit: LearningUnitResponse) => {
  const prereqs = resolvedPrerequisites(unit)
  return prereqs.some((p) => !p.done)
}

const recommendedUnit = computed(() => {
  const readyOpen = units.value.find((u) => !isComplete(u) && !hasPendingPrerequisites(u))
  return readyOpen ?? units.value.find((u) => !isComplete(u)) ?? null
})

type VisualStatus = 'completed' | 'up_next' | 'prereqs_pending' | 'open'

const getVisualStatus = (unit: LearningUnitResponse): { key: VisualStatus; label: string } => {
  if (isComplete(unit)) return { key: 'completed', label: 'Completed' }
  if (unit.id === recommendedUnit.value?.id) return { key: 'up_next', label: 'Up next' }
  if (hasPendingPrerequisites(unit)) return { key: 'prereqs_pending', label: 'Prerequisites pending' }
  return { key: 'open', label: 'Ready to learn' }
}

const filteredUnits = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return units.value.filter((unit) => {
    const done = isComplete(unit)
    if (statusFilter.value === 'open' && done) return false
    if (statusFilter.value === 'completed' && !done) return false
    if (!q) return true
    return (
      unit.title.toLowerCase().includes(q) ||
      (unit.skill || '').toLowerCase().includes(q) ||
      (unit.summary || '').toLowerCase().includes(q)
    )
  })
})

const studyPage = ref(1)
const studyPageSize = 6
const studyTotalPages = computed(() => Math.max(1, Math.ceil(filteredUnits.value.length / studyPageSize)))
const safeStudyPage = computed(() => Math.min(studyPage.value, studyTotalPages.value))
const paginatedUnits = computed(() => {
  const start = (safeStudyPage.value - 1) * studyPageSize
  return filteredUnits.value.slice(start, start + studyPageSize)
})

watch([statusFilter, searchQuery], () => {
  studyPage.value = 1
})

const sessionPath = (unit: LearningUnitResponse, ses: { id?: string; session_id?: string }, sessionIndex: number) => {
  const sid = ses.id || ses.session_id || `ses_${sessionIndex + 1}`
  return `${lessonPath(unit)}/${encodeURIComponent(sid)}`
}

const lessonPath = (unit: LearningUnitResponse) => {
  const lessonId = unit.id.replace(/^learning_unit:/, '').replace(/`/g, '')
  return `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId)}`
}

const practicePath = (unit: LearningUnitResponse) => {
  const base = `/interviews/${encodeURIComponent(workspaceId.value)}/questions`
  return unit.skill ? `${base}?skill=${encodeURIComponent(unit.skill)}` : base
}

const chatPath = computed(() => `/interviews/${encodeURIComponent(workspaceId.value)}/chat`)

const togglePrereqExpand = (id: string) => {
  expandedPrereqs.value[id] = !expandedPrereqs.value[id]
}

const handleToggle = async (unit: LearningUnitResponse) => {
  if (togglingId.value) return
  togglingId.value = unit.id
  toggleError.value = false
  let toggled = false
  try {
    await toggleLearningUnitCompleted(workspaceId.value, unit.id)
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
  togglingId.value = null
}
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('learning.title') }}</h1>
        <p class="wb-page-lede">
          <template v-if="error">Study plan unavailable</template>
          <template v-else>
            {{ progress.completedCount }} of {{ progress.totalCount }} modules complete · {{ remainingMinutes }} min remaining
          </template>
        </p>
      </div>

      <NuxtLink :to="chatPath" class="wb-btn wb-btn-outline">
        <MessageSquare class="action-icon" aria-hidden="true" />
        <span>Study Chat</span>
      </NuxtLink>
    </header>

    <section v-if="!error && !(pending && !learningUnits)" class="learning-hero" aria-label="Learning progress">
      <dl class="learning-metrics">
        <div>
          <dt>Completed</dt>
          <dd>{{ progress.completedCount }} / {{ progress.totalCount }}</dd>
        </div>
        <div>
          <dt>Remaining</dt>
          <dd>{{ remainingMinutes }} min</dd>
        </div>
        <div>
          <dt>Total time</dt>
          <dd>{{ progress.totalMinutes }} min</dd>
        </div>
      </dl>

      <div class="meter-wrap">
        <div class="meter-head">
          <span class="wb-telemetry-label">Plan progress</span>
          <strong class="meter-pct">{{ progress.percentage }}%</strong>
        </div>
        <div
          class="progress-meter"
          role="progressbar"
          :aria-valuenow="progress.percentage"
          aria-valuemin="0"
          aria-valuemax="100"
        >
          <span class="progress-fill" :style="{ transform: `scaleX(${progress.percentage / 100})` }" />
        </div>
      </div>
    </section>

    <section v-if="recommendedUnit && !error" class="wb-panel focus-card" aria-label="Continue studying">
      <div class="focus-copy">
        <span class="status-pill" data-status="up_next">Up next</span>
        <h2 class="focus-title">{{ recommendedUnit.title }}</h2>
        <p v-if="recommendedUnit.summary" class="focus-summary">{{ recommendedUnit.summary }}</p>
        <div class="focus-meta">
          <span v-if="recommendedUnit.skill" class="meta-chip">
            <Target class="chip-icon" aria-hidden="true" />
            {{ recommendedUnit.skill }}
          </span>
          <span class="meta-chip">
            <Layers class="chip-icon" aria-hidden="true" />
            {{ recommendedUnit.chapters?.length || 0 }} sessions
          </span>
          <span class="meta-chip">
            <Clock class="chip-icon" aria-hidden="true" />
            {{ recommendedUnit.estimated_minutes }} min
          </span>
        </div>
      </div>
      <div class="focus-actions">
        <NuxtLink :to="lessonPath(recommendedUnit)" class="wb-btn wb-btn-primary">
          <BookOpen class="action-icon" aria-hidden="true" />
          <span>Begin Lesson</span>
          <ArrowRight class="action-icon" aria-hidden="true" />
        </NuxtLink>
        <NuxtLink :to="practicePath(recommendedUnit)" class="wb-btn wb-btn-outline">
          <span>Practice skill</span>
        </NuxtLink>
      </div>
    </section>

    <div v-if="toggleError" class="wb-state wb-state-error" role="alert">
      {{ $t('learning.toggleError') }}
    </div>

    <section class="wb-panel" aria-labelledby="lesson-register-title">
      <div class="wb-section-head syllabus-head">
        <div class="head-left">
          <h2 id="lesson-register-title">Study syllabus</h2>
          <div class="filter-tabs" role="tablist" aria-label="Filter modules">
            <button
              type="button"
              class="filter-pill"
              :class="{ 'is-active': statusFilter === 'all' }"
              @click="statusFilter = 'all'"
            >
              All ({{ units.length }})
            </button>
            <button
              type="button"
              class="filter-pill"
              :class="{ 'is-active': statusFilter === 'open' }"
              @click="statusFilter = 'open'"
            >
              Open ({{ units.length - progress.completedCount }})
            </button>
            <button
              type="button"
              class="filter-pill"
              :class="{ 'is-active': statusFilter === 'completed' }"
              @click="statusFilter = 'completed'"
            >
              Completed ({{ progress.completedCount }})
            </button>
          </div>
        </div>
        <div class="head-search">
          <AppSearchInput v-model="searchQuery" placeholder="Search module or skill…" />
        </div>
      </div>

      <div v-if="error" class="wb-state wb-state-error m-4" role="alert">
        <h3>{{ $t('learning.loadError') }}</h3>
        <p>Could not load the study plan. Try again.</p>
        <button type="button" class="wb-btn wb-btn-outline" @click="refresh()">
          <RefreshCw class="action-icon" aria-hidden="true" />
          {{ $t('common.retry') }}
        </button>
      </div>

      <div v-else-if="pending" class="register-loading" role="status" aria-busy="true" aria-label="Loading study plan">
        <div v-for="n in 4" :key="n" class="loading-row">
          <span class="wb-skeleton loading-line" />
        </div>
      </div>

      <div v-else-if="!filteredUnits.length" class="state-inline">
        {{ units.length ? 'No modules match this filter.' : $t('learning.empty') }}
      </div>

      <ol v-else class="lesson-list">
        <li
          v-for="(unit, idx) in paginatedUnits"
          :key="unit.id"
          class="lesson-row"
          :data-status="getVisualStatus(unit).key"
        >
          <div class="lesson-body">
            <div class="lesson-heading">
              <span class="lesson-num" aria-hidden="true">{{ String((safeStudyPage - 1) * studyPageSize + idx + 1).padStart(2, '0') }}</span>
              <h3>{{ unit.title }}</h3>
              <span class="status-pill" :data-status="getVisualStatus(unit).key">
                {{ getVisualStatus(unit).label }}
              </span>
            </div>

            <p v-if="unit.summary" class="lesson-summary-clamp">
              {{ unit.summary }}
            </p>

            <div class="lesson-meta">
              <span v-if="unit.skill" class="meta-chip skill-chip">
                {{ unit.skill }}
              </span>
              <span v-if="unit.depth_tier" class="meta-chip">
                {{ unit.depth_tier.replace(/_/g, ' ') }}
              </span>
              <span class="meta-chip">
                {{ unit.chapters?.length || 0 }} {{ (unit.chapters?.length || 0) === 1 ? 'session' : 'sessions' }}
              </span>
              <span v-if="unit.video_resources?.length || unit.video_url" class="meta-chip">
                {{ unit.video_resources?.length || 1 }} video{{ (unit.video_resources?.length || 1) > 1 ? 's' : '' }}
              </span>
              <span class="meta-chip">
                {{ unit.estimated_minutes }} min
              </span>

              <button
                v-if="resolvedPrerequisites(unit).length"
                type="button"
                class="meta-chip prereq-toggle"
                :aria-expanded="Boolean(expandedPrereqs[unit.id])"
                @click="togglePrereqExpand(unit.id)"
              >
                <span>Requires {{ resolvedPrerequisites(unit).length }} prerequisite{{ resolvedPrerequisites(unit).length > 1 ? 's' : '' }}</span>
                <ChevronDown class="chip-icon" :class="{ 'is-open': expandedPrereqs[unit.id] }" aria-hidden="true" />
              </button>
            </div>

            <ul v-if="expandedPrereqs[unit.id] && resolvedPrerequisites(unit).length" class="prereq-list">
              <li v-for="(p, pIdx) in resolvedPrerequisites(unit)" :key="pIdx" :data-done="p.done">
                <CheckCircle2 v-if="p.done" class="chip-icon is-done" aria-hidden="true" />
                <Circle v-else class="chip-icon" aria-hidden="true" />
                <span>{{ p.label }}</span>
              </li>
            </ul>

            <div v-if="unit.chapters?.length" class="unit-sessions-strip">
              <span class="strip-label">Guided Sessions:</span>
              <NuxtLink
                v-for="(ses, sIdx) in unit.chapters"
                :key="ses.id || sIdx"
                :to="sessionPath(unit, ses, sIdx)"
                class="session-chip-link"
              >
                <span class="ses-idx">S{{ String(sIdx + 1).padStart(2, '0') }}</span>
                <span>{{ ses.title }}</span>
              </NuxtLink>
            </div>
          </div>

          <div class="lesson-actions">
            <NuxtLink
              :to="lessonPath(unit)"
              class="wb-btn open-link"
              :class="getVisualStatus(unit).key === 'up_next' ? 'wb-btn-primary' : 'wb-btn-outline'"
            >
              <span>{{ isComplete(unit) ? 'Review' : 'Start learning' }}</span>
              <ArrowRight class="action-icon" aria-hidden="true" />
            </NuxtLink>

            <NuxtLink :to="practicePath(unit)" class="wb-btn wb-btn-ghost">
              <span>Practice skill</span>
            </NuxtLink>

            <button
              type="button"
              class="wb-btn wb-btn-ghost complete-button"
              :disabled="togglingId !== null"
              :aria-pressed="isComplete(unit)"
              @click="handleToggle(unit)"
            >
              <CheckCircle2 v-if="isComplete(unit)" class="complete-icon is-done" aria-hidden="true" />
              <Circle v-else class="complete-icon" aria-hidden="true" />
              <span>{{ togglingId === unit.id ? 'Updating…' : isComplete(unit) ? 'Done' : 'Mark done' }}</span>
            </button>
          </div>
        </li>
      </ol>

      <div v-if="filteredUnits.length > studyPageSize" class="study-pagination">
        <span class="pagination-meta">Page {{ Math.min(studyPage, studyTotalPages) }} of {{ studyTotalPages }} ({{ filteredUnits.length }} modules)</span>
        <div class="pagination-btns">
          <button
            type="button"
            class="wb-btn wb-btn-outline"
            :disabled="studyPage <= 1"
            @click="studyPage = Math.max(1, studyPage - 1)"
          >
            Previous
          </button>
          <button
            type="button"
            class="wb-btn wb-btn-outline"
            :disabled="studyPage >= studyTotalPages"
            @click="studyPage = Math.min(studyTotalPages, studyPage + 1)"
          >
            Next
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.learning-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(14rem, 20rem);
  gap: 1.25rem;
  align-items: center;
  padding: 1.25rem 1.4rem;
  border-radius: 1.25rem;
  background: var(--bg-hero);
}
.learning-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 2rem;
  margin: 0;
}
.learning-metrics dt {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--ink-secondary);
}
.learning-metrics dd {
  margin: 0.15rem 0 0;
  font-family: var(--font-mono);
  font-size: 1.15rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}
@media (max-width: 720px) {
  .learning-hero { grid-template-columns: minmax(0, 1fr); }
}
.unit-sessions-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; margin-top: 0.35rem; }
.strip-label { font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; color: var(--ink-muted); text-transform: uppercase; }
.session-chip-link { display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.22rem 0.55rem; border-radius: var(--radius-pill); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font-size: 0.74rem; text-decoration: none; }
.session-chip-link:hover { border-color: var(--brand-blue); color: var(--brand-blue); }
.ses-idx { font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; color: var(--brand-blue); }
.study-pagination { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; margin-top: 1rem; }
.pagination-meta { font-size: 0.8rem; color: var(--ink-muted); }
.pagination-btns { display: flex; gap: 0.5rem; }
.wb-telemetry-value small { color: var(--ink-muted); font-size: 0.8rem; font-weight: 500; }
.meter-wrap { width: 100%; display: grid; gap: 0.45rem; }
.meter-head { display: flex; align-items: baseline; justify-content: space-between; gap: 0.5rem; }
.meter-pct { font-size: 0.9rem; font-weight: 750; color: var(--accent-green); font-variant-numeric: tabular-nums; }
.progress-meter { position: relative; height: 0.5rem; border-radius: 9999px; overflow: hidden; background: var(--bg-elevated); }
.progress-fill { display: block; width: 100%; height: 100%; border-radius: 9999px; background: var(--accent-green); transform-origin: left center; transition: transform 260ms var(--ease-smooth); }

.focus-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.15rem 1.25rem;
  border-left: 4px solid var(--brand-blue);
  background: color-mix(in srgb, var(--accent-teal-dim) 45%, var(--bg-panel));
}
.focus-copy { flex: 1 1 22rem; min-width: 0; display: grid; gap: 0.45rem; }
.focus-title { margin: 0; font-size: 1.05rem; font-weight: 750; color: var(--ink-primary); }
.focus-summary { margin: 0; font-size: 0.85rem; color: var(--ink-secondary); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.focus-meta { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-top: 0.15rem; }
.focus-actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }

.syllabus-head { flex-wrap: wrap; gap: 0.75rem; }
.head-left { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
.head-search { width: min(100%, 17rem); }
.filter-tabs { display: inline-flex; flex-wrap: wrap; gap: 0.35rem; }
.filter-pill {
  padding: 0.25rem 0.65rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}
.filter-pill.is-active {
  border-color: var(--brand-blue);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
}

.status-pill {
  display: inline-flex;
  align-items: center;
  width: fit-content;
  padding: 0.14rem 0.55rem;
  border-radius: var(--radius-pill);
  font-size: 0.71rem;
  font-weight: 700;
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
}
.status-pill[data-status="completed"] {
  border-color: color-mix(in srgb, var(--accent-green) 45%, transparent);
  background: color-mix(in srgb, var(--accent-green) 14%, transparent);
  color: var(--accent-green);
}
.status-pill[data-status="up_next"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
}
.status-pill[data-status="prereqs_pending"] {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}

.lesson-list { list-style: none; margin: 0; padding: 0; display: grid; }
.lesson-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  border-left: 3px solid var(--border-strong);
}
.lesson-row:last-child { border-bottom: 0; }
.lesson-row[data-status="completed"] { border-left-color: var(--accent-green); }
.lesson-row[data-status="up_next"] { border-left-color: var(--brand-blue); background: color-mix(in srgb, var(--accent-teal-dim) 25%, transparent); }
.lesson-row[data-status="prereqs_pending"] { border-left-color: var(--accent-amber); }

.lesson-body { flex: 1 1 24rem; min-width: 0; display: grid; gap: 0.45rem; }
.lesson-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.lesson-num { font-family: var(--font-mono); font-size: 0.74rem; color: var(--ink-muted); font-weight: 700; }
.lesson-heading h3 { margin: 0; font-size: 0.96rem; font-weight: 700; color: var(--ink-primary); }
.lesson-summary-clamp {
  margin: 0;
  font-size: 0.84rem;
  line-height: 1.5;
  color: var(--ink-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.lesson-meta { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; }
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.16rem 0.52rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.74rem;
  font-weight: 550;
}
.skill-chip { color: var(--brand-blue); border-color: var(--accent-teal-border); background: var(--accent-teal-dim); font-weight: 650; }
.prereq-toggle { cursor: pointer; }
.prereq-toggle:hover { border-color: var(--border-strong); }
.chip-icon { width: 0.8rem; height: 0.8rem; flex: none; transition: transform 150ms ease; }
.chip-icon.is-open { transform: rotate(180deg); }
.chip-icon.is-done { color: var(--accent-green); }

.prereq-list {
  list-style: none;
  margin: 0.2rem 0 0;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  border: 1px solid var(--border-hairline);
  display: grid;
  gap: 0.3rem;
  font-size: 0.78rem;
  color: var(--ink-secondary);
}
.prereq-list li { display: flex; align-items: center; gap: 0.4rem; }
.prereq-list li[data-done="true"] { color: var(--accent-green); }

.lesson-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.45rem; flex: none; }
.action-icon, .complete-icon { width: 0.9rem; height: 0.9rem; flex: none; }
.complete-icon.is-done { color: var(--accent-green); }

.register-loading { padding: 1.25rem; display: grid; gap: 0.75rem; }
.loading-row { display: flex; }
.loading-line { height: 2.2rem; width: 100%; border-radius: var(--radius-sm); }
.state-inline { padding: 2rem; text-align: center; color: var(--ink-muted); font-size: 0.9rem; }
</style>
