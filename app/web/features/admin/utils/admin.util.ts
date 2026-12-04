import type { AdminPipelineLog, AdminPipelinePhaseStep, StepState } from '../models/admin.model'
import type { PipelinePhase, WorkspaceStatus } from '~/models/common.model'

export const DEFAULT_PIPELINE_STEPS: AdminPipelinePhaseStep[] = [
  { id: 'preparing_input', name: 'Preparing Input', description: 'Validating payload and extracting files' },
  { id: 'analyzing_resume', name: 'Analyzing Resume', description: 'Parsing candidate experience and claims' },
  { id: 'reading_job_description', name: 'Reading JD', description: 'Extracting role expectations' },
  { id: 'researching_company', name: 'Researching Company', description: 'Gathering company architecture and data' },
  { id: 'researching_engineering_environment', name: 'Engineering Env', description: 'Analyzing tech stack and practices' },
  { id: 'extracting_role_requirements', name: 'Role Requirements', description: 'Mapping core competencies' },
  { id: 'mapping_resume_evidence', name: 'Mapping Evidence', description: 'Aligning candidate proof points' },
  { id: 'constructing_knowledge_graph', name: 'Knowledge Graph', description: 'Building semantic skill graph' },
  { id: 'building_learning_plan', name: 'Learning Plan', description: 'Generating structured modules' },
  { id: 'generating_lessons', name: 'Generating Lessons', description: 'Synthesizing technical lessons' },
  { id: 'building_interview_question_book', name: 'Question Book', description: 'Creating targeted question bank' },
  { id: 'final_validation', name: 'Final Validation', description: 'Verifying evidence consistency' },
]

/**
 * Maps a workspace/pipeline status to its Tailwind/CSS-variable badge classes.
 *
 * @param status Pipeline status; unknown values fall back to the pending style.
 * @returns Space-separated background, text, and border utility classes.
 */
export const getPipelineStatusStyle = (status: WorkspaceStatus | string): string => {
  switch (status) {
    case 'ready':
      return 'bg-[var(--accent-teal-dim)] text-[var(--accent-teal)] border-[var(--accent-teal-border)]'
    case 'processing':
      return 'bg-[var(--accent-blue-dim)] text-[var(--accent-blue)] border-[var(--accent-blue-border)]'
    case 'failed':
      return 'bg-[var(--accent-coral-dim)] text-[var(--accent-coral)] border-[var(--accent-coral-border)]'
    case 'pending':
    default:
      return 'bg-[var(--bg-panel)] text-[var(--ink-muted)] border-[var(--border-hairline)]'
  }
}

/**
 * Maps a log level to its badge styling.
 *
 * @param level Log level string (case-insensitive); unknown values use the debug style.
 * @returns Space-separated background, text, and border utility classes.
 */
export const getLogLevelBadgeStyle = (level: string): string => {
  switch (level?.toLowerCase()) {
    case 'error':
      return 'bg-[var(--accent-coral-dim)] text-[var(--accent-coral)] border-[var(--accent-coral-border)]'
    case 'warn':
      return 'bg-[var(--accent-amber-dim)] text-[var(--accent-amber)] border-[var(--accent-amber-border)]'
    case 'info':
      return 'bg-[var(--accent-blue-dim)] text-[var(--accent-blue)] border-[var(--accent-blue-border)]'
    case 'debug':
    default:
      return 'bg-[var(--bg-chrome)] text-[var(--ink-muted)] border-[var(--border-hairline)]'
  }
}

/**
 * Derives a step's display state from the pipeline's current phase.
 *
 * A `ready` workspace marks every step completed. Otherwise steps before the
 * current phase are completed, the current phase is active (or failed), and
 * later steps are pending. Unknown ids return `pending`.
 *
 * @param stepId Step id to classify.
 * @param currentPhase Id of the phase currently executing (or last reached).
 * @param status Overall workspace status.
 * @param steps Ordered pipeline steps used to compare positions.
 * @returns Visual step state.
 */
export const calculateStepState = (
  stepId: string,
  currentPhase: PipelinePhase | string,
  status: WorkspaceStatus | string,
  steps: AdminPipelinePhaseStep[] = DEFAULT_PIPELINE_STEPS
): StepState => {
  if (status === 'ready') return 'completed'
  if (status === 'failed' && currentPhase === stepId) return 'failed'

  const currentIndex = steps.findIndex((s) => s.id === currentPhase)
  const stepIndex = steps.findIndex((s) => s.id === stepId)

  if (stepIndex < 0 || currentIndex < 0) return 'pending'
  if (stepIndex < currentIndex) return 'completed'
  if (stepIndex === currentIndex) return status === 'failed' ? 'failed' : 'active'
  return 'pending'
}

/**
 * Filters logs by free-text query and level.
 *
 * The query matches message or step case-insensitively; an empty query or
 * `all` level filter disables that criterion.
 *
 * @param logs Logs to filter.
 * @param query Case-insensitive substring matched against message and step.
 * @param levelFilter Exact log level, or empty/`all` to keep every level.
 * @returns Logs satisfying both criteria, preserving input order.
 */
export const filterPipelineLogs = (
  logs: AdminPipelineLog[],
  query: string,
  levelFilter: string
): AdminPipelineLog[] => {
  return logs.filter((log) => {
    const matchesLevel = !levelFilter || levelFilter === 'all' || log.level.toLowerCase() === levelFilter.toLowerCase()
    const matchesQuery =
      !query ||
      log.message.toLowerCase().includes(query.toLowerCase()) ||
      log.step.toLowerCase().includes(query.toLowerCase())
    return matchesLevel && matchesQuery
  })
}

/**
 * Renders a compact display timestamp, dropping the date and `Z` for ISO UTC
 * values; non-ISO strings are returned unchanged.
 *
 * @param iso Timestamp string from a log entry.
 * @returns `HH:MM:SS.sss` for `...T...Z` inputs, otherwise the original string.
 */
export const formatLogTimestamp = (iso: string): string => {
  if (iso.includes('T') && iso.endsWith('Z')) {
    const timePart = iso.split('T')[1]
    return timePart ? timePart.replace('Z', '') : iso
  }
  return iso
}

/**
 * Serializes logs as newline-delimited plain text for download/copy.
 *
 * @param logs Logs to render in their current order.
 * @param workspaceId Optional workspace id prepended as a header block.
 * @returns Header (when provided) followed by `[timestamp] [LEVEL] [step]: message` lines.
 */
export const formatLogsForExport = (logs: AdminPipelineLog[], workspaceId?: string): string => {
  const header = workspaceId ? `Workspace ID: ${workspaceId}\n-----------------------------------\n` : ''
  const body = logs
    .map((l) => `[${l.timestamp}] [${l.level.toUpperCase()}] [${l.step}]: ${l.message}`)
    .join('\n')
  return header + body
}

/**
 * Maps a step state to the card's container styling.
 *
 * @param state Visual step state.
 * @returns Space-separated border, background, and ring utility classes.
 */
export const getStepCardStyle = (state: StepState): string => {
  switch (state) {
    case 'completed':
      return 'border-[var(--accent-teal-border)] bg-[var(--accent-teal-dim)]'
    case 'active':
      return 'border-[var(--accent-blue-border)] bg-[var(--accent-blue-dim)] ring-1 ring-[var(--accent-blue-border)]'
    case 'failed':
      return 'border-[var(--accent-coral-border)] bg-[var(--accent-coral-dim)]'
    case 'pending':
    default:
      return 'border-[var(--border-hairline)] opacity-60'
  }
}
