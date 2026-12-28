import SwiftUI
import MensetsuContracts

public struct ChatMessageItem: Identifiable {
    public let id: String
    public let role: String
    public let content: String
    public let citations: [WorkspaceChatCitationDto]
    public let videos: [WorkspaceChatVideoDto]
    public let modelUsed: String?

    public init(
        id: String = UUID().uuidString,
        role: String,
        content: String,
        citations: [WorkspaceChatCitationDto] = [],
        videos: [WorkspaceChatVideoDto] = [],
        modelUsed: String? = nil
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.citations = citations
        self.videos = videos
        self.modelUsed = modelUsed
    }
}

public struct StudyChatView: View {
    public let workspaceId: String
    public var lessonId: String? = nil
    public var sessionTitle: String? = nil
    public var sectionContext: String? = nil

    private let service: WorkspaceServiceProtocol

    @State private var messages: [ChatMessageItem] = []
    @State private var inputText: String = ""
    @State private var isSending: Bool = false
    @State private var errorMessage: String? = nil

    @State private var providers: [TutorProviderItem] = []
    @State private var selectedProvider: String? = nil
    @State private var models: [String] = []
    @State private var selectedModel: String? = nil

    public init(
        workspaceId: String,
        lessonId: String? = nil,
        sessionTitle: String? = nil,
        sectionContext: String? = nil,
        service: WorkspaceServiceProtocol = WorkspaceService()
    ) {
        self.workspaceId = workspaceId
        self.lessonId = lessonId
        self.sessionTitle = sessionTitle
        self.sectionContext = sectionContext
        self.service = service
    }

