import type { MatchAnalysisResponse } from '../models/interview.model'
import type {
  InterviewQuestionResponse,
  LearningUnitResponse,
  KnowledgeSkillNode,
} from '../models/interview.model'

/**
 * Returns the display label for a knowledge-graph skill node.
 *
 * @param node Skill node.
 * @returns The node's `name`.
 */
export const getSkillNodeLabel = (node: KnowledgeSkillNode): string => {
  return node.name
}

/**
 * Buckets a skill node's candidate status into the three UI categories.
 *
 * @param node Skill node with `candidate_status`.
 * @returns `matched` for verified, `in_progress` while learning, otherwise `gap`.
 */
export const getSkillNodeStatusCategory = (node: KnowledgeSkillNode): 'matched' | 'in_progress' | 'gap' => {
  const status = node.candidate_status
  if (status === 'gap') return 'gap'
  if (status === 'in_progress') return 'in_progress'
  if (status === 'verified') return 'matched'
  return 'gap'
}


/**
 * Groups interview questions by their category.
 *
 * @param questions Questions to group.
 * @returns Map keyed by category; insertion order within each group is preserved.
 */
export const groupQuestionsByCategory = (
  questions: InterviewQuestionResponse[]
): Record<string, InterviewQuestionResponse[]> => {
  const result: Record<string, InterviewQuestionResponse[]> = {}
  for (const q of questions) {
    if (!result[q.category]) {
      result[q.category] = []
    }
    result[q.category].push(q)
  }
  return result
}

export interface QuestionFilterCriteria {
  searchQuery?: string
  difficulty?: string
  category?: string
}

/**
 * Filters questions by category, difficulty, and free-text search.
 *
 * Search is case-insensitive and matches question text, skills tested, trigger,
 * and interviewer intent. Empty/`all` filter values are treated as no filter.
 *
 * @param questions Questions to filter.
 * @param criteria Search and exact-match filters.
 * @returns Matching questions in input order.
 */
export const filterQuestions = (
  questions: InterviewQuestionResponse[],
  criteria: QuestionFilterCriteria
): InterviewQuestionResponse[] => {
  const query = (criteria.searchQuery || '').toLowerCase()
  const diff = criteria.difficulty || 'all'
  const cat = criteria.category || 'all'

  return questions.filter((q) => {
    const matchesCat = cat === 'all' || q.category === cat
    const matchesDiff = diff === 'all' || q.difficulty === diff

    const skills = (q.skills_tested || []).join(' ').toLowerCase()
    const questionText = (q.question || '').toLowerCase()
    const trigger = (q.context_or_trigger || '').toLowerCase()
    const intent = (q.interviewer_intent || '').toLowerCase()

    const matchesQuery =
      !query ||
      questionText.includes(query) ||
      skills.includes(query) ||
      trigger.includes(query) ||
      intent.includes(query)

    return matchesCat && matchesDiff && matchesQuery
  })
}

/**
 * Aggregates learning-unit completion and duration.
 *
 * Completion counts units where either `completed` or `is_completed` is set;
 * percentage is rounded to the nearest whole number and is 0 for empty input.
 *
 * @param units Learning units for the plan.
 * @returns Counts, integer completion percentage, and total estimated minutes.
 */
export const calculateLearningProgress = (
  units: LearningUnitResponse[]
): {
  completedCount: number
  totalCount: number
  percentage: number
  totalMinutes: number
} => {
  if (units.length === 0) {
    return { completedCount: 0, totalCount: 0, percentage: 0, totalMinutes: 0 }
  }
  const completedCount = units.filter((u) => u.completed || u.is_completed).length
  const totalCount = units.length
  const totalMinutes = units.reduce((acc, u) => acc + (u.estimated_minutes || 0), 0)

  return {
    completedCount,
    totalCount,
    percentage: Math.round((completedCount / totalCount) * 100),
    totalMinutes,
  }
}

export interface RoleFitLedgerRow {
  id: string
  label: string
  state: 'supported' | 'gap'
  requirement: string
  candidateEvidence: string | null
  assessment: string | null
}

/**
 * Flattens a match analysis into ledger rows for the role-fit table.
 *
 * Strengths become `supported` rows (evidence quote populated, assessment null);
 * gaps become `gap` rows (no candidate evidence, assessment = recommended focus).
 * Row ids are positional (`match-N` / `gap-N`).
 *
 * @param match Match analysis containing strengths and gaps.
 * @returns Supported rows followed by gap rows.
 */
export const buildRoleFitLedgerRows = (match: MatchAnalysisResponse): RoleFitLedgerRow[] => [
  ...match.strengths.map((item, index) => ({
    id: `match-${index}`,
    label: item.skill,
    state: 'supported' as const,
    requirement: item.relevance,
    candidateEvidence: item.evidence_quote,
    assessment: null,
  })),
  ...match.gaps.map((item, index) => ({
    id: `gap-${index}`,
    label: item.skill,
    state: 'gap' as const,
    requirement: item.requirement_quote,
    candidateEvidence: null,
    assessment: item.recommended_focus,
  })),
]
