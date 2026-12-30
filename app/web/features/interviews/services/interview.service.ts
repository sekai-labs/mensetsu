import { ApiError, useApiClient } from '~/services/api.client'
import type {
  WorkspaceResponse,
  WorkspacePageResponse,
  WorkspaceStatsDto,
  LearningStatsDto,
  QuestionStatsDto,
  CreateWorkspaceRequest,
  CreateResumeUploadRequestDto,
  CreateResumeUploadResponseDto,
  CompleteResumeUploadResponseDto,
  ResumeUploadItemDto,
  ResumeUploadPageResponseDto,
  UserProfileResponseDto,
  CandidateProfileDto,
  UpdateCandidateProfileRequestDto,
  JobApplicationResponseDto,
  JobApplicationPageResponseDto,
  MatchAnalysisResponse,
  CompanyDossierResponseDto,
  SourceCitationResponseDto,
  SourcePageResponseDto,
  ClaimPageResponseDto,
  LearningUnitResponse,
  LearningUnitPageResponseDto,
  VideoResource,
  InterviewQuestionResponse,
  InterviewQuestionPageResponseDto,
  KnowledgeGraphResponse,
  KnowledgeGraphPageResponseDto,
  WorkspaceRoleResponse,
  ToggleLessonResponse,
} from '../models/interview.model'

type LearningUnitWire = Omit<LearningUnitResponse, 'video_resources'> & {
  video_resources?: unknown[] | null
}

const normalizeVideoResources = (raw: unknown): VideoResource[] | null => {
  if (!Array.isArray(raw)) return null
  return raw.flatMap((entry) => {
    if (!entry || typeof entry !== 'object') return []
    if (!('title' in entry) || typeof entry.title !== 'string') return []
    if (!('url' in entry) || typeof entry.url !== 'string') return []
    const resource: VideoResource = { title: entry.title, url: entry.url }
    if ('video_id' in entry && typeof entry.video_id === 'string') resource.video_id = entry.video_id
    if ('channel' in entry && typeof entry.channel === 'string') resource.channel = entry.channel
    if ('duration' in entry && typeof entry.duration === 'string') resource.duration = entry.duration
    return [resource]
  })
}

/**
 * Composable exposing workspace/interview backend API calls.
 *
 * All ids are normalized (schema prefixes and backticks stripped) before being
 * URL-encoded. Paged endpoints are exposed either as single pages or as
 * cursor-draining helpers.
 *
 * @returns Service methods for workspaces, resumes, profiles, and applications.
 */
