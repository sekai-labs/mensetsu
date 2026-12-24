<script setup lang="ts">
import { ref, computed } from 'vue'
import { onClickOutside, useEventListener } from '@vueuse/core'
import {
  Activity,
  ChevronDown,
  ExternalLink,
  Wifi,
  WifiOff,
} from 'lucide-vue-next'
import type { WorkspaceStatus, PipelinePhase } from '~/models/common.model'

interface Props {
  status?: WorkspaceStatus | string
  currentPhase?: PipelinePhase | string
  progressPercent?: number
  isConnected?: boolean
  message?: string
  workspaceId?: string
  align?: 'left' | 'right'
}

const props = withDefaults(defineProps<Props>(), {
  status: 'pending',
  currentPhase: 'preparing_input',
  progressPercent: 0,
  isConnected: false,
  message: '',
  workspaceId: '',
  align: 'right',
})

const isOpen = ref(false)
const popoverRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)

onClickOutside(popoverRef, () => {
  if (isOpen.value) isOpen.value = false
})

useEventListener('keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape' && isOpen.value) {
    isOpen.value = false
    triggerRef.value?.focus()
  }
})

/**
 * Toggle the activity popover open state.
 */
const togglePopover = () => {
  isOpen.value = !isOpen.value
}

/**
 * Whether the indicator should render: hidden only when the workspace status is
 * `ready` (case-insensitive), so pending/processing/failed states stay visible.
 */
const isVisible = computed(() => props.status?.toLowerCase() !== 'ready')
/**
 * Whether the workspace status is a terminal failure (`failed` or `error`).
 */
const isFailed = computed(() => {
  const s = props.status?.toLowerCase()
  return s === 'failed' || s === 'error'
})
/**
 * Whether the workspace is actively working (`processing`, `running`, or
 * `pending`), used to show animated progress styling.
 */
const isRunning = computed(() => {
  const s = props.status?.toLowerCase()
  return s === 'processing' || s === 'running' || s === 'pending'
})

/**
 * Human-readable phase label: underscores become spaces and word initials are
 * capitalized. Falls back to `Starting` when no phase is set.
 */
const formattedPhase = computed(() => {
  if (!props.currentPhase) return 'Starting'
  return props.currentPhase
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase())
})

/**
 * One-sentence description of the current pipeline phase. An explicit
 * `message` prop always wins; otherwise each known phase maps to fixed copy,
 * and unknown phases get a generic working message.
 */
const phaseDescription = computed(() => {
  if (props.message) return props.message
  switch (props.currentPhase) {
    case 'preparing_input':
      return 'Checking your resume and the role details'
    case 'analyzing_resume':
      return 'Reading your resume for skills and experience'
    case 'reading_job_description':
      return 'Reading the job requirements and level'
    case 'researching_company':
      return 'Researching the company and its products'
    case 'researching_engineering_environment':
      return 'Reading engineering blogs and architecture notes'
    case 'extracting_role_requirements':
      return 'Comparing requirements with the role'
    case 'mapping_resume_evidence':
      return 'Comparing your experience with the role'
    case 'constructing_knowledge_graph':
      return 'Building the skill map'
    case 'building_learning_plan':
      return 'Planning the study order'
    case 'generating_lessons':
      return 'Writing the lessons'
    case 'building_interview_question_book':
      return 'Writing practice questions'
    case 'final_validation':
      return 'Checking sources and answers'
    default:
      return 'Working on your preparation'
  }
})
</script>

<template>
  <div v-if="isVisible" ref="popoverRef" class="research-status">
    <button
      ref="triggerRef"
      type="button"
      class="status-trigger"
      :class="{ 'is-failed': isFailed, 'is-open': isOpen }"
      :aria-expanded="isOpen"
      aria-haspopup="dialog"
      :aria-label="`Preparation status: ${formattedPhase}, ${progressPercent}% complete`"
      @click="togglePopover"
    >
      <span class="status-dot-wrap" aria-hidden="true">
        <span v-if="isRunning" class="status-ping" :class="{ 'is-failed': isFailed }" />
        <span class="status-dot" :class="{ 'is-failed': isFailed }" />
      </span>

      <span class="status-phase">{{ formattedPhase }}</span>
      <span v-if="!isFailed" class="status-percent">{{ progressPercent }}%</span>
      <ChevronDown class="status-chevron" :class="{ 'is-open': isOpen }" aria-hidden="true" />
    </button>

    <div
      v-if="isOpen"
      class="status-popover"
      :class="{ 'align-left': align === 'left' }"
      role="dialog"
      aria-label="Preparation status"
    >
      <div class="popover-head">
        <div class="popover-title">
          <Activity class="popover-icon" aria-hidden="true" />
          <span>Preparation</span>
        </div>

        <div class="popover-connection">
          <component
            :is="isConnected ? Wifi : WifiOff"
            class="connection-icon"
            :class="{ 'is-live': isConnected }"
            aria-hidden="true"
          />
          <span>{{ isConnected ? 'Live updates' : 'Polling' }}</span>
        </div>
      </div>

      <div class="popover-progress">
        <div class="progress-row">
          <span class="progress-label">Current step</span>
          <span class="progress-phase">{{ formattedPhase }}</span>
        </div>

        <div class="progress-track" aria-hidden="true">
          <div
            class="progress-fill"
            :class="{ 'is-failed': isFailed }"
            :style="{ width: `${Math.max(5, Math.min(100, progressPercent))}%` }"
          />
        </div>

        <div class="progress-row">
          <span class="progress-label">Progress</span>
          <span class="progress-percent">{{ progressPercent }}%</span>
        </div>
      </div>

      <div class="popover-detail">
        <p class="detail-label">What's happening</p>
        <p>{{ phaseDescription }}</p>
      </div>

      <div class="popover-foot">
        <span class="foot-note">Runs in the background</span>
        <NuxtLink to="/workflows" class="foot-link" @click="isOpen = false">
          <span>Workflow runs</span>
          <ExternalLink class="foot-icon" aria-hidden="true" />
        </NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.research-status {
  position: relative;
  display: inline-flex;
  min-width: 0;
  max-width: 100%;
  text-align: left;
}

