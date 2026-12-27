import SwiftUI
import MensetsuContracts

public struct SkillsKnowledgeView: View {
    public let workspaceId: String
    private let service: WorkspaceServiceProtocol

    @State private var nodes: [KnowledgeSkillNode] = []
    @State private var edgeCount: Int = 0
    @State private var isLoading: Bool = true
    @State private var errorMessage: String? = nil

    @State private var qaQuery: String = ""
    @State private var isAsking: Bool = false
    @State private var qaResult: KnowledgeQaResult? = nil
    @State private var qaError: String? = nil

    public init(workspaceId: String, service: WorkspaceServiceProtocol = WorkspaceService()) {
        self.workspaceId = workspaceId
        self.service = service
    }

    public var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                StudioSectionHeader("Knowledge Q&A", meta: "Grounded in workspace claims")
                StudioCard {
                    HStack(spacing: 8) {
                        TextField("Ask about company claims or tech stack…", text: $qaQuery)
                            .textFieldStyle(.roundedBorder)
                        Button {
                            Task { await askQa() }
                        } label: {
                            if isAsking {
                                ProgressView()
                            } else {
                                Image(systemName: "paperplane.fill")
                            }
                        }
                        .disabled(isAsking || qaQuery.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }

                    if let qaError = qaError {
                        Text(qaError)
                            .font(.system(size: 12))
                            .foregroundColor(AppColors.notebookRustDeep)
                    }

                    if let result = qaResult {
                        Text(result.answer)
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.ink)
                        ForEach(result.citations) { cit in
                            Text("• \(cit.title ?? cit.url ?? "Source"): \(cit.snippet ?? "")")
                                .font(.system(size: 12))
                                .foregroundColor(AppColors.inkMuted)
                        }
                    }
                }

                StudioSectionHeader("Skill Matrix & Graph", meta: "\(nodes.count) skills · \(edgeCount) links")

                if isLoading {
                    HStack {
                        Spacer()
                        ProgressView()
                        Spacer()
                    }
                    .padding(.vertical, 24)
                } else if let error = errorMessage {
                    StudioCard {
                        Text(error)
                            .font(.system(size: 13))
                            .foregroundColor(AppColors.notebookRustDeep)
                    }
                } else if nodes.isEmpty {
                    StudioCard {
                        Text("No knowledge graph nodes generated yet.")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.inkMuted)
                    }
                } else {
                    ForEach(nodes, id: \.id) { node in
                        StudioCard {
                            HStack {
                                Text(node.name)
                                    .font(.system(size: 15, weight: .semibold))
                                    .foregroundColor(AppColors.ink)
                                Spacer()
                                StudioPill(text: node.category, foreground: AppColors.inkMuted, background: AppColors.paperRecessed)
                            }
                            if let desc = node.description, !desc.isEmpty {
                                Text(desc)
                                    .font(.system(size: 13))
                                    .foregroundColor(AppColors.inkMuted)
                            }
                        }
                    }
                }
            }
            .padding(16)
        }
        .background(AppColors.paper.ignoresSafeArea())
        .task {
            await loadKnowledge()
        }
    }

    private func loadKnowledge() async {
        isLoading = true
        errorMessage = nil
        do {
            let page = try await service.getWorkspaceKnowledge(id: workspaceId)
            nodes = page.nodes
            edgeCount = page.edges.count
        } catch {
            errorMessage = error.localizedDescription
        }
        isLoading = false
    }

    private func askQa() async {
        let trimmed = qaQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isAsking else { return }
        isAsking = true
        qaError = nil
        do {
            qaResult = try await service.askKnowledgeQa(id: workspaceId, query: trimmed)
        } catch {
            qaError = error.localizedDescription
        }
        isAsking = false
    }
}
