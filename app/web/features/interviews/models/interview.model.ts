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

export type StrengthEvidence = Schemas['StrengthEvidence']

export type GapEvidence = Schemas['GapEvidence'] & {
  importance: 'required' | 'preferred' | 'optional'
}

export type WordingImprovement = Schemas['WordingImprovement'] & {
  original_bullet?: string
  improved_bullet?: string
}

export type MatchAnalysisResponse = Omit<Schemas['MatchAnalysis'], 'gaps' | 'wording_improvements'> & {
  gaps: GapEvidence[]
  wording_improvements: WordingImprovement[]
}

export type SourceCitationResponseDto = Schemas['SourceCitationResponseDto']
export type SourcePageResponseDto = Schemas['SourcePageResponseDto']
export type ClaimResponseDto = Schemas['ClaimResponseDto']
export type ClaimPageResponseDto = Schemas['ClaimPageResponseDto']
export type CompanyDossierResponseDto = Schemas['CompanyDossierResponseDto']
export type LessonChapter = Omit<
  Schemas['LessonChapter'],
  'timestamp' | 'title' | 'id' | 'session_id'
> & {
  id?: string
  session_id?: string
  title: string
  timestamp?: string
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

export type LearningUnitResponse = Omit<
  Schemas['LearningUnit'],
  'video_resources' | 'diagram' | 'chapters'
> & {
  video_resources?: VideoResource[] | null
  chapters?: LessonChapter[] | null
  visual_diagram?: VisualDiagram
  order_index?: number
  core_concepts?: string[]
  deep_dive_markdown?: string
  is_completed?: boolean
}
export type LearningUnitPageResponseDto = Schemas['LearningUnitPageResponseDto']

export type QuestionCategory = Schemas['QuestionCategory']
export type QuestionDifficulty = Schemas['QuestionDifficulty']

export type InterviewQuestionResponse = Omit<Schemas['InterviewQuestion'], 'answer_outline'> & {
  answer_outline?: string | string[]
  context_or_trigger?: string
  common_pitfalls?: string[]
  evaluation_rubric?: string[]
  source_citation_id?: string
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