    public var body: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 8) {
                Text(sessionTitle.map { "Tutor: \($0)" } ?? "Study Agent Chat")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(AppColors.ink)
                    .lineLimit(1)

                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(["CV & JD", "Role-Fit Gaps", "Hybrid RAG", "Lesson Notes", "YouTube & Web"], id: \.self) { cap in
                            StudioPill(text: cap, foreground: AppColors.inkMuted, background: AppColors.paperRecessed)
                        }
                    }
                }

                if !providers.isEmpty {
                    HStack(spacing: 8) {
                        Menu {
                            ForEach(providers) { provider in
                                Button(provider.label) {
                                    selectedProvider = provider.providerKey
                                }
                            }
                        } label: {
                            HStack(spacing: 4) {
                                Text(providers.first(where: { $0.providerKey == selectedProvider })?.label ?? "Provider")
                                Image(systemName: "chevron.down")
                            }
                            .font(.system(size: 12, weight: .medium))
                            .foregroundColor(AppColors.ink)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 6)
                            .background(AppColors.paperRecessed)
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                        }

                        if !models.isEmpty {
                            Menu {
                                ForEach(models.prefix(25), id: \.self) { model in
                                    Button(model) { selectedModel = model }
                                }
                            } label: {
                                HStack(spacing: 4) {
                                    Text(selectedModel ?? "Model")
                                        .lineLimit(1)
                                    Image(systemName: "chevron.down")
                                }
                                .font(.system(size: 12, weight: .medium))
                                .foregroundColor(AppColors.ink)
                                .padding(.horizontal, 10)
                                .padding(.vertical, 6)
                                .background(AppColors.paperRecessed)
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                            }
                        }
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(AppColors.paperRaised)

            NotebookRule()

            if let error = errorMessage {
                Text(error)
                    .font(.system(size: 12))
                    .foregroundColor(AppColors.notebookRustDeep)
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(AppColors.notebookRustSoft)
            }

            ScrollView {
                LazyVStack(spacing: 12) {
                    if messages.isEmpty {
                        StudioCard {
                            Text("Ask about your CV gaps, company research, lesson concepts, or interview strategy.")
                                .font(.system(size: 14))
                                .foregroundColor(AppColors.inkMuted)
                        }
                    }

                    ForEach(messages) { msg in
                        let isUser = msg.role == "user"
                        StudioCard(
                            background: isUser ? AppColors.studioActive : AppColors.paperRaised,
                            border: isUser ? AppColors.studioBrand.opacity(0.25) : AppColors.rule
                        ) {
                            HStack {
                                Text(isUser ? "You" : "Study Agent")
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundColor(isUser ? AppColors.studioBrand : AppColors.notebookTeal)
                                Spacer()
                                if let model = msg.modelUsed, !model.isEmpty {
                                    Text(model)
                                        .font(.system(size: 11, design: .monospaced))
                                        .foregroundColor(AppColors.inkMuted)
                                }
                            }

                            Text(msg.content)
                                .font(.system(size: 14))
                                .foregroundColor(AppColors.ink)
                                .fixedSize(horizontal: false, vertical: true)

                            if !msg.citations.isEmpty {
                                VStack(alignment: .leading, spacing: 4) {
                                    Text("Citations")
                                        .font(.system(size: 12, weight: .semibold))
                                        .foregroundColor(AppColors.ink)
                                    ForEach(msg.citations, id: \.id) { cit in
                                        Text("• \(cit.title): \(cit.snippet)")
                                            .font(.system(size: 12))
                                            .foregroundColor(AppColors.inkMuted)
                                    }
                                }
                            }

                            if !msg.videos.isEmpty {
                                VStack(alignment: .leading, spacing: 6) {
                                    Text("Video Resources")
                                        .font(.system(size: 12, weight: .semibold))
                                        .foregroundColor(AppColors.ink)
                                    ForEach(msg.videos, id: \.videoId) { vid in
                                        if let url = URL(string: vid.url) {
                                            Link(destination: url) {
                                                HStack(spacing: 6) {
                                                    Image(systemName: "play.circle.fill")
                                                    Text("\(vid.title) (\(vid.channel))")
                                                        .lineLimit(1)
                                                }
                                                .font(.system(size: 13, weight: .medium))
                                                .foregroundColor(AppColors.studioBrand)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                .padding(16)
            }
            .background(AppColors.paper)

            NotebookRule()

            HStack(spacing: 10) {
                messageInputField

                Button {
                    Task { await sendMessage() }
                } label: {
                    if isSending {
                        ProgressView()
                    } else {
                        Image(systemName: "arrow.up.circle.fill")
                            .font(.system(size: 28))
                            .foregroundColor(inputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? AppColors.inkMuted : AppColors.studioBrand)
                    }
                }
                .disabled(isSending || inputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(AppColors.paperRaised)
        }
        .task {
            await loadProviders()
        }
        .onChange(of: selectedProvider) { _ in
            Task { await loadModels() }
        }
    }

    @ViewBuilder
    private var messageInputField: some View {
        if #available(iOS 16.0, *) {
            TextField("Ask the study agent…", text: $inputText, axis: .vertical)
                .textFieldStyle(.roundedBorder)
                .lineLimit(1...4)
        } else {
            TextField("Ask the study agent…", text: $inputText)
                .textFieldStyle(.roundedBorder)
        }
    }

    private func loadProviders() async {
        if let list = try? await service.listTutorProviders() {
            let configured = list.filter { $0.configured }
            providers = configured
            if selectedProvider == nil {
                selectedProvider = configured.first?.providerKey
            }
        }
    }

    private func loadModels() async {
        guard let key = selectedProvider else { return }
        if let list = try? await service.listTutorProviderModels(providerKey: key) {
            models = list
            if selectedModel == nil || !list.contains(selectedModel ?? "") {
                selectedModel = list.first
            }
        }
    }

    private func sendMessage() async {
        let trimmed = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isSending else { return }
        let history = messages.map { WorkspaceChatTurnDto(content: $0.content, role: $0.role) }
        messages.append(ChatMessageItem(role: "user", content: trimmed))
        inputText = ""
        isSending = true
        errorMessage = nil

        do {
            let req = WorkspaceChatRequestDto(
                history: history,
                lessonId: lessonId,
                message: trimmed,
                mode: lessonId == nil ? "study_agent" : "lesson_tutor",
                model: selectedModel,
                providerKey: selectedProvider,
                sectionContext: sectionContext,
                sessionTitle: sessionTitle
            )
            let resp = try await service.sendTutorChat(id: workspaceId, request: req)
            messages.append(
                ChatMessageItem(
                    role: "assistant",
                    content: resp.reply,
                    citations: resp.citations ?? [],
                    videos: resp.videos ?? [],
                    modelUsed: resp.modelUsed
                )
            )
        } catch {
            errorMessage = error.localizedDescription
        }
        isSending = false
    }
}