.status-trigger {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  min-width: 0;
  max-width: 100%;
  min-height: 2.35rem;
  padding: 0.3rem 0.75rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
  cursor: pointer;
  font-size: 0.76rem;
  font-weight: 650;
}

.status-trigger:hover {
  filter: brightness(0.97);
}

.status-trigger.is-failed {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.status-trigger.is-open {
  border-color: var(--ink-primary);
}

.status-dot-wrap {
  position: relative;
  display: inline-flex;
  width: 0.45rem;
  height: 0.45rem;
  flex: none;
}

.status-dot {
  position: relative;
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 50%;
  background: var(--accent-amber);
}

.status-dot.is-failed { background: var(--accent-coral); }

.status-ping {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background: var(--accent-amber);
  opacity: 0.7;
  animation: status-ping 1.6s ease-out infinite;
}

.status-ping.is-failed { background: var(--accent-coral); }

.status-phase {
  min-width: 0;
  max-width: 9rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 40rem) {
  .status-trigger {
    padding: 0.25rem 0.55rem;
    font-size: 0.72rem;
    gap: 0.32rem;
  }

  .status-phase {
    max-width: 5.5rem;
  }
}

.status-percent {
  padding: 0.08rem 0.4rem;
  border-radius: var(--radius-pill);
  background: rgb(38 38 38 / 8%);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-variant-numeric: tabular-nums;
}

.status-chevron {
  width: 0.8rem;
  height: 0.8rem;
  flex: none;
  opacity: 0.8;
  transition: transform 150ms ease;
}

.status-chevron.is-open { transform: rotate(180deg); }

.status-popover {
  position: absolute;
  right: 0;
  top: calc(100% + 0.5rem);
  z-index: 50;
  width: 22rem;
  max-width: calc(100vw - 2rem);
  padding: 1rem;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-float);
  color: var(--ink-primary);
  text-align: left;
}

.status-popover.align-left {
  left: 0;
  right: auto;
}

.popover-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-bottom: 0.65rem;
  border-bottom: 1px solid var(--border-hairline);
}

.popover-title {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  font-size: 0.84rem;
  font-weight: 700;
}

.popover-icon { width: 0.95rem; height: 0.95rem; color: var(--brand-blue); }

.popover-connection {
  display: flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--ink-muted);
  font-size: 0.72rem;
  font-weight: 600;
}

.connection-icon { width: 0.8rem; height: 0.8rem; }
.connection-icon.is-live { color: var(--accent-green); }

.popover-progress {
  display: grid;
  gap: 0.45rem;
  padding: 0.75rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.progress-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  font-size: 0.8rem;
}

.progress-label { color: var(--ink-muted); }
.progress-phase, .progress-percent { font-weight: 650; color: var(--ink-primary); }
.progress-percent { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }

.progress-track {
  height: 0.45rem;
  border-radius: 9999px;
  background: var(--bg-elevated);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: 9999px;
  background: var(--brand-blue);
}

.progress-fill.is-failed { background: var(--accent-coral); }

.popover-detail {
  padding: 0.7rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.detail-label {
  margin: 0 0 0.25rem;
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.66rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.popover-detail p:last-child {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.82rem;
  line-height: 1.5;
}

.popover-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-top: 0.7rem;
}

.foot-note { color: var(--ink-muted); font-size: 0.74rem; }

.foot-link {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--brand-blue);
  font-size: 0.8rem;
  font-weight: 650;
  text-decoration: none;
}

.foot-link:hover { text-decoration: underline; }
.foot-icon { width: 0.8rem; height: 0.8rem; }

@keyframes status-ping {
  0% { transform: scale(1); opacity: 0.7; }
  75%, 100% { transform: scale(2.6); opacity: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .status-ping { animation: none; }
  .progress-fill, .status-chevron { transition: none; }
}
</style>
