
import SwiftUI
import MensetsuContracts

public struct WorkspaceListView: View {
    @ObservedObject var authViewModel: AuthViewModel
    @StateObject private var viewModel = WorkspaceListViewModel()
    @State private var showingCreateSheet = false
    @State private var showingSettingsSheet = false
    @State private var selectedFilter: FilterOption = .all

    public enum FilterOption: String, CaseIterable, Identifiable {
        case all = "All"
        case ready = "Ready"
        case processing = "Processing"

        public var id: String { rawValue }
    }

    public init(authViewModel: AuthViewModel) {
        self.authViewModel = authViewModel
    }

    public var body: some View {
        NavigationView {
            ZStack {
                AppColors.paper.ignoresSafeArea()

                VStack(spacing: 0) {
                    filterSegment
                        .padding(.horizontal, 16)
                        .padding(.vertical, 8)
                        .background(AppColors.paperRaised)
                        .tint(AppColors.notebookTeal)

                    NotebookRule()
                    ledgerHeader

                    if let error = viewModel.errorMessage, !viewModel.workspaces.isEmpty {
                        inlineErrorBanner(error)
                    }

                    if viewModel.isLoading && viewModel.workspaces.isEmpty {
                        Spacer()
                        VStack(spacing: 10) {
                            ProgressView()
                                .tint(AppColors.notebookTeal)
                            Text("Loading workspaces...")
                                .font(.system(size: 13))
                                .foregroundColor(AppColors.inkMuted)
                        }
                        .accessibilityElement(children: .combine)
                        .accessibilityLabel("Loading workspaces")
                        .accessibilityIdentifier(AccessibilityID.workspaceLoadingIndicator)
                        Spacer()
                    } else if let error = viewModel.errorMessage, viewModel.workspaces.isEmpty {
                        Spacer()
                        emptyState(
                            icon: "exclamationmark.triangle",
                            eyebrow: "LEDGER / UNAVAILABLE",
                            title: "Failed to load workspaces",
                            message: error,
                            actionTitle: "Retry",
                            action: { Task { await viewModel.loadWorkspaces() } }
                        )
                        .accessibilityIdentifier(AccessibilityID.workspaceErrorBanner)
                        Spacer()
                    } else if filteredWorkspaces.isEmpty {
                        Spacer()
                        if viewModel.workspaces.isEmpty {
                            emptyState(
                                icon: "folder.badge.plus",
                                eyebrow: "LEDGER / EMPTY",
                                title: "No workspaces on file",
                                message: "Create an interview preparation workspace to open the first role-fit register.",
                                actionTitle: "Create Workspace",
                                action: { showingCreateSheet = true }
                            )
                        } else {
                            emptyState(
                                icon: "line.3.horizontal.decrease.circle",
                                eyebrow: "LEDGER / NO MATCH",
                                title: "No workspaces match this filter",
                                message: "\(viewModel.workspaces.count) workspaces are on file. Switch to All to inspect the complete ledger.",
                                actionTitle: "Show all workspaces",
                                action: { selectedFilter = .all }
                            )
                        }
                        Spacer()
                    } else {
                        List {
                            ForEach(Array(filteredWorkspaces.enumerated()), id: \.element.id) { index, ws in
                                NavigationLink(destination: WorkspaceDetailView(workspaceId: ws.id)) {
                                    workspaceRow(ws, index: index + 1)
                                }
                                .listRowBackground(AppColors.paperRaised)
                                .listRowSeparatorTint(AppColors.rule)
                                .accessibilityIdentifier(AccessibilityID.workspaceRow(id: ws.id))
                                .accessibilityHint("Opens the workspace overview")
                            }
                        }
                        .listStyle(InsetGroupedListStyle())
                        .refreshable {
                            await viewModel.loadWorkspaces()
                        }
                        .accessibilityIdentifier(AccessibilityID.workspaceList)
                    }
                }
            }
            .navigationTitle("Workspaces")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button(action: { showingSettingsSheet = true }) {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel("Settings")
                    .accessibilityIdentifier(AccessibilityID.openSettingsButton)
                }

                ToolbarItemGroup(placement: .navigationBarTrailing) {
                    Button(action: { showingCreateSheet = true }) {
                        Image(systemName: "plus")
                    }
                    .accessibilityLabel("New workspace")
                    .accessibilityIdentifier(AccessibilityID.openCreateWorkspaceButton)

                    Button(action: {
                        Task { await authViewModel.logout() }
                    }) {
                        Image(systemName: "rectangle.portrait.and.arrow.right")
                            .foregroundColor(AppColors.rose)
                    }
                    .accessibilityLabel("Log out")
                    .accessibilityIdentifier(AccessibilityID.logoutButton)
                }
            }
            .sheet(isPresented: $showingCreateSheet) {
                CreateWorkspaceSheet(onCreated: { newWs in
                    showingCreateSheet = false
                    Task { await viewModel.loadWorkspaces() }
                })
            }
            .sheet(isPresented: $showingSettingsSheet) {
                SettingsView(authViewModel: authViewModel)
            }
            .task {
                await viewModel.loadWorkspaces()
            }
        }
        .tint(AppColors.notebookTeal)
        .accessibilityIdentifier(AccessibilityID.workspaceListScreen)
    }

    private var ledgerHeader: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            NotebookLabel("Role-fit ledger")
            Spacer(minLength: 8)
            Text("\(filteredWorkspaces.count) ON FILE")
                .font(.system(size: 10, weight: .medium, design: .monospaced))
                .foregroundColor(AppColors.inkMuted)
                .accessibilityLabel("\(filteredWorkspaces.count) workspaces on file")
        }
        .padding(.horizontal, 16)
        .padding(.top, 10)
        .padding(.bottom, 8)
        .accessibilityElement(children: .combine)
    }

    private func inlineErrorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "wifi.exclamationmark")
                .foregroundColor(AppColors.notebookRust)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 12))
                .foregroundColor(AppColors.notebookRustDeep)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            Button("Retry") {
                Task { await viewModel.loadWorkspaces() }
            }
            .font(.system(size: 12, weight: .semibold))
            .foregroundColor(AppColors.notebookTeal)
            .frame(minWidth: 44, minHeight: 44)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
        .background(AppColors.notebookRustSoft)
        .accessibilityElement(children: .contain)
    }

    private func emptyState(
        icon: String,
        eyebrow: String,
        title: String,
        message: String,
        actionTitle: String,
        action: @escaping () -> Void
    ) -> some View {
        VStack(spacing: 12) {
            Image(systemName: icon)
                .font(.system(size: 38))
                .foregroundColor(AppColors.notebookTeal)
                .accessibilityHidden(true)
            NotebookLabel(eyebrow)
            Text(title)
                .font(.system(size: 20, weight: .semibold))
                .foregroundColor(AppColors.ink)
                .multilineTextAlignment(.center)
            Text(message)
                .font(.subheadline)
                .foregroundColor(AppColors.inkMuted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 32)
            Button(actionTitle, action: action)
                .buttonStyle(.borderedProminent)
                .tint(AppColors.notebookTeal)
                .frame(minHeight: 44)
        }
    }

    private var filterSegment: some View {
        Picker("Filter", selection: $selectedFilter) {
            ForEach(FilterOption.allCases) { filter in
                Text(filter.rawValue).tag(filter)
            }
        }
        .pickerStyle(SegmentedPickerStyle())
        .accessibilityLabel("Filter workspaces")
        .accessibilityIdentifier(AccessibilityID.workspaceFilterSegment)
    }

    private var filteredWorkspaces: [WorkspaceResponseDto] {
        viewModel.workspaces.filter { ws in
            switch selectedFilter {
            case .all:
                return true
            case .ready:
                return ws.status.rawValue.lowercased() == "ready" || ws.status.rawValue.lowercased() == "completed"
            case .processing:
                return ws.status.rawValue.lowercased() != "ready" && ws.status.rawValue.lowercased() != "completed"
            }
        }
    }

    private func workspaceRow(_ ws: WorkspaceResponseDto, index: Int) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 8) {
                Text(String(format: "%02d", index))
                    .font(.system(size: 11, weight: .semibold, design: .monospaced))
                    .foregroundColor(AppColors.notebookTeal)
                    .frame(width: 24, alignment: .leading)
                    .padding(.top, 2)
                    .accessibilityHidden(true)

                VStack(alignment: .leading, spacing: 3) {
                    Text(ws.companyName)
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                        .lineLimit(2)
                    Text(ws.roleTitle)
                        .font(.system(size: 14))
                        .foregroundColor(AppColors.inkMuted)
                        .lineLimit(2)
                }

                Spacer(minLength: 8)
                statusBadge(ws.status.rawValue)
            }

            HStack(spacing: 12) {
                NotebookLabel("Phase \(ws.currentPhase.rawValue)")
                Spacer(minLength: 8)
                Text("\(ws.progressPercent)% READY")
                    .font(.system(size: 11, weight: .medium, design: .monospaced))
                    .foregroundColor(AppColors.notebookTeal)
                    .accessibilityLabel("\(ws.progressPercent) percent ready")
            }
            .padding(.leading, 32)
        }
        .padding(.vertical, 6)
        .contentShape(Rectangle())
        .accessibilityElement(children: .contain)
    }

    private func statusBadge(_ status: String) -> some View {
        let tone = AppColors.statusTone(for: status)
        return NotebookStamp(text: status, foreground: tone.foreground, background: tone.background)
            .accessibilityLabel("Status \(status)")
    }
}

@MainActor
public final class WorkspaceListViewModel: ObservableObject {
    @Published public var workspaces: [WorkspaceResponseDto] = []
    @Published public var isLoading: Bool = false
    @Published public var errorMessage: String? = nil

    private let service: WorkspaceServiceProtocol

    public init(service: WorkspaceServiceProtocol = WorkspaceService()) {
        self.service = service
    }

    public func loadWorkspaces() async {
        isLoading = true
        errorMessage = nil
        do {
            workspaces = try await service.listWorkspaces()
        } catch {
            errorMessage = error.localizedDescription
        }
        isLoading = false
    }
}
