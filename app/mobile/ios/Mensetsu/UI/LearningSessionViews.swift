import SwiftUI
import MensetsuContracts

public struct LessonDetailView: View {
    public let workspaceId: String
    @State public var lesson: LearningUnit
    public var onRefresh: () async -> Void

    private let service: WorkspaceServiceProtocol
    @State private var isDeepening = false
    @State private var errorMessage: String? = nil
    @State private var showTutorSheet = false

    public init(
        workspaceId: String,
        lesson: LearningUnit,
        service: WorkspaceServiceProtocol = WorkspaceService(),
        onRefresh: @escaping () async -> Void
    ) {
        self.workspaceId = workspaceId
        self._lesson = State(initialValue: lesson)
        self.service = service
        self.onRefresh = onRefresh
    }

    public var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                StudioCard {
                    Text(lesson.skill)
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundColor(AppColors.studioBrand)
                    Text(lesson.title)
                        .font(.system(size: 18, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                    if !lesson.summary.isEmpty {
                        Text(lesson.summary)
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    HStack(spacing: 8) {
                        StudioPill(text: "\(lesson.estimatedMinutes) min", foreground: AppColors.inkMuted, background: AppColors.paperRecessed)
                        if let tier = lesson.depthTier, !tier.isEmpty {
                            StudioPill(text: tier, foreground: AppColors.notebookTealDeep, background: AppColors.notebookTealSoft)
                        }
                        Spacer()
                        Button {
                            Task { await deepenUnit() }
                        } label: {
                            HStack(spacing: 4) {
                                if isDeepening {
                                    ProgressView().scaleEffect(0.8)
                                } else {
                                    Image(systemName: "sparkles")
                                }
                                Text(isDeepening ? "Deepening…" : "Deepen unit")
                            }
                            .font(.system(size: 13, weight: .semibold))
                        }
                        .buttonStyle(.bordered)
                        .disabled(isDeepening)
                    }
                }

                if let error = errorMessage {
                    Text(error)
                        .font(.system(size: 12))
                        .foregroundColor(AppColors.notebookRustDeep)
                }

                let chapters = lesson.chapters ?? []
                StudioSectionHeader("Study sessions", meta: "\(chapters.count) sessions")

                if chapters.isEmpty {
                    StudioCard {
                        Text(lesson.contentMarkdown.isEmpty ? "Tap Deepen unit to generate structured study sessions." : lesson.contentMarkdown)
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.ink)
                    }
                } else {
                    ForEach(Array(chapters.enumerated()), id: \.offset) { _, chapter in
                        let sid = chapter.id ?? chapter.sessionId ?? ""
                        let done = chapter.completed == true
                        if !sid.isEmpty {
                            NavigationLink(
                                destination: SessionDetailView(
                                    workspaceId: workspaceId,
                                    lessonId: lesson.id,
                                    sessionId: sid,
                                    onRefresh: onRefresh
                                )
                            ) {
                                StudioCard {
                                    HStack {
                                        Text(chapter.title)
                                            .font(.system(size: 15, weight: .semibold))
                                            .foregroundColor(AppColors.ink)
                                            .multilineTextAlignment(.leading)
                                        Spacer()
                                        StudioPill(
                                            text: done ? "Done" : (chapter.estimatedMinutes.map { "\($0)m" } ?? "Open"),
                                            foreground: done ? AppColors.notebookTealDeep : AppColors.inkMuted,
                                            background: done ? AppColors.notebookTealSoft : AppColors.paperRecessed
                                        )
                                    }
                                    if let summary = chapter.summary, !summary.isEmpty {
                                        Text(summary)
                                            .font(.system(size: 13))
                                            .foregroundColor(AppColors.inkMuted)
                                            .lineLimit(2)
                                            .multilineTextAlignment(.leading)
                                    }
                                }
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }
            .padding(16)
        }
        .background(AppColors.paper.ignoresSafeArea())
        .navigationTitle("Lesson")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button {
                    showTutorSheet = true
                } label: {
                    Image(systemName: "bubble.left.and.bubble.right")
                }
                .accessibilityLabel("Ask Tutor")
            }
        }
        .sheet(isPresented: $showTutorSheet) {
            StudyChatView(workspaceId: workspaceId, lessonId: lesson.id, sessionTitle: lesson.title, sectionContext: lesson.skill)
        }
    }

    private func deepenUnit() async {
        guard !isDeepening else { return }
        isDeepening = true
        errorMessage = nil
        do {
            try await service.deepenLearningUnit(id: workspaceId, lessonId: lesson.id)
            lesson = try await service.getWorkspaceLearningUnit(id: workspaceId, lessonId: lesson.id)
            await onRefresh()
        } catch {
            errorMessage = error.localizedDescription
        }
        isDeepening = false
    }
}

public struct SessionDetailView: View {
    public let workspaceId: String
    public let lessonId: String
    @State public var sessionId: String
    public var onRefresh: () async -> Void

