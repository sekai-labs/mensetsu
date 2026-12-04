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
}

const props = withDefaults(defineProps<Props>(), {
  status: 'pending',
  currentPhase: 'preparing_input',
  progressPercent: 0,
  isConnected: false,
  message: '',
  workspaceId: '',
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
  display: inline-block;
  text-align: left;
}

.status-trigger {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2rem;
  padding: 0.25rem 0.55rem;
  border-radius: 3px;
  border: 1px solid var(--accent-amber-border, rgba(251, 191, 36, 0.4));
  background: var(--accent-amber-dim, rgba(245, 158, 11, 0.12));
  color: var(--accent-amber, #fbbf24);
  cursor: pointer;
  font: 600 0.65rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.status-trigger:hover {
  background: rgba(245, 158, 11, 0.2);
}

.status-trigger.is-failed {
  border-color: var(--accent-coral-border, rgba(248, 113, 113, 0.42));
  background: var(--accent-coral-dim, rgba(239, 68, 68, 0.13));
  color: var(--accent-coral, #f87171);
}

.status-trigger.is-open {
  border-color: var(--ink-primary, #e6edf3);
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
  background: var(--accent-amber, #fbbf24);
}

.status-dot.is-failed {
  background: var(--accent-coral, #f87171);
}

.status-ping {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background: var(--accent-amber, #fbbf24);
  opacity: 0.7;
  animation: status-ping 1.6s ease-out infinite;
}

.status-ping.is-failed {
  background: var(--accent-coral, #f87171);
}

.status-phase {
  max-width: 9rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-percent {
  padding: 0.06rem 0.25rem;
  border-radius: 2px;
  background: rgb(15 23 42 / 0.07);
  font-size: 0.6rem;
  font-variant-numeric: tabular-nums;
}

.status-chevron {
  width: 0.75rem;
  height: 0.75rem;
  flex: none;
  opacity: 0.8;
  transition: transform 150ms ease;
}

.status-chevron.is-open {
  transform: rotate(180deg);
}

.status-popover {
  position: absolute;
  right: 0;
  top: calc(100% + 0.4rem);
  z-index: 50;
  width: 21rem;
  max-width: calc(100vw - 2rem);
  padding: 0.85rem;
  border-radius: 3px;
  background: var(--bg-panel, #14171c);
  border: 1px solid var(--border-strong, #363e4d);
  box-shadow: 0 16px 36px rgb(15 23 42 / 0.14);
  color: var(--ink-primary, #e6edf3);
  text-align: left;
}

.popover-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.popover-title {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  font: 600 0.68rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.popover-icon {
  width: 0.9rem;
  height: 0.9rem;
  color: var(--accent-teal, #2dd4bf);
}

.popover-connection {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  color: var(--ink-muted, #8b949e);
  font: 500 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace;
}

.connection-icon {
  width: 0.75rem;
  height: 0.75rem;
}

.connection-icon.is-live {
  color: var(--accent-teal, #2dd4bf);
}

.popover-progress {
  display: grid;
  gap: 0.4rem;
  padding: 0.65rem 0;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.progress-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  font-size: 0.74rem;
}

.progress-label {
  color: var(--ink-muted, #8b949e);
}

.progress-phase,
.progress-percent {
  font-weight: 600;
  color: var(--ink-primary, #e6edf3);
}

.progress-percent {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.progress-track {
  height: 0.35rem;
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: var(--accent-teal, #2dd4bf);
}

.progress-fill.is-failed {
  background: var(--accent-coral, #f87171);
}

.popover-detail {
  padding: 0.6rem 0;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.detail-label {
  margin: 0 0 0.2rem;
  color: var(--ink-muted, #8b949e);
  font: 600 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.popover-detail p:last-child {
  margin: 0;
  color: var(--ink-secondary, #b1bac4);
  font-size: 0.74rem;
  line-height: 1.5;
}

.popover-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-top: 0.6rem;
}

.foot-note {
  color: var(--ink-muted, #8b949e);
  font: 500 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace;
}

.foot-link {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--accent-teal, #2dd4bf);
  font-size: 0.72rem;
  font-weight: 600;
  text-decoration: none;
}

.foot-link:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.foot-icon {
  width: 0.75rem;
  height: 0.75rem;
}

@keyframes status-ping {
  0% { transform: scale(1); opacity: 0.7; }
  75%, 100% { transform: scale(2.6); opacity: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .status-ping { animation: none; }
  .progress-fill,
  .status-chevron { transition: none; }
}
</style>
