import type {
  CreateWorkspaceRequest as ContractCreateWorkspaceRequest,
  Schemas,
} from '@mensetsu/contracts'
import type {
  WorkspaceStatus,
  PipelinePhase,
  SeniorityLevel,
} from '~/models/common.model'

export type { WorkspaceStatus, PipelinePhase, SeniorityLevel }
export type CreateWorkspaceRequest = ContractCreateWorkspaceRequest
export type CreateResumeUploadRequestDto = Schemas['CreateResumeUploadRequestDto']
export type CreateResumeUploadResponseDto = Schemas['CreateResumeUploadResponseDto']
export type CompleteResumeUploadResponseDto = Schemas['CompleteResumeUploadResponseDto']

export type ResumeUploadItemDto = Schemas['ResumeUploadItemDto']
export type ResumeUploadPageResponseDto = Schemas['ResumeUploadPageResponseDto']
export type UserProfileResponseDto = Schemas['UserProfileResponseDto']
export type UpdateCandidateProfileRequestDto = Schemas['UpdateCandidateProfileRequestDto']
export type CandidateProfileDto = Schemas['CandidateProfileDto']
export type ApplicationSite = Schemas['ApplicationSite']
export type ApplicationStatus = Schemas['ApplicationStatus']
export type PreparedFieldsDto = Schemas['PreparedFieldsDto']
export type JobApplicationResponseDto = Schemas['JobApplicationResponseDto']
export type JobApplicationPageResponseDto = Schemas['JobApplicationPageResponseDto']
export type ReconcileApplicationRequestDto = Schemas['ReconcileApplicationRequestDto']

export type WorkspaceResponse = Schemas['WorkspaceResponseDto']
export type WorkspacePageResponse = Schemas['WorkspacePageResponseDto']
export type WorkspaceStatsDto = Schemas['WorkspaceStatsDto']
export type LearningStatsDto = Schemas['LearningStatsDto']
export type QuestionStatsDto = Schemas['QuestionStatsDto']

export interface StrengthEvidence {
  skill: string
  evidence_quote: string
  relevance: string
}

export interface GapEvidence {
  skill: string
  requirement_quote: string
  importance: 'required' | 'preferred' | 'optional'
  recommended_focus: string
}

export interface WordingImprovement {
  original_text: string
  suggested_revision: string
  rationale: string
  original_bullet?: string
  improved_bullet?: string
}

export interface MatchAnalysisResponse {
  workspace_id: string
  overall_match_ratio: number
  strengths: StrengthEvidence[]
  gaps: GapEvidence[]
  risks: string[]
  wording_improvements: WordingImprovement[]
}

export type SourceCitationResponseDto = Schemas['SourceCitationResponseDto']
export type SourcePageResponseDto = Schemas['SourcePageResponseDto']
export type ClaimResponseDto = Schemas['ClaimResponseDto']
export type ClaimPageResponseDto = Schemas['ClaimPageResponseDto']
export type CompanyDossierResponseDto = Schemas['CompanyDossierResponseDto']
export interface LessonChapter {
  id?: string
  session_id?: string
  title: string
  timestamp?: string
  estimated_minutes?: number
  focus_area?: string
  summary?: string
  content?: string
  content_markdown?: string
}

export interface VisualDiagram {
  diagram_type: 'dependency_graph' | 'architecture_diagram' | 'data_flow' | 'comparison_matrix'
  caption: string
  data: Record<string, unknown>
}

export interface VideoResource {
  video_id?: string
  title: string
  url: string
  channel?: string
  duration?: string
}

export interface LearningUnitResponse {
  id: string
  workspace_id: string
  skill?: string
  title: string
  summary?: string
  lesson_notes?: string | null
  depth_tier?: string | null
  video_url?: string | null
  video_title?: string | null
  video_resources?: VideoResource[] | null
  deepened_at?: string | null
  order_index?: number
  prerequisites: string[]
  estimated_minutes: number
  core_concepts?: string[]
  deep_dive_markdown?: string
  content_markdown?: string
  chapters?: LessonChapter[]
  visual_diagram?: VisualDiagram
  is_completed?: boolean
  completed?: boolean
  created_at?: string
}
export type LearningUnitPageResponseDto = Schemas['LearningUnitPageResponseDto']

export type QuestionCategory =
  | 'resume_deep_dive'
  | 'project_deep_dive'
  | 'technical_fundamentals'
  | 'target_stack'
  | 'system_design'
  | 'debugging'
  | 'behavioral'

export type QuestionDifficulty = 'easy' | 'medium' | 'hard'

export interface InterviewQuestionResponse {
  id: string
  workspace_id: string
  category: QuestionCategory
  difficulty: QuestionDifficulty
  question: string
  context_or_trigger?: string
  skills_tested?: string[]
  interviewer_intent?: string
  answer_outline?: string | string[]
  strong_answer_rubric?: string[]
  common_weaknesses?: string[]
  common_pitfalls?: string[]
  evaluation_rubric?: string[]
  follow_up_questions?: string[]
  source_citation_id?: string
  created_at?: string
}
export type InterviewQuestionPageResponseDto = Schemas['InterviewQuestionPageResponseDto']

export type KnowledgeSkillNode = Schemas['KnowledgeSkillNode'] & {
  description?: string | null
  created_at?: string | null
  updated_at?: string | null
}
export type KnowledgeEdge = Schemas['KnowledgeEdge']
export type KnowledgeGraphPageResponseDto = Schemas['KnowledgeGraphPageResponseDto']
export type KnowledgeGraphResponse = Pick<
  KnowledgeGraphPageResponseDto,
  'nodes' | 'edges'
>

export interface RoleRequirement {
  category: string
  description: string
  is_mandatory: boolean
}

export interface WorkspaceRoleResponse {
  workspace_id: string
  title: string
  seniority: SeniorityLevel
  responsibilities: string[]
  requirements: RoleRequirement[]
}

export interface ProgressEventPayload {
  workspace_id: string
  phase: PipelinePhase
  progress_percent: number
  message?: string
}

export interface ToggleLessonResponse {
  lesson_id: string
  completed?: boolean
  is_completed?: boolean
}
