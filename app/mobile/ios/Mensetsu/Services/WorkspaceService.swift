
import Foundation
import MensetsuContracts

public protocol WorkspaceServiceProtocol {
    func listWorkspaces() async throws -> [WorkspaceResponseDto]
    func createWorkspace(companyName: String, roleTitle: String, resumeText: String, jobDescription: String) async throws -> WorkspaceResponseDto
    func createWorkspace(request: CreateWorkspaceRequestDto) async throws -> WorkspaceResponseDto
    func createWorkspaceWithPDF(companyName: String, roleTitle: String, jobDescription: String, fileURL: URL) async throws -> WorkspaceResponseDto
    func uploadResumePDF(fileURL: URL) async throws -> String
    func listResumeUploads() async throws -> [ResumeUploadItemDto]
    func getWorkspace(id: String) async throws -> WorkspaceResponseDto
    func observeWorkspaceEvents(id: String) -> AsyncThrowingStream<WorkspaceProgressEventDto, Error>
    func updateObjective(id: String, prompt: String) async throws
    func getWorkspaceMatch(id: String) async throws -> MatchAnalysis?
    func getWorkspaceCompany(id: String) async throws -> CompanyDossierResponseDto?
    func getWorkspaceRole(id: String) async throws -> WorkspaceRolePayload?
    func importJobDescriptionUrl(id: String, url: String) async throws
    func getWorkspaceSourcesPage(id: String, cursor: String?) async throws -> SourcePageResponseDto
    func getWorkspaceClaims(id: String) async throws -> [ClaimResponseDto]
    func getWorkspaceKnowledge(id: String) async throws -> KnowledgeGraphPageResponseDto
    func askKnowledgeQa(id: String, query: String) async throws -> KnowledgeQaResult
    func getWorkspaceQuestions(id: String) async throws -> [InterviewQuestion]
    func getWorkspaceQuestionStats(id: String) async throws -> QuestionStatsDto
    func getWorkspaceLearning(id: String, q: String?) async throws -> [LearningUnit]
    func getWorkspaceLearningStats(id: String) async throws -> LearningStatsDto
    func getWorkspaceLearningUnit(id: String, lessonId: String) async throws -> LearningUnit
    func getWorkspaceLearningSession(id: String, lessonId: String, sessionId: String) async throws -> SessionDetailPayload
    func toggleLearningUnit(id: String, lessonId: String) async throws
    func toggleLearningSession(id: String, lessonId: String, sessionId: String) async throws -> Bool
    func deepenLearningUnit(id: String, lessonId: String) async throws
    func sendTutorChat(id: String, request: WorkspaceChatRequestDto) async throws -> WorkspaceChatResponseDto
    func listTutorProviders() async throws -> [TutorProviderItem]
    func listTutorProviderModels(providerKey: String) async throws -> [String]
    func getLlmSettings() async throws -> [LlmConfigItemDto]
    func updateLlmSetting(provider: String, apiKey: String, isShared: Bool) async throws -> LlmConfigItemDto
    func getCombinedProviders() async throws -> [ProviderStatusItemDto]
    func upsertUserProvider(request: UpsertUserProviderRequestDto) async throws
    func deleteUserProvider(providerKey: String) async throws
    func getUserRouting() async throws -> UserRoutingResponseDto
    func updateUserRouting(request: UpdateUserRoutingRequestDto) async throws
    func getCandidateProfile() async throws -> CandidateProfileDto
    func updateCandidateProfile(request: UpdateCandidateProfileRequestDto) async throws -> CandidateProfileDto
    func getTokenUsage(cursor: TokenUsageCursorDto?) async throws -> TokenUsageResponseDto
}

public final class WorkspaceService: WorkspaceServiceProtocol {
    private let client: NetworkClient

    public init(client: NetworkClient = .shared) {
        self.client = client
    }

    public func listWorkspaces() async throws -> [WorkspaceResponseDto] {
        return try await client.executeWithAuthRetry { _ in
            var workspaces: [WorkspaceResponseDto] = []
            var cursor: String? = nil
            repeat {
                let page = try await self.fetchWorkspacePage(cursor: cursor)
                workspaces.append(contentsOf: page.items)
                cursor = page.nextCursor
            } while cursor != nil
            return workspaces
        }
    }

