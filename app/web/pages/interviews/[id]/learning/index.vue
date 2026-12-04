<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { calculateLearningProgress } from '~/features/interviews/utils/interview.util'
import type { LearningUnitResponse } from '~/features/interviews/models/interview.model'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { ArrowRight, RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key, requests and links. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceLearning, toggleLearningUnitCompleted } = useInterviewService()

const { data: learningUnits, pending, error, refresh } = await useAsyncData(
  `learning-plan-${workspaceId.value}`,
  () => getWorkspaceLearning(workspaceId.value)
)
const currentPage = ref(1)
const pageSize = ref(6)
const togglingId = ref<string | null>(null)
const toggleError = ref(false)

/**
 * Aggregated study-plan progress (completed/total counts, total minutes and
 * percentage) computed from the loaded learning units.
 */
const progress = computed(() => calculateLearningProgress(learningUnits.value || []))

/** Percentage label for the progress stamp: `—` on error, `…` while first loading. */
const completionPercentLabel = computed(() => {
  if (error.value) return '—'
  if (pending.value && !learningUnits.value) return '…'
  return `${progress.value.percentage}%`
})

/** Module-count label for the progress stamp, with loading/error placeholders. */
const completionCountLabel = computed(() => {
  if (error.value) return 'Unavailable'
  if (pending.value && !learningUnits.value) return 'Loading plan'
  return `${progress.value.completedCount} / ${progress.value.totalCount}`
})

/** Accessible/status stamp label summarizing completion percentage. */
const progressStampLabel = computed(() => {
  if (error.value) return 'Study plan unavailable'
  if (pending.value && !learningUnits.value) return 'Loading study plan progress'
  return `${progress.value.percentage}% of modules complete`
})

/** Estimated minutes remaining across units not marked complete. */
const remainingMinutes = computed(() => {
  return (learningUnits.value || [])
    .filter((unit) => !(unit.completed || unit.is_completed))
    .reduce((total, unit) => total + (unit.estimated_minutes || 0), 0)
})

/** Total lesson pages for the learning units, at least 1. */
const totalPages = computed(() => {
  const total = (learningUnits.value || []).length
  return Math.max(1, Math.ceil(total / pageSize.value))
})

/** Current page slice of learning units (`pageSize` per page, 6 by default). */
const paginatedUnits = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return (learningUnits.value || []).slice(start, start + pageSize.value)
})

/**
 * Page numbers to render, with `'...'` ellipsis entries; lists every page when
 * 7 or fewer, otherwise pins the first/last and a window around the current page.
 */
const visiblePages = computed(() => {
  const total = totalPages.value
  const current = currentPage.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const pages: (number | string)[] = [1]
  if (current > 3) pages.push('...')
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  for (let i = start; i <= end; i++) pages.push(i)
  if (current < total - 2) pages.push('...')
  pages.push(total)
  return pages
})

/**
 * Canonicalizes a learning-unit reference (id or title) for matching:
 * lowercases, strips a leading `learning_unit:` prefix and backticks, and
 * collapses whitespace.
 * @param value Raw id or title reference.
 * @returns Normalized lookup key.
 */
const normalizeReference = (value: string) =>
  value
    .trim()
    .toLowerCase()
    .replace(/^learning_unit:/, '')
    .replace(/`/g, '')
    .replace(/\s+/g, ' ')

/**
 * Maps each unit's normalized title and id to its 1-based position, used to
 * resolve prerequisites into `PR-xx` codes.
 */
const unitIndexByReference = computed(() => {
  const index = new Map<string, number>()
  ;(learningUnits.value || []).forEach((unit, position) => {
    index.set(normalizeReference(unit.title), position + 1)
    index.set(normalizeReference(unit.id), position + 1)
  })
  return index
})

/**
 * Whether a learning unit counts as completed, accepting either the `completed`
 * or legacy `is_completed` flag.
 * @param unit Learning unit to check.
 * @returns `true` when either completion flag is set.
 */
const isComplete = (unit: LearningUnitResponse) => Boolean(unit.completed || unit.is_completed)

/**
 * Formats a unit's prerequisites as `PR-xx` codes in study order.
 * Falls back to the raw prerequisite strings when none resolve to a known unit.
 * @param unit Learning unit whose prerequisites should be rendered.
 * @returns Display string, `None` when there are no prerequisites.
 */
const prerequisiteLabel = (unit: LearningUnitResponse) => {
  const prerequisites = unit.prerequisites ?? []
  if (!prerequisites.length) return 'None'
  const matched = prerequisites
    .map((prerequisite) => unitIndexByReference.value.get(normalizeReference(prerequisite)))
    .filter((position): position is number => typeof position === 'number')
  if (!matched.length) return prerequisites.join(', ')
  return matched.map((position) => `PR-${String(position).padStart(2, '0')}`).join(' · ')
}

/**
 * Builds the route to a unit's lesson detail page.
 * @param unit Learning unit to link to; its id has `learning_unit:` and backticks stripped.
 * @returns Absolute in-app path for the lesson, with encoded segments.
 */
const lessonPath = (unit: LearningUnitResponse) => {
  const lessonId = unit.id.replace(/^learning_unit:/, '').replace(/`/g, '')
  return `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId)}`
}

