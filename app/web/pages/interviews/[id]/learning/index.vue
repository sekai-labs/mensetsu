<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { calculateLearningProgress } from '~/features/interviews/utils/interview.util'
import type { LearningUnitResponse } from '~/features/interviews/models/interview.model'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { ArrowRight, CheckCircle2, Circle, RefreshCw } from 'lucide-vue-next'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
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

const progress = computed(() => calculateLearningProgress(learningUnits.value || []))

const remainingMinutes = computed(() => {
  return (learningUnits.value || [])
    .filter((unit) => !(unit.completed || unit.is_completed))
    .reduce((total, unit) => total + (unit.estimated_minutes || 0), 0)
})

const totalPages = computed(() => {
  const total = (learningUnits.value || []).length
  return Math.max(1, Math.ceil(total / pageSize.value))
})

const paginatedUnits = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return (learningUnits.value || []).slice(start, start + pageSize.value)
})

const recommendedUnitId = computed(() => {
  const firstOpen = (learningUnits.value || []).find((unit) => !(unit.completed || unit.is_completed))
  return firstOpen?.id ?? null
})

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

const normalizeReference = (value: string) =>
  value
    .trim()
    .toLowerCase()
    .replace(/^learning_unit:/, '')
    .replace(/`/g, '')
    .replace(/\s+/g, ' ')

const unitTitleByReference = computed(() => {
  const map = new Map<string, string>()
  ;(learningUnits.value || []).forEach((unit) => {
    map.set(normalizeReference(unit.title), unit.title)
    map.set(normalizeReference(unit.id), unit.title)
  })
  return map
})

const isComplete = (unit: LearningUnitResponse) => Boolean(unit.completed || unit.is_completed)

const prerequisiteLabel = (unit: LearningUnitResponse) => {
  const prerequisites = unit.prerequisites ?? []
  if (!prerequisites.length) return ''
  return prerequisites
    .map((prerequisite) => unitTitleByReference.value.get(normalizeReference(prerequisite)) || prerequisite)
    .join(' · ')
}

const lessonPath = (unit: LearningUnitResponse) => {
  const lessonId = unit.id.replace(/^learning_unit:/, '').replace(/`/g, '')
  return `/interviews/${encodeURIComponent(workspaceId.value)}/learning/${encodeURIComponent(lessonId)}`
}

const goToPage = (page: number | string) => {
  if (typeof page !== 'number') return
  currentPage.value = Math.min(Math.max(page, 1), totalPages.value)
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
            {{ progress.completedCount }} of {{ progress.totalCount }} modules complete · {{ progress.totalMinutes }} min total
          </template>
        </p>
      </div>
    </header>

    <section v-if="!error && !(pending && !learningUnits)" class="wb-telemetry-strip" aria-label="Learning progress">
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
            :aria-label="`${progress.percentage}% of the study plan complete`"
          >
            <span class="progress-fill" :style="{ transform: `scaleX(${progress.percentage / 100})` }" />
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
          <span class="wb-skeleton loading-line" />
        </div>
      </div>

      <div v-else-if="!learningUnits?.length" class="state-inline">
        {{ $t('learning.empty') }}
      </div>

      <template v-else>
        <ol class="lesson-list">
          <li
            v-for="unit in paginatedUnits"
            :key="unit.id"
            class="lesson-row"
            :data-complete="isComplete(unit)"
            :data-recommended="unit.id === recommendedUnitId"
          >
            <div class="lesson-body">
              <div class="lesson-heading">
                <h3>{{ unit.title }}</h3>
                <span class="status-flag" :data-complete="isComplete(unit)">
                  {{ isComplete(unit) ? 'Complete' : (unit.id === recommendedUnitId ? 'Up next' : 'Open') }}
                </span>
              </div>
              <p v-if="unit.skill" class="lesson-skill">{{ unit.skill }}</p>
              <div v-if="unit.summary" class="lesson-summary">
                <MarkdownRenderer :content="unit.summary" dense />
              </div>
              <div class="lesson-meta">
                <span v-if="prerequisiteLabel(unit)" class="meta-chip">
                  After: {{ prerequisiteLabel(unit) }}
                </span>
                <span v-if="unit.chapters && unit.chapters.length > 0" class="meta-chip">
                  {{ unit.chapters.length }} {{ unit.chapters.length === 1 ? 'lesson' : 'lessons' }}
                </span>
                <span class="meta-chip">
                  {{ unit.estimated_minutes }} min
                </span>
              </div>
            </div>

            <div class="lesson-actions">
              <NuxtLink
                :to="lessonPath(unit)"
                class="wb-btn open-link"
                :class="unit.id === recommendedUnitId ? 'wb-btn-primary' : 'wb-btn-outline'"
              >
                <span>{{ isComplete(unit) ? 'Review module' : 'Start module' }}</span>
                <ArrowRight class="action-icon" aria-hidden="true" />
              </NuxtLink>

              <button
                type="button"
                class="wb-btn wb-btn-ghost complete-button"
                :disabled="togglingId !== null"
                :aria-pressed="isComplete(unit)"
                :aria-busy="togglingId === unit.id"
                @click="handleToggle(unit)"
              >
                <CheckCircle2 v-if="isComplete(unit)" class="complete-icon is-done" aria-hidden="true" />
                <Circle v-else class="complete-icon" aria-hidden="true" />
                <span>
                  {{ togglingId === unit.id
                    ? 'Updating…'
                    : isComplete(unit)
                      ? $t('learning.markIncomplete')
                      : $t('learning.markCompleted') }}
                </span>
              </button>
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
.wb-telemetry-value small {
  color: var(--ink-muted);
  font-size: 0.8rem;
  font-weight: 500;
}

.meter-wrap { width: 100%; display: grid; gap: 0.45rem; }
.meter-head { display: flex; align-items: baseline; justify-content: space-between; gap: 0.5rem; }
.meter-pct { font-size: 0.9rem; font-weight: 750; color: var(--accent-green); font-variant-numeric: tabular-nums; }
.progress-meter { position: relative; height: 0.5rem; border-radius: 9999px; overflow: hidden; background: var(--bg-elevated); }
.progress-fill { display: block; width: 100%; height: 100%; border-radius: 9999px; background: var(--accent-green); transform-origin: left center; transition: transform 260ms var(--ease-smooth); }

.register-count {
  padding: 0.18rem 0.6rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-size: 0.75rem;
  font-weight: 600;
}

.state-inline { padding: 1.25rem; color: var(--ink-muted); font-size: 0.875rem; }

.lesson-list { margin: 0; padding: 0; list-style: none; }

.lesson-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(11.5rem, auto);
  gap: 1.25rem;
  align-items: center;
  padding: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  transition: background-color 150ms ease;
}