    private let service: WorkspaceServiceProtocol
    @State private var payload: SessionDetailPayload? = nil
    @State private var isLoading = true
    @State private var errorMessage: String? = nil
    @State private var showTutorSheet = false

    public init(
        workspaceId: String,
        lessonId: String,
        sessionId: String,
        service: WorkspaceServiceProtocol = WorkspaceService(),
        onRefresh: @escaping () async -> Void
    ) {
        self.workspaceId = workspaceId
        self.lessonId = lessonId
        self._sessionId = State(initialValue: sessionId)
        self.service = service
        self.onRefresh = onRefresh
    }

    public var body: some View {
        VStack(spacing: 0) {
            if isLoading && payload == nil {
                Spacer()
                ProgressView("Loading session…")
                Spacer()
            } else if let ses = payload {
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        HStack {
                            StudioPill(
                                text: "Session \(ses.position) of \(ses.totalSessions)",
                                foreground: AppColors.inkMuted,
                                background: AppColors.paperRecessed
                            )
                            Spacer()
                            Button {
                                Task { await toggleComplete() }
                            } label: {
                                Label(
                                    ses.session.completed == true ? "Completed" : "Mark complete",
                                    systemImage: ses.session.completed == true ? "checkmark.circle.fill" : "circle"
                                )
                                .font(.system(size: 13, weight: .semibold))
                            }
                            .buttonStyle(.bordered)
                        }

                        if let focus = ses.session.focusArea, !focus.isEmpty {
                            StudioCard(background: AppColors.paperRecessed) {
                                Text("Focus area")
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundColor(AppColors.ink)
                                Text(focus)
                                    .font(.system(size: 14))
                                    .foregroundColor(AppColors.ink)
                            }
                        }

                        let bodyText = (ses.session.content?.isEmpty == false ? ses.session.content : ses.session.summary) ?? ""
                        if !bodyText.isEmpty {
                            StudioCard {
                                Text(bodyText)
                                    .font(.system(size: 14))
                                    .foregroundColor(AppColors.ink)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                        }

                        let videos = ses.videoResources ?? []
                        if !videos.isEmpty {
                            StudioSectionHeader("Video resources")
                            ForEach(videos) { vid in
                                if let url = URL(string: vid.url) {
                                    Link(destination: url) {
                                        StudioCard {
                                            HStack {
                                                Image(systemName: "play.circle.fill")
                                                    .foregroundColor(AppColors.studioBrand)
                                                Text(vid.title)
                                                    .font(.system(size: 14, weight: .medium))
                                                    .foregroundColor(AppColors.ink)
                                                Spacer()
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    .padding(16)
                }

                NotebookRule()

                HStack {
                    Button("Previous") {
                        if let prev = ses.prevSessionId {
                            sessionId = prev
                            Task { await loadSession() }
                        }
                    }
                    .disabled(ses.prevSessionId == nil)

                    Spacer()

                    Button("Ask Tutor") {
                        showTutorSheet = true
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(AppColors.studioBrand)

                    Spacer()

                    Button("Next") {
                        if let next = ses.nextSessionId {
                            sessionId = next
                            Task { await loadSession() }
                        }
                    }
                    .disabled(ses.nextSessionId == nil)
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
                .background(AppColors.paperRaised)
            } else if let error = errorMessage {
                Spacer()
                Text(error).foregroundColor(AppColors.notebookRustDeep).padding()
                Spacer()
            }
        }
        .background(AppColors.paper.ignoresSafeArea())
        .navigationTitle(payload?.session.title ?? "Session")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            await loadSession()
        }
        .sheet(isPresented: $showTutorSheet) {
            StudyChatView(
                workspaceId: workspaceId,
                lessonId: lessonId,
                sessionTitle: payload?.session.title,
                sectionContext: payload?.session.focusArea
            )
        }
    }

    private func loadSession() async {
        isLoading = true
        errorMessage = nil
        do {
            payload = try await service.getWorkspaceLearningSession(id: workspaceId, lessonId: lessonId, sessionId: sessionId)
        } catch {
            errorMessage = error.localizedDescription
        }
        isLoading = false
    }

    private func toggleComplete() async {
        guard let ses = payload else { return }
        let sid = ses.session.stableId
        guard !sid.isEmpty else { return }
        if (try? await service.toggleLearningSession(id: workspaceId, lessonId: lessonId, sessionId: sid)) != nil {
            await loadSession()
            await onRefresh()
        }
    }
}