/**
 * Navigates to a page, clamping to `[1, totalPages]`.
 * Ignores ellipsis/string entries from the pager.
 * @param page Target page number, or a non-numeric ellipsis marker.
 */
const goToPage = (page: number | string) => {
  if (typeof page !== 'number') return
  currentPage.value = Math.min(Math.max(page, 1), totalPages.value)
}

/**
 * Toggles a learning unit's completed state, then reloads the plan.
 * Serializes toggles via `togglingId` (no-op while one is pending). A failed
 * toggle sets `toggleError`; a failed refresh is swallowed because the loader's
 * error state already covers it.
 * @param unit Unit to toggle.
 */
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
      // Page-level error state handles failed refresh.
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
            {{ progress.completedCount }} of {{ progress.totalCount }} modules complete · {{ progress.totalMinutes }} min total
          </template>
        </p>
      </div>

      <div class="progress-stamp" role="group" :aria-label="progressStampLabel">
        <span class="stamp-label">{{ $t('learning.completion') }}</span>
        <strong>{{ completionPercentLabel }}</strong>
        <span class="stamp-sub">{{ completionCountLabel }}</span>
      </div>
    </header>

    <section v-if="!error && !(pending && !learningUnits)" class="wb-telemetry-strip progress-strip" aria-label="Learning progress">
      <div class="wb-telemetry-cell">
        <div>
          <span class="wb-telemetry-label">Completed</span>
          <strong class="wb-telemetry-value">{{ progress.completedCount }} <small>/ {{ progress.totalCount }}</small></strong>
        </div>
      </div>
      <div class="wb-telemetry-cell">
        <div>
          <span class="wb-telemetry-label">Remaining</span>
          <strong class="wb-telemetry-value">{{ remainingMinutes }} <small>min</small></strong>
        </div>
      </div>
      <div class="wb-telemetry-cell">
        <div>
          <span class="wb-telemetry-label">Total time</span>
          <strong class="wb-telemetry-value">{{ progress.totalMinutes }} <small>min</small></strong>
        </div>
      </div>
      <div class="wb-telemetry-cell progress-meter-cell">
        <div class="meter-wrap">
          <span class="wb-telemetry-label">Plan progress</span>
          <div
            class="progress-meter"
            role="progressbar"
            :aria-valuenow="progress.percentage"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-label="`${progress.percentage}% of the study plan complete`"
          >
            <span class="progress-fill" :style="{ width: `${progress.percentage}%` }" />
          </div>
        </div>
      </div>
    </section>

    <div v-if="toggleError" class="wb-state wb-state-error" role="alert">
      {{ $t('learning.toggleError') }}
    </div>

    <section class="wb-panel" aria-labelledby="lesson-register-title">
      <div class="wb-section-head">
        <h2 id="lesson-register-title">Modules in study order</h2>
        <span class="register-count">{{ learningUnits?.length || 0 }} modules</span>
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
          <span class="wb-skeleton loading-index" />
          <span class="wb-skeleton loading-line" />
        </div>
      </div>

      <div v-else-if="!learningUnits?.length" class="state-inline">
        {{ $t('learning.empty') }}
      </div>

      <template v-else>
        <ol class="lesson-list">
          <li
            v-for="(unit, idx) in paginatedUnits"
            :key="unit.id"
            class="lesson-row"
            :data-complete="isComplete(unit)"
          >
            <span class="row-gutter" aria-hidden="true" />
            <div class="lesson-index" aria-hidden="true">
              {{ String((currentPage - 1) * pageSize + idx + 1).padStart(2, '0') }}
            </div>

            <div class="lesson-body">
              <div class="lesson-heading">
                <h3>{{ unit.title }}</h3>
                <span class="status-flag" :data-complete="isComplete(unit)">
                  {{ isComplete(unit) ? 'Complete' : 'Open' }}
                </span>
              </div>
              <p v-if="unit.skill" class="lesson-skill">{{ unit.skill }}</p>
              <div v-if="unit.summary" class="lesson-summary">
                <MarkdownRenderer :content="unit.summary" dense />
              </div>
              <div class="lesson-meta">
                <span class="meta-item">
                  <span class="meta-label">Requires</span>
                  <span class="meta-value wb-mono" :title="(unit.prerequisites ?? []).join(', ') || 'None'">
                    {{ prerequisiteLabel(unit) }}
                  </span>
                </span>
                <span class="meta-item">
                  <span class="meta-label">Lessons</span>
                  <span class="meta-value wb-mono">{{ unit.chapters?.length || 0 }}</span>
                </span>
                <span class="meta-item">
                  <span class="meta-label">Time</span>
                  <span class="meta-value wb-mono">{{ unit.estimated_minutes }} min</span>
                </span>
              </div>
            </div>

            <div class="lesson-actions">
              <button
                type="button"
                class="wb-btn wb-btn-outline complete-button"
                :disabled="togglingId !== null"
                :aria-pressed="isComplete(unit)"
                :aria-busy="togglingId === unit.id"
                @click="handleToggle(unit)"
              >
                <span class="complete-mark" aria-hidden="true">{{ isComplete(unit) ? '✓' : '○' }}</span>
                <span>
                  {{ togglingId === unit.id
                    ? 'Updating…'
                    : isComplete(unit)
                      ? $t('learning.markIncomplete')
                      : $t('learning.markCompleted') }}
                </span>
              </button>

              <NuxtLink :to="lessonPath(unit)" class="wb-btn wb-btn-primary open-link">
                <span>{{ isComplete(unit) ? 'Review module' : 'Start module' }}</span>
                <ArrowRight class="action-icon" aria-hidden="true" />
              </NuxtLink>
            </div>
          </li>
        </ol>

        <nav v-if="totalPages > 1" class="register-footer" aria-label="Study plan pages">
          <span class="footer-summary">
            Page {{ currentPage }} of {{ totalPages }} · {{ learningUnits?.length || 0 }} modules
          </span>

          <div class="pager">
            <button
              type="button"
              :disabled="currentPage <= 1"
              aria-label="Previous page"
              @click="goToPage(currentPage - 1)"
            >
              ← Previous
            </button>
            <template v-for="(page, pageIndex) in visiblePages" :key="`${page}-${pageIndex}`">
              <span v-if="page === '...'" class="ellipsis" aria-hidden="true">…</span>
              <button
                v-else
                type="button"
                :aria-current="currentPage === page ? 'page' : undefined"
                :aria-label="`Page ${page}`"
                @click="goToPage(page)"
              >
                {{ page }}
              </button>
            </template>
            <button
              type="button"
              :disabled="currentPage >= totalPages"
              aria-label="Next page"
              @click="goToPage(currentPage + 1)"
            >
              Next →
            </button>
          </div>
        </nav>
      </template>
    </section>
  </div>