.lesson-row:last-child { border-bottom: 0; }
.lesson-row:hover { background: var(--bg-elevated); }

.lesson-body { min-width: 0; display: grid; gap: 0.4rem; }
.lesson-heading { display: flex; align-items: center; gap: 0.65rem; flex-wrap: wrap; }
.lesson-heading h3 { margin: 0; color: var(--ink-primary); font-size: 1.02rem; font-weight: 700; letter-spacing: -0.015em; line-height: 1.35; }

.status-flag {
  padding: 0.2rem 0.6rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-size: 0.7rem;
  font-weight: 700;
  white-space: nowrap;
}

.lesson-row[data-recommended="true"] .status-flag {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-secondary-ink);
}

.status-flag[data-complete="true"] {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green-ink);
}

.lesson-skill {
  margin: 0;
  color: var(--brand-blue);
  font-size: 0.78rem;
  font-weight: 600;
}

.lesson-summary { margin-top: 0.15rem; }

.lesson-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-top: 0.35rem;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  padding: 0.2rem 0.6rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
  font-size: 0.75rem;
  font-weight: 500;
}

.lesson-actions {
  display: grid;
  gap: 0.45rem;
  justify-items: stretch;
  min-width: 11.5rem;
}

.open-link { justify-content: space-between; font-size: 0.84rem; }
.complete-button { justify-content: center; font-size: 0.78rem; }
.complete-icon { width: 0.95rem; height: 0.95rem; flex: none; color: var(--ink-muted); }
.complete-icon.is-done { color: var(--accent-green); }
.action-icon { width: 0.9rem; height: 0.9rem; flex: none; }

.register-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  padding: 1rem 1.25rem;
  border-top: 1px solid var(--border-hairline);
}

.footer-summary { color: var(--ink-muted); font-size: 0.8rem; }
.pager { display: flex; align-items: center; gap: 0.35rem; flex-wrap: wrap; }

.pager button {
  min-width: 2.25rem;
  height: 2.25rem;
  padding: 0 0.7rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
}

.pager button:hover:not(:disabled) { border-color: var(--border-strong); color: var(--ink-primary); }
.pager button[aria-current="page"] { border-color: transparent; background: var(--btn-primary-bg); color: var(--btn-primary-fg); }
.pager button:disabled { opacity: 0.45; cursor: not-allowed; }
.ellipsis { padding: 0 0.25rem; color: var(--ink-muted); }

.register-loading { padding: 0.5rem 1.25rem; }
.loading-row { padding: 1rem 0; border-bottom: 1px solid var(--border-hairline); }
.loading-line { display: block; height: 1rem; width: min(100%, 28rem); }

@media (max-width: 820px) {
  .lesson-row { grid-template-columns: minmax(0, 1fr); }
  .lesson-actions { grid-template-columns: 1fr 1fr; min-width: 0; }
}

@media (max-width: 560px) {
  .lesson-actions { grid-template-columns: 1fr; }
  .pager button { min-width: 44px; min-height: 44px; }
}
</style>