export const useInterviewService = () => {
  const { request } = useApiClient()

  /**
   * Normalizes a workspace id for API paths by removing a leading
   * `workspace:` prefix and stray backticks.
   *
   * @param id Raw workspace identifier.
   * @returns Clean id (not URL-encoded).
   */
  const cleanWorkspaceId = (id: string): string => {
    return id.replace(/^workspace:/, '').replace(/`/g, '')
  }

  /**
   * Creates a new interview workspace.
   *
   * @param payload Workspace creation fields (role, company, objective, etc.).
   * @returns The created workspace.
   * @throws ApiError when validation or authorization fails.
   */
  const createWorkspace = async (payload: CreateWorkspaceRequest): Promise<WorkspaceResponse> => {
    return await request<WorkspaceResponse>('/api/v1/workspaces', {
      method: 'POST',
      body: payload,
    })
  }
  /**
   * Requests a signed upload target for a resume file.
   *
   * @param payload Upload metadata (filename, content type, size).
   * @returns Upload id plus the signed URL to PUT the file to.
   * @throws ApiError when the request is rejected.
   */
  const createResumeUpload = async (
    payload: CreateResumeUploadRequestDto
  ): Promise<CreateResumeUploadResponseDto> => {
    return await request<CreateResumeUploadResponseDto>('/api/v1/resume-uploads', {
      method: 'POST',
      body: payload,
    })
  }

  /**
   * Finalizes a resume upload after the file has been stored, triggering parsing.
   *
   * @param uploadId Resume upload id (`resume_upload:` prefix tolerated).
   * @returns Completion result (workspace linkage and processing status).
   * @throws ApiError when the upload is missing or not yet stored.
   */
  const completeResumeUpload = async (
    uploadId: string
  ): Promise<CompleteResumeUploadResponseDto> => {
    const cleanUploadId = uploadId.replace(/^resume_upload:/, '').replace(/`/g, '')
    return await request<CompleteResumeUploadResponseDto>(
      `/api/v1/resume-uploads/${encodeURIComponent(cleanUploadId)}/complete`,
      {
        method: 'POST',
      }
    )
  }
  /**
   * PUTs the raw file to a pre-signed storage URL.
   *
   * Used for direct-to-storage uploads, so it bypasses the API client: sends
   * `Content-Type: application/pdf`, omits credentials, and refuses redirects.
   *
   * @param uploadUrl Pre-signed PUT URL.
   * @param file PDF file/blob to upload.
   * @throws Error when storage responds with a non-2xx status.
   */
  const uploadResumeFileToSignedUrl = async (
    uploadUrl: string,
    file: File | Blob
  ): Promise<void> => {
    const res = await fetch(uploadUrl, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/pdf',
      },
      body: file,
      credentials: 'omit',
      redirect: 'error',
    })
    if (!res.ok) {
      throw new Error(`Direct storage upload failed with status ${res.status}`)
    }
  }
  /**
   * Lists one page of workspaces with optional search and status filters.
   *
   * @param query Pagination and filter options; `q` is trimmed, blank values ignored.
   * @returns A page of workspace summaries plus a next cursor.
   * @throws ApiError when the request fails.
   */
  const listWorkspacesPage = async (
    query: {
      limit?: number
      cursor?: string
      q?: string
      status?: WorkspaceResponse['status']
    } = {}
  ): Promise<WorkspacePageResponse> => {
    const params = new URLSearchParams()
    if (query.limit !== undefined) params.set('limit', String(query.limit))
    if (query.cursor) params.set('cursor', query.cursor)
    if (query.q?.trim()) params.set('q', query.q.trim())
    if (query.status) params.set('status', query.status)
    const queryString = params.toString()
    return await request<WorkspacePageResponse>(
      `/api/v1/workspaces${queryString ? `?${queryString}` : ''}`
    )
  }
  /**
   * Fetches aggregate workspace statistics for the current user.
   *
   * @returns Workspace counts/aggregates from `/workspaces/stats`.
   */
  const getWorkspaceStats = async (): Promise<WorkspaceStatsDto> =>
    await request<WorkspaceStatsDto>('/api/v1/workspaces/stats')

  /**
   * Fetches a single workspace by id.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Workspace detail.
   * @throws ApiError (404 when missing/not owned).
   */
  const getWorkspace = async (id: string): Promise<WorkspaceResponse> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<WorkspaceResponse>(`/api/v1/workspaces/${encodeURIComponent(cleanId)}`)
  }

  /**
   * Replaces a workspace's current objective and re-plans the pipeline.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param prompt New objective text.
   * @returns Updated workspace id, objective, and pipeline status.
   * @throws ApiError when the workspace cannot be updated.
   */
  const updateWorkspaceObjective = async (
    id: string,
    prompt: string
  ): Promise<{ workspace_id: string; current_objective: string; status: string }> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<{ workspace_id: string; current_objective: string; status: string }>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/objective`,
      {
        method: 'PATCH',
        body: { prompt },
      }
    )
  }

  /**
   * Fetches the parsed role definition for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Role requirements/expectations.
   * @throws ApiError when the role is unavailable.
   */
  const getWorkspaceRole = async (id: string): Promise<WorkspaceRoleResponse> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<WorkspaceRoleResponse>(`/api/v1/workspaces/${encodeURIComponent(cleanId)}/role`)
  }

  /**
   * Fetches the candidate-to-role match analysis for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Strengths/gaps match analysis.
   * @throws ApiError when the analysis is unavailable.
   */
  const getWorkspaceMatch = async (id: string): Promise<MatchAnalysisResponse> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<MatchAnalysisResponse>(`/api/v1/workspaces/${encodeURIComponent(cleanId)}/match`)
  }

  /**
   * Fetches the company research dossier for a workspace.
   *
   * A 404 is treated as "not researched yet" and returns null; other failures
   * are rethrown unchanged.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Company dossier, or null when none exists.
   * @throws ApiError for non-404 failures.
   */
  const getWorkspaceCompany = async (id: string): Promise<CompanyDossierResponseDto | null> => {
    const cleanId = cleanWorkspaceId(id)
    try {
      return await request<CompanyDossierResponseDto>(
        `/api/v1/workspaces/${encodeURIComponent(cleanId)}/company`
      )
    } catch (error) {
      if (error instanceof ApiError && error.statusCode === 404) return null
      throw error
    }
  }

  /**
   * Lists one page of research sources for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param query Pagination and search options passed through as query params.
   * @returns A page of source citations.
   * @throws ApiError when the request fails.
   */
  const getWorkspaceSources = async (
    id: string,
    query: { limit?: number; cursor?: string; q?: string } = {}
  ): Promise<SourcePageResponseDto> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<SourcePageResponseDto>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/sources`,
      { query }
    )
  }

  /**
   * Fetches a single source citation within a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param sourceId Source id (`source:` prefix tolerated).
   * @returns Source citation detail.
   * @throws ApiError when the source is missing.
   */
  const getWorkspaceSource = async (
    id: string,
    sourceId: string
  ): Promise<SourceCitationResponseDto> => {
    const cleanId = cleanWorkspaceId(id)
    const cleanSourceId = sourceId.replace(/^source:/, '').replace(/`/g, '')
    return await request<SourceCitationResponseDto>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/sources/${encodeURIComponent(cleanSourceId)}`
    )
  }

  /**
   * Lists one page of extracted claims for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param query Pagination and search options passed through as query params.
   * @returns A page of claims.
   * @throws ApiError when the request fails.
   */
  const getWorkspaceClaims = async (
    id: string,
    query: { limit?: number; cursor?: string; q?: string } = {}
  ): Promise<ClaimPageResponseDto> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<ClaimPageResponseDto>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/claims`,
      { query }
    )
  }

  /**
   * Fetches the full knowledge graph for a workspace, draining both cursor
   * streams.
   *
   * Nodes and edges are paged independently (100 per request) via
   * `nodes_cursor`/`edges_cursor` until both `*_done` flags report completion.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns All graph nodes and edges concatenated.
   * @throws ApiError when any page fails.
   */
  const getWorkspaceKnowledge = async (id: string): Promise<KnowledgeGraphResponse> => {
    const cleanId = cleanWorkspaceId(id)
    const path = `/api/v1/workspaces/${encodeURIComponent(cleanId)}/knowledge`
    const nodes: KnowledgeGraphResponse['nodes'] = []
    const edges: KnowledgeGraphResponse['edges'] = []
    let nodesCursor: string | undefined
    let edgesCursor: string | undefined
    let nodesDone = false
    let edgesDone = false

    while (!nodesDone || !edgesDone) {
      const page: KnowledgeGraphPageResponseDto = await request<KnowledgeGraphPageResponseDto>(path, {
        query: {
          limit: 100,
          nodes_done: nodesDone,
          edges_done: edgesDone,
          ...(nodesCursor ? { nodes_cursor: nodesCursor } : {}),
          ...(edgesCursor ? { edges_cursor: edgesCursor } : {}),
        },
      })
      nodes.push(...page.nodes)
      edges.push(...page.edges)
      nodesCursor = page.next_nodes_cursor ?? undefined
      edgesCursor = page.next_edges_cursor ?? undefined
      nodesDone = page.nodes_done
      edgesDone = page.edges_done
    }

    return { nodes, edges }
  }

  /**
   * Fetches all learning units for a workspace, draining the cursor.
   *
   * Each chapter's optional fields are normalized from `null` to `undefined`
   * so consumers can distinguish absence from an explicit null.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns All learning units in server order.
   * @throws ApiError when any page fails.
   */
  const getWorkspaceLearning = async (id: string): Promise<LearningUnitResponse[]> => {
    const cleanId = cleanWorkspaceId(id)
    const path = `/api/v1/workspaces/${encodeURIComponent(cleanId)}/learning`
    const items: LearningUnitResponse[] = []
    let cursor: string | undefined
    do {
      const page = await request<LearningUnitPageResponseDto>(path, {
        query: { limit: 100, ...(cursor ? { cursor } : {}) },
      })
      items.push(
        ...page.items.map((item) => ({
          ...item,
          video_resources: normalizeVideoResources(item.video_resources),
          chapters: item.chapters?.map((chapter) => ({
            ...chapter,
            id: chapter.id ?? undefined,
            session_id: chapter.session_id ?? undefined,
            focus_area: chapter.focus_area ?? undefined,
            summary: chapter.summary ?? undefined,
            content: chapter.content ?? undefined,
          })),
        }))
      )
      cursor = page.next_cursor ?? undefined
    } while (cursor)
    return items
  }
  /**
   * Fetches aggregate learning statistics for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Learning counts/progress summary.
   * @throws ApiError when the request fails.
   */
  const getWorkspaceLearningStats = async (id: string): Promise<LearningStatsDto> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<LearningStatsDto>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/learning/stats`
    )
  }

  /**
   * Fetches one learning unit/lesson within a workspace.
   *
   * @param workspaceId Workspace id (`workspace:` prefix tolerated).
   * @param lessonId Learning-unit id (`learning_unit:` prefix tolerated).
   * @returns Full lesson content.
   * @throws ApiError when the lesson is missing.
   */
  const getWorkspaceLearningUnit = async (
    workspaceId: string,
    lessonId: string
  ): Promise<LearningUnitResponse> => {
    const cleanWsId = cleanWorkspaceId(workspaceId)
    const cleanLessonId = lessonId.replace(/^learning_unit:/, '').replace(/`/g, '')
    const lesson = await request<LearningUnitWire>(
      `/api/v1/workspaces/${encodeURIComponent(cleanWsId)}/learning/${encodeURIComponent(cleanLessonId)}`
    )
    return { ...lesson, video_resources: normalizeVideoResources(lesson.video_resources) }
  }

  /**
   * Toggles the completed flag of a learning unit.
   *
   * @param workspaceId Workspace id (`workspace:` prefix tolerated).
   * @param lessonId Learning-unit id (`learning_unit:` prefix tolerated).
   * @returns Updated toggle state.
   * @throws ApiError when the lesson is missing or not togglable.
   */
  const toggleLearningUnitCompleted = async (
    workspaceId: string,
    lessonId: string
  ): Promise<ToggleLessonResponse> => {
    const cleanWsId = cleanWorkspaceId(workspaceId)
    const cleanLid = lessonId.replace(/^learning_unit:/, '').replace(/`/g, '')
    return await request<ToggleLessonResponse>(
      `/api/v1/workspaces/${encodeURIComponent(cleanWsId)}/learning/${encodeURIComponent(cleanLid)}/toggle`,
      {
        method: 'PUT',
      }
    )
  }

  /**
   * Fetches all interview questions for a workspace, draining the cursor.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns All questions in server order.
   * @throws ApiError when any page fails.
   */
  const getWorkspaceQuestions = async (id: string): Promise<InterviewQuestionResponse[]> => {
    const cleanId = cleanWorkspaceId(id)
    const path = `/api/v1/workspaces/${encodeURIComponent(cleanId)}/questions`
    const items: InterviewQuestionResponse[] = []
    let cursor: string | undefined
    do {
      const page = await request<InterviewQuestionPageResponseDto>(path, {
        query: { limit: 100, ...(cursor ? { cursor } : {}) },
      })
      items.push(...page.items)
      cursor = page.next_cursor ?? undefined
    } while (cursor)
    return items
  }
  /**
   * Fetches aggregate question statistics for a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @returns Question counts/summary.
   * @throws ApiError when the request fails.
   */
  const getWorkspaceQuestionStats = async (id: string): Promise<QuestionStatsDto> => {
    const cleanId = cleanWorkspaceId(id)
    return await request<QuestionStatsDto>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/questions/stats`
    )
  }

  /**
   * Fetches a single interview question within a workspace.
   *
   * @param workspaceId Workspace id (`workspace:` prefix tolerated).
   * @param questionId Question id (`interview_question:` prefix tolerated).
   * @returns Question detail.
   * @throws ApiError when the question is missing.
   */
  const getWorkspaceQuestion = async (
    workspaceId: string,
    questionId: string
  ): Promise<InterviewQuestionResponse> => {
    const cleanWsId = cleanWorkspaceId(workspaceId)
    const cleanQuestionId = questionId.replace(/^interview_question:/, '').replace(/`/g, '')
    return await request<InterviewQuestionResponse>(
      `/api/v1/workspaces/${encodeURIComponent(cleanWsId)}/questions/${encodeURIComponent(cleanQuestionId)}`
    )
  }

  /**
   * Asks a knowledge-base question scoped to a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param query Natural-language question.
   * @returns Answer plus cited sources/claims and an evidence-sufficiency flag.
   * @throws ApiError when the request fails.
   */
  const askWorkspaceKnowledgeQa = async (
    id: string,
    query: string
  ): Promise<{
    query: string
    answer: string
    cited_sources: SourceCitationResponseDto[]
    cited_claims: Record<string, unknown>[]
    has_sufficient_evidence: boolean
  }> => {
    const cleanId = cleanWorkspaceId(id)
    return await request(`/api/v1/workspaces/${encodeURIComponent(cleanId)}/qa`, {
      method: 'POST',
      body: { query },
    })
  }

  /**
   * Imports a job description from a URL into a workspace.
   *
   * @param id Workspace id (`workspace:` prefix tolerated).
   * @param url Public JD URL to scrape.
   * @param customTitle Optional override for the derived title.
   * @returns Workspace id, ingest status, and the source URL.
   * @throws ApiError when the URL cannot be fetched/imported.
   */
  const importJobDescriptionUrl = async (
    id: string,
    url: string,
    customTitle?: string
  ): Promise<{ workspace_id: string; status: string; source_url: string }> => {
    const cleanId = cleanWorkspaceId(id)
    return await request(`/api/v1/workspaces/${encodeURIComponent(cleanId)}/import-jd`, {
      method: 'POST',
      body: { url, custom_title: customTitle },
    })
  }

  /**
   * Fetches all resume uploads for the current user, draining the cursor.
   *
   * @returns All upload records in server order.
   * @throws ApiError when any page fails.
   */
  const listResumeUploads = async (): Promise<ResumeUploadItemDto[]> => {
    const items: ResumeUploadItemDto[] = []
    let cursor: string | null = null
    do {
      const params = new URLSearchParams({ limit: '100' })
      if (cursor) params.set('cursor', cursor)
      const page = await request<ResumeUploadPageResponseDto>(
        `/api/v1/resume-uploads?${params.toString()}`
      )
      items.push(...page.items)
      cursor = page.next_cursor ?? null
    } while (cursor)
    return items
  }

  /**
   * Deletes a resume upload.
   *
   * @param uploadId Resume upload id (`resume_upload:` prefix tolerated).
   * @throws ApiError when deletion fails.
   */
  const deleteResumeUpload = async (uploadId: string): Promise<void> => {
    const cleanUploadId = uploadId.replace(/^resume_upload:/, '').replace(/`/g, '')
    await request<void>(`/api/v1/resume-uploads/${encodeURIComponent(cleanUploadId)}`, {
      method: 'DELETE',
    })
  }

  /**
   * Builds the backend download URL for a resume upload.
   *
   * @param uploadId Resume upload id (`resume_upload:` prefix tolerated).
   * @returns Relative URL suitable for browser navigation/download.
   */
  const getResumeDownloadUrl = (uploadId: string): string => {
    const cleanUploadId = uploadId.replace(/^resume_upload:/, '').replace(/`/g, '')
    return `/api/backend/resume-uploads/${encodeURIComponent(cleanUploadId)}/download`
  }

  /**
   * Fetches the current user's account profile.
   *
   * @returns User profile settings.
   * @throws ApiError when unauthorized.
   */
  const getUserProfile = async (): Promise<UserProfileResponseDto> => {
    return await request<UserProfileResponseDto>('/api/v1/settings/profile')
  }

  /**
   * Fetches the reusable candidate profile (resume-derived facts).
   *
   * @returns Candidate profile.
   * @throws ApiError when unavailable.
   */
  const getCandidateProfile = async (): Promise<CandidateProfileDto> => {
    return await request<CandidateProfileDto>('/api/v1/candidate-profile')
  }

  /**
   * Updates the reusable candidate profile.
   *
   * @param payload Fields to replace.
   * @returns The updated candidate profile.
   * @throws ApiError when validation fails.
   */
  const updateCandidateProfile = async (
    payload: UpdateCandidateProfileRequestDto
  ): Promise<CandidateProfileDto> => {
    return await request<CandidateProfileDto>('/api/v1/candidate-profile', {
      method: 'PUT',
      body: payload,
    })
  }

  /**
   * Fetches all job applications for the current user, draining the cursor.
   *
   * @returns All applications in server order.
   * @throws ApiError when any page fails.
   */
  const listApplications = async (): Promise<JobApplicationResponseDto[]> => {
    const items: JobApplicationResponseDto[] = []
    let cursor: string | null = null
    do {
      const params = new URLSearchParams({ limit: '100' })
      if (cursor) params.set('cursor', cursor)
      const page = await request<JobApplicationPageResponseDto>(
        `/api/v1/applications?${params.toString()}`
      )
      items.push(...page.items)
      cursor = page.next_cursor ?? null
    } while (cursor)
    return items
  }

  /**
   * Fetches a single job application, tolerating decorated ids.
   *
   * @param id Application id; a `job_application:` prefix and stray backticks
   * are stripped before URL-encoding.
   * @returns The application record.
   */
  const getApplication = async (id: string): Promise<JobApplicationResponseDto> => {
    const cleanAppId = id.replace(/^job_application:/, '').replace(/`/g, '')
    return await request<JobApplicationResponseDto>(`/api/v1/applications/${encodeURIComponent(cleanAppId)}`)
  }

  /**
   * Reconciles a job application's submitted state with the backend.
   *
   * @param id Application id; a `job_application:` prefix and stray backticks
   * are stripped before URL-encoding.
   * @param submitted Whether the user reports having submitted the application.
   * @returns The reconciled application record.
   */
  const reconcileApplication = async (
    id: string,
    submitted: boolean
  ): Promise<JobApplicationResponseDto> => {
    const cleanAppId = id.replace(/^job_application:/, '').replace(/`/g, '')
    return await request<JobApplicationResponseDto>(`/api/v1/applications/${encodeURIComponent(cleanAppId)}/reconcile`, {
      method: 'POST',
      body: { submitted },
    })
  }

  const deepenLearningUnit = async (
    workspaceId: string,
    lessonId: string
  ): Promise<{ status: string; workspace_id: string; lesson_id: string }> => {
    const cleanId = cleanWorkspaceId(workspaceId)
    const cleanLessonId = lessonId.replace(/^learning_unit:/, '').replace(/`/g, '')
    return await request<{ status: string; workspace_id: string; lesson_id: string }>(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/learning/${encodeURIComponent(cleanLessonId)}/deepen`,
      { method: 'POST' }
    )
  }

  const getWorkspaceLearningSession = async (
    workspaceId: string,
    lessonId: string,
    sessionId: string
  ): Promise<{
    session: {
      id: string
      session_id?: string
      title: string
      timestamp?: string
      estimated_minutes?: number
      focus_area?: string | null
      summary?: string | null
      content?: string
      content_markdown?: string
      completed?: boolean
    }
    lesson_id: string
    lesson_title: string
    skill?: string | null
    video_resources?: Array<{ video_id?: string; title: string; url: string; channel?: string; duration?: string }> | null
    video_url?: string | null
    video_title?: string | null
    position: number
    total_sessions: number
    prev_session_id?: string | null
    next_session_id?: string | null
  }> => {
    const cleanId = cleanWorkspaceId(workspaceId)
    return await request(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/learning/${encodeURIComponent(lessonId)}/sessions/${encodeURIComponent(sessionId)}`
    )
  }

  const toggleLearningSessionCompleted = async (
    workspaceId: string,
    lessonId: string,
    sessionId: string
  ): Promise<{ id: string; learning_unit_id: string; completed: boolean }> => {
    const cleanId = cleanWorkspaceId(workspaceId)
    return await request(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/learning/${encodeURIComponent(lessonId)}/sessions/${encodeURIComponent(sessionId)}/toggle`,
      { method: 'PUT' }
    )
  }

  const getLlmProviders = async (): Promise<{
    providers: Array<{
      provider_key: string
      name: string
      has_key: boolean
      base_url: string
      default_models: string[]
      default_model?: string
    }>
  }> => {
    return await request('/api/v1/llm/providers')
  }

  const getLlmProviderModels = async (
    providerKey: string
  ): Promise<{
    provider_key: string
    models: Array<{ id: string; name: string; owned_by: string }>
    source: string
  }> => {
    return await request(`/api/v1/llm/providers/${encodeURIComponent(providerKey)}/models`)
  }

  const sendWorkspaceChat = async (
    workspaceId: string,
    payload: {
      message: string
      history: Array<{ role: 'user' | 'assistant'; content: string }>
      lesson_id?: string
      session_title?: string
      section_context?: string
      provider_key?: string
      model?: string
      mode?: 'lesson_tutor' | 'study_agent'
    }
  ): Promise<{
    reply: string
    citations: Array<{ id: string; title: string; snippet: string }>
    videos?: Array<{ video_id: string; title: string; url: string; channel: string; duration: string }>
    tool_events?: string[]
    provider_used?: string
    model_used?: string
  }> => {
    const cleanId = cleanWorkspaceId(workspaceId)
    return await request(
      `/api/v1/workspaces/${encodeURIComponent(cleanId)}/chat`,
      {
        method: 'POST',
        body: payload,
      }
    )
  }

  return {
    cleanWorkspaceId,
    createWorkspace,
    listWorkspacesPage,
    getWorkspace,
    getWorkspaceRole,
    updateWorkspaceObjective,
    getWorkspaceMatch,
    getWorkspaceCompany,
    getWorkspaceSources,
    getWorkspaceSource,
    getWorkspaceClaims,
    getWorkspaceStats,
    getWorkspaceLearningStats,
    getWorkspaceQuestionStats,
    getWorkspaceKnowledge,
    getWorkspaceLearning,
    getWorkspaceLearningUnit,
    toggleLearningUnitCompleted,
    deepenLearningUnit,
    getWorkspaceLearningSession,
    toggleLearningSessionCompleted,
    getLlmProviders,
    getLlmProviderModels,
    sendWorkspaceChat,
    getWorkspaceQuestions,
    getWorkspaceQuestion,
    askWorkspaceKnowledgeQa,
    importJobDescriptionUrl,
    createResumeUpload,
    completeResumeUpload,
    uploadResumeFileToSignedUrl,
    listResumeUploads,
    deleteResumeUpload,
    getResumeDownloadUrl,
    getUserProfile,
    getCandidateProfile,
    updateCandidateProfile,
    listApplications,
    getApplication,
    reconcileApplication,
  }
}