</template>

<style scoped>
.progress-stamp {
  display: grid;
  grid-template-columns: auto auto;
  gap: 0.15rem 0.6rem;
  align-items: baseline;
  min-width: 9rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: 3px;
  background: var(--accent-teal-dim);
  padding: 0.5rem 0.75rem;
}

.stamp-label {
  color: var(--ink-muted);
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.progress-stamp strong {
  color: var(--accent-teal);
  font: 650 1.4rem/1 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.stamp-sub {
  grid-column: 1 / -1;
  color: var(--ink-secondary);
  font: 500 0.66rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

.wb-telemetry-value small {
  color: var(--ink-muted);
  font: 500 0.72rem/1 "JetBrains Mono", ui-monospace, monospace;
}

.meter-wrap { width: 100%; display: grid; gap: 0.4rem; }
.progress-meter { position: relative; height: 0.45rem; border-radius: 2px; overflow: hidden; background: var(--bg-canvas); border: 1px solid var(--border-hairline); }
.progress-fill { display: block; height: 100%; background: var(--accent-teal); }

.register-count { color: var(--ink-muted); font: 500 0.68rem/1.3 "JetBrains Mono", ui-monospace, monospace; }
.state-inline { padding: 1rem; color: var(--ink-muted); font-size: 0.8125rem; }

.lesson-list { margin: 0; padding: 0; list-style: none; }

.lesson-row {
  display: grid;
  grid-template-columns: 3px 2rem minmax(0, 1fr) minmax(11rem, auto);
  gap: 0.85rem;
  align-items: start;
  padding: 0.95rem 1rem 0.95rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.lesson-row:last-child { border-bottom: 0; }
.lesson-row:hover { background: var(--bg-elevated); }

.row-gutter { align-self: stretch; background: var(--accent-amber); }
.lesson-row[data-complete="true"] .row-gutter { background: var(--accent-teal); }

.lesson-index {
  padding-top: 0.15rem;
  color: var(--ink-muted);
  font: 600 0.74rem/1.45 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.lesson-body { min-width: 0; }
.lesson-heading { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.lesson-heading h3 { margin: 0; color: var(--ink-primary); font-size: 0.95rem; font-weight: 600; line-height: 1.35; }

.status-flag {
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  border-radius: 2px;
  padding: 0.12rem 0.38rem;
  font: 600 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  white-space: nowrap;
}

.status-flag[data-complete="true"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
}

.lesson-skill {
  margin: 0.25rem 0 0;
  color: var(--ink-muted);
  font: 500 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.lesson-summary { margin-top: 0.4rem; }
.lesson-meta { display: flex; flex-wrap: wrap; gap: 0.4rem 1.1rem; margin-top: 0.55rem; }
.meta-item { display: inline-flex; align-items: baseline; gap: 0.35rem; }
.meta-label { color: var(--ink-muted); font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.meta-value { color: var(--ink-secondary); font-size: 0.74rem; }

.lesson-actions { display: grid; gap: 0.45rem; justify-items: stretch; min-width: 11rem; }
.complete-button { justify-content: flex-start; font-size: 0.76rem; }
.complete-mark { color: var(--accent-teal); font: 600 0.85rem/1 "JetBrains Mono", ui-monospace, monospace; }
.open-link { justify-content: space-between; font-size: 0.78rem; }
.action-icon { width: 0.85rem; height: 0.85rem; flex: none; }

.register-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  padding: 0.85rem 1rem;
  border-top: 1px solid var(--border-hairline);
}

.footer-summary { color: var(--ink-muted); font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace; }
.pager { display: flex; align-items: center; gap: 0.3rem; flex-wrap: wrap; }

.pager button {
  min-width: 2.1rem;
  height: 2.1rem;
  padding: 0 0.55rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font: 600 0.72rem/1 "JetBrains Mono", ui-monospace, monospace;
  cursor: pointer;
}

.pager button:hover:not(:disabled) { border-color: var(--border-strong); color: var(--ink-primary); }
.pager button[aria-current="page"] { border-color: var(--accent-teal); background: var(--accent-teal-dim); color: var(--accent-teal); }
.pager button:disabled { opacity: 0.45; cursor: not-allowed; }
.ellipsis { padding: 0 0.2rem; color: var(--ink-muted); font: 600 0.72rem/1 "JetBrains Mono", ui-monospace, monospace; }

.register-loading { padding: 0; }
.loading-row { display: grid; grid-template-columns: 2.2rem minmax(0, 1fr); gap: 0.8rem; align-items: center; padding: 0.9rem 1rem; border-bottom: 1px solid var(--border-hairline); }
.loading-index { height: 0.75rem; width: 1.4rem; }
.loading-line { height: 0.75rem; width: min(100%, 26rem); }

@media (max-width: 820px) {
  .lesson-row { grid-template-columns: 3px 1.8rem minmax(0, 1fr); }
  .lesson-actions { grid-column: 3; grid-template-columns: 1fr 1fr; min-width: 0; }
}

@media (max-width: 560px) {
  .lesson-actions { grid-template-columns: 1fr; }
  .pager button { min-width: 44px; min-height: 44px; }
}
</style>