    private func fetchWorkspacePage(cursor: String?) async throws -> WorkspacePageResponseDto {
        try await withCheckedThrowingContinuation { continuation in
            WorkspacesAPI.listWorkspaces(limit: 100, cursor: cursor) { page, error in
                if let error = error {
                    continuation.resume(throwing: error)
                    return
                }
                guard let page = page else {
                    continuation.resume(throwing: APIError.invalidResponse)
                    return
                }
                continuation.resume(returning: page)
            }
        }
    }

    public func createWorkspace(companyName: String, roleTitle: String, resumeText: String, jobDescription: String) async throws -> WorkspaceResponseDto {
        let request = CreateWorkspaceRequestDto(
            companyName: companyName,
            jobDescription: jobDescription,
            resumeText: resumeText,
            roleTitle: roleTitle
        )
        return try await createWorkspace(request: request)
    }

    public func uploadResumePDF(fileURL: URL) async throws -> String {
        let filename = fileURL.lastPathComponent
        guard filename.count > 4, filename.lowercased().hasSuffix(".pdf") else {
            throw APIError.validation("Choose a PDF résumé.")
        }
        let hasAccess = fileURL.startAccessingSecurityScopedResource()
        defer { if hasAccess { fileURL.stopAccessingSecurityScopedResource() } }
        let size = try fileURL.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
        guard (1...5_242_880).contains(size) else {
            throw APIError.validation("Résumé PDF must be between 1 byte and 5 MiB.")
        }

        let presign = CreateResumeUploadRequestDto(
            contentType: "application/pdf", filename: filename, sizeBytes: Int64(size)
        )
        let upload: CreateResumeUploadResponseDto = try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                ResumeUploadsAPI.createResumeUpload(createResumeUploadRequestDto: presign) { result, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                    } else if let result = result {
                        continuation.resume(returning: result)
                    } else {
                        continuation.resume(throwing: APIError.invalidResponse)
                    }
                }
            }
        }

        guard let signedURL = URL(string: upload.uploadUrl) else {
            throw APIError.invalidResponse
        }
        var put = URLRequest(url: signedURL)
        put.httpMethod = "PUT"
        put.httpShouldHandleCookies = false
        put.setValue("application/pdf", forHTTPHeaderField: "Content-Type")
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpCookieStorage = nil
        configuration.timeoutIntervalForRequest = 60
        let session = URLSession(configuration: configuration, delegate: RejectStorageRedirects(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (_, response) = try await session.upload(for: put, fromFile: fileURL)
        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200...299).contains(httpResponse.statusCode) else {
            throw APIError.serverError(statusCode: httpResponse.statusCode, message: "PDF upload to storage failed")
        }

        let completed: CompleteResumeUploadResponseDto = try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                ResumeUploadsAPI.completeResumeUpload(uploadId: upload.uploadId) { result, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                    } else if let result = result {
                        continuation.resume(returning: result)
                    } else {
                        continuation.resume(throwing: APIError.invalidResponse)
                    }
                }
            }
        }
        guard completed.status == "completed" else {
            throw APIError.invalidResponse
        }
        return upload.uploadId
    }

    public func createWorkspaceWithPDF(
        companyName: String,
        roleTitle: String,
        jobDescription: String,
        fileURL: URL
    ) async throws -> WorkspaceResponseDto {
        let uploadId = try await uploadResumePDF(fileURL: fileURL)
        let request = CreateWorkspaceRequestDto(
            companyName: companyName,
            jobDescription: jobDescription,
            resumeUploadId: uploadId,
            roleTitle: roleTitle
        )
        return try await createWorkspace(request: request)
    }

    public func createWorkspace(request: CreateWorkspaceRequestDto) async throws -> WorkspaceResponseDto {
        try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesAPI.createWorkspace(createWorkspaceRequestDto: request) { response, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                    } else if let response = response {
                        continuation.resume(returning: response)
                    } else {
                        continuation.resume(throwing: APIError.invalidResponse)
                    }
                }
            }
        }
    }

    public func getWorkspace(id: String) async throws -> WorkspaceResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesAPI.getWorkspace(id: id) { ws, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                        return
                    }
                    guard let ws = ws else {
                        continuation.resume(throwing: APIError.invalidResponse)
                        return
                    }
                    continuation.resume(returning: ws)
                }
            }
        }
    }

    public func getWorkspaceMatch(id: String) async throws -> MatchAnalysis? {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceMatch(id: id) { codableResp, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                        return
                    }
                    guard let value = codableResp?.value, !(value is NSNull) else {
                        continuation.resume(returning: nil)
                        return
                    }
                    do {
                        let data = try JSONSerialization.data(withJSONObject: value)
                        let match = try JSONDecoder().decode(MatchAnalysis.self, from: data)
                        continuation.resume(returning: match)
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
        }
    }

    public func getWorkspaceCompany(id: String) async throws -> CompanyDossierResponseDto? {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesResearchHandlersAPI.getWorkspaceCompany(id: id) { company, error in
                    if let error {
                        if let response = error as? ErrorResponse,
                           case let .error(statusCode, _, _, _) = response,
                           statusCode == 404 {
                            continuation.resume(returning: nil)
                        } else {
                            continuation.resume(throwing: error)
                        }
                    } else {
                        continuation.resume(returning: company)
                    }
                }
            }
        }
    }

    public func getWorkspaceSourcesPage(
        id: String,
        cursor: String?
    ) async throws -> SourcePageResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesResearchHandlersAPI.getWorkspaceSources(
                    id: id,
                    limit: 25,
                    cursor: cursor
                ) { page, error in
                    if let error {
                        continuation.resume(throwing: error)
                    } else if let page {
                        continuation.resume(returning: page)
                    } else {
                        continuation.resume(throwing: APIError.invalidResponse)
                    }
                }
            }
        }
    }

    public func getWorkspaceQuestions(id: String) async throws -> [InterviewQuestion] {
        return try await client.executeWithAuthRetry { _ in
            var items: [InterviewQuestion] = []
            var cursor: String? = nil
            repeat {
                let page = try await self.fetchWorkspaceQuestionPage(id: id, cursor: cursor)
                items.append(contentsOf: page.items)
                cursor = page.nextCursor
            } while cursor != nil
            return items
        }
    }

    private func fetchWorkspaceQuestionPage(
        id: String,
        cursor: String?
    ) async throws -> InterviewQuestionPageResponseDto {
        try await withCheckedThrowingContinuation { continuation in
            WorkspacesLearningHandlersAPI.getWorkspaceQuestions(
                id: id,
                limit: 100,
                cursor: cursor
            ) { page, error in
                if let error {
                    continuation.resume(throwing: error)
                } else if let page {
                    continuation.resume(returning: page)
                } else {
                    continuation.resume(throwing: URLError(.badServerResponse))
                }
            }
        }
    }

    private func fetchWorkspaceLearningPage(
        id: String,
        cursor: String?,
        q: String? = nil
    ) async throws -> LearningUnitPageResponseDto {
        try await withCheckedThrowingContinuation { continuation in
            WorkspacesLearningHandlersAPI.getWorkspaceLearning(
                id: id,
                limit: 100,
                cursor: cursor,
                q: q
            ) { page, error in
                if let error {
                    continuation.resume(throwing: error)
                } else if let page {
                    continuation.resume(returning: page)
                } else {
                    continuation.resume(throwing: URLError(.badServerResponse))
                }
            }
        }
    }

    public func toggleLearningUnit(id: String, lessonId: String) async throws {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesAPI.toggleLearningUnitCompleted(id: id, lessonId: lessonId) { _, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                        return
                    }
                    continuation.resume(returning: ())
                }
            }
        }
    }

    public func getLlmSettings() async throws -> [LlmConfigItemDto] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.getLlmSettings { settings, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                        return
                    }
                    continuation.resume(returning: settings ?? [])
                }
            }
        }
    }

    public func updateLlmSetting(provider: String, apiKey: String, isShared: Bool) async throws -> LlmConfigItemDto {
        let req = UpsertLlmConfigRequestDto(
            apiKey: apiKey,
            isShared: isShared,
            provider: provider
        )

        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.upsertLlmSetting(upsertLlmConfigRequestDto: req) { updated, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                        return
                    }
                    guard let updated = updated else {
                        continuation.resume(throwing: APIError.invalidResponse)
                        return
                    }
                    continuation.resume(returning: updated)
                }
            }
        }
    }
    public func getTokenUsage(cursor: TokenUsageCursorDto?) async throws -> TokenUsageResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                TokenUsageAPI.userTokenUsage(
                    beforeTimestamp: cursor?.beforeTimestamp,
                    beforeEventId: cursor?.beforeEventId
                ) { response, error in
                    if let error = error {
                        continuation.resume(throwing: error)
                    } else if let response = response {
                        continuation.resume(returning: response)
                    } else {
                        continuation.resume(throwing: APIError.invalidResponse)
                    }
                }
            }
        }
    }

    public func listResumeUploads() async throws -> [ResumeUploadItemDto] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                ResumeUploadsAPI.listResumeUploads(limit: 50) { page, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: page?.items ?? []) }
                }
            }
        }
    }

    public func observeWorkspaceEvents(id: String) -> AsyncThrowingStream<WorkspaceProgressEventDto, Error> {
        let encoded = id.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? id
        let rawStream = client.streamSSE(path: "/api/v1/workspaces/\(encoded)/events")
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    for try await data in rawStream {
                        if let jsonData = data.data(using: .utf8),
                           let event = try? JSONDecoder().decode(WorkspaceProgressEventDto.self, from: jsonData) {
                            continuation.yield(event)
                        }
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    public func updateObjective(id: String, prompt: String) async throws {
        let dto = PatchWorkspaceObjectiveDto(prompt: prompt)
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesAPI.updateWorkspaceObjective(id: id, patchWorkspaceObjectiveDto: dto) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func getWorkspaceRole(id: String) async throws -> WorkspaceRolePayload? {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesRoleHandlersAPI.getWorkspaceRole(id: id) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    continuation.resume(returning: try? StudioJSON.decode(WorkspaceRolePayload.self, from: raw))
                }
            }
        }
    }

    public func importJobDescriptionUrl(id: String, url: String) async throws {
        let dto = ImportJdUrlRequestDto(url: url)
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesRoleHandlersAPI.importJobDescriptionUrl(id: id, importJdUrlRequestDto: dto) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func getWorkspaceClaims(id: String) async throws -> [ClaimResponseDto] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesResearchHandlersAPI.getWorkspaceClaims(id: id, limit: 100) { page, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: page?.items ?? []) }
                }
            }
        }
    }

    public func getWorkspaceKnowledge(id: String) async throws -> KnowledgeGraphPageResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceKnowledge(id: id, limit: 100) { page, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let page { continuation.resume(returning: page) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func askKnowledgeQa(id: String, query: String) async throws -> KnowledgeQaResult {
        let dto = KnowledgeQaRequestDto(query: query)
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesResearchHandlersAPI.askWorkspaceKnowledgeQa(id: id, knowledgeQaRequestDto: dto) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    do {
                        continuation.resume(returning: try StudioJSON.decode(KnowledgeQaResult.self, from: raw))
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
        }
    }

    public func getWorkspaceQuestionStats(id: String) async throws -> QuestionStatsDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceQuestionStats(id: id) { stats, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let stats { continuation.resume(returning: stats) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func getWorkspaceLearning(id: String, q: String? = nil) async throws -> [LearningUnit] {
        return try await client.executeWithAuthRetry { _ in
            var items: [LearningUnit] = []
            var cursor: String? = nil
            repeat {
                let page = try await self.fetchWorkspaceLearningPage(id: id, cursor: cursor, q: q)
                items.append(contentsOf: page.items)
                cursor = page.nextCursor
            } while cursor != nil
            return items
        }
    }

    public func getWorkspaceLearningStats(id: String) async throws -> LearningStatsDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceLearningStats(id: id) { stats, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let stats { continuation.resume(returning: stats) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func getWorkspaceLearningUnit(id: String, lessonId: String) async throws -> LearningUnit {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceLearningUnit(id: id, lessonId: lessonId) { unit, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let unit { continuation.resume(returning: unit) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func getWorkspaceLearningSession(id: String, lessonId: String, sessionId: String) async throws -> SessionDetailPayload {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.getWorkspaceLearningSession(id: id, lessonId: lessonId, sessionId: sessionId) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    do {
                        continuation.resume(returning: try StudioJSON.decode(SessionDetailPayload.self, from: raw))
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
        }
    }

    public func toggleLearningSession(id: String, lessonId: String, sessionId: String) async throws -> Bool {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.toggleLearningSessionCompleted(id: id, lessonId: lessonId, sessionId: sessionId) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    let dict = StudioJSON.decodeDict(from: raw)
                    continuation.resume(returning: (dict["completed"] as? Bool) ?? false)
                }
            }
        }
    }

    public func deepenLearningUnit(id: String, lessonId: String) async throws {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.deepenWorkspaceLearningUnit(id: id, lessonId: lessonId) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func sendTutorChat(id: String, request: WorkspaceChatRequestDto) async throws -> WorkspaceChatResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.workspaceTutorChat(id: id, workspaceChatRequestDto: request) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    do {
                        continuation.resume(returning: try StudioJSON.decode(WorkspaceChatResponseDto.self, from: raw))
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
        }
    }

    public func listTutorProviders() async throws -> [TutorProviderItem] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.listTutorProviders { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    let dict = StudioJSON.decodeDict(from: raw)
                    let arr = (dict["providers"] as? [[String: Any]]) ?? []
                    let items: [TutorProviderItem] = arr.compactMap { item in
                        guard let data = try? JSONSerialization.data(withJSONObject: item) else { return nil }
                        return try? JSONDecoder().decode(TutorProviderItem.self, from: data)
                    }
                    continuation.resume(returning: items)
                }
            }
        }
    }

    public func listTutorProviderModels(providerKey: String) async throws -> [String] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                WorkspacesLearningHandlersAPI.listTutorProviderModels(providerKey: providerKey) { raw, error in
                    if let error { continuation.resume(throwing: error); return }
                    let dict = StudioJSON.decodeDict(from: raw)
                    let models = (dict["models"] as? [Any])?.compactMap { entry -> String? in
                        if let str = entry as? String { return str }
                        if let obj = entry as? [String: Any] {
                            return (obj["id"] ?? obj["name"] ?? obj["model"]) as? String
                        }
                        return nil
                    } ?? []
                    continuation.resume(returning: models)
                }
            }
        }
    }

    public func getCombinedProviders() async throws -> [ProviderStatusItemDto] {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.getCombinedProviders { items, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: items ?? []) }
                }
            }
        }
    }

    public func upsertUserProvider(request: UpsertUserProviderRequestDto) async throws {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.upsertUserProvider(upsertUserProviderRequestDto: request) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func deleteUserProvider(providerKey: String) async throws {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.deleteUserProvider(providerKey: providerKey) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func getUserRouting() async throws -> UserRoutingResponseDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.getUserRouting { routing, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let routing { continuation.resume(returning: routing) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func updateUserRouting(request: UpdateUserRoutingRequestDto) async throws {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.updateUserRouting(updateUserRoutingRequestDto: request) { _, error in
                    if let error { continuation.resume(throwing: error) }
                    else { continuation.resume(returning: ()) }
                }
            }
        }
    }

    public func getCandidateProfile() async throws -> CandidateProfileDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.getCandidateProfile { profile, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let profile { continuation.resume(returning: profile) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }

    public func updateCandidateProfile(request: UpdateCandidateProfileRequestDto) async throws -> CandidateProfileDto {
        return try await client.executeWithAuthRetry { _ in
            try await withCheckedThrowingContinuation { continuation in
                SettingsAPI.updateCandidateProfile(updateCandidateProfileRequestDto: request) { profile, error in
                    if let error { continuation.resume(throwing: error) }
                    else if let profile { continuation.resume(returning: profile) }
                    else { continuation.resume(throwing: APIError.invalidResponse) }
                }
            }
        }
    }
}

private final class RejectStorageRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }
}
