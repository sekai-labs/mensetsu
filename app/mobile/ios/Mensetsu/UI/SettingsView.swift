import SwiftUI
import MensetsuContracts

public enum SettingsTab: String, CaseIterable, Identifiable {
    case providers = "Providers"
    case profile = "Profile"
    case tokenUsage = "Token Usage"

    public var id: String { rawValue }
}

public struct SettingsView: View {
    @Environment(\.presentationMode) var presentationMode
    @ObservedObject var authViewModel: AuthViewModel
    @StateObject private var viewModel = SettingsViewModel()
    @State private var selectedTab: SettingsTab = .providers
    @State private var serverUrlInput: String = AppConfig.savedServerUrl ?? AppConfig.apiBaseUrl
    @State private var serverUrlError: String? = nil
    @State private var serverSaveSuccess: Bool = false
    @State private var isSavingServer: Bool = false

    public init(authViewModel: AuthViewModel) {
        self.authViewModel = authViewModel
    }

    public var body: some View {
        NavigationView {
            VStack(spacing: 0) {
                Picker("Settings Section", selection: $selectedTab) {
                    ForEach(SettingsTab.allCases) { tab in
                        Text(tab.rawValue).tag(tab)
                    }
                }
                .pickerStyle(.segmented)
                .tint(AppColors.notebookTeal)
                .frame(minHeight: 44)
                .padding(.horizontal, 20)
                .padding(.vertical, 10)
                .background(AppColors.paperRaised)
                .accessibilityLabel("Settings section")

                NotebookRule()

                switch selectedTab {
                case .providers:
                    providersView
                case .profile:
                    profileAndRoutingView
                case .tokenUsage:
                    tokenUsageView
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") {
                        presentationMode.wrappedValue.dismiss()
                    }
                    .accessibilityLabel("Close settings")
                    .accessibilityIdentifier(AccessibilityID.settingsDoneButton)
                }
            }
            .task {
                if case .authenticated = authViewModel.authState {
                    await viewModel.loadSettings()
                    await viewModel.loadProfileAndRouting()
                    await viewModel.loadTokenUsage()
                }
            }
        }
        .tint(AppColors.notebookTeal)
        .background(AppColors.paper.ignoresSafeArea())
        .accessibilityIdentifier(AccessibilityID.settingsScreen)
    }

    private var profileAndRoutingView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                StudioSectionHeader("Candidate Profile")
                StudioCard {
                    TextField("Target role", text: $viewModel.targetRole)
                        .textFieldStyle(.roundedBorder)
                    TextField("Location", text: $viewModel.location)
                        .textFieldStyle(.roundedBorder)
                    TextField("LinkedIn URL", text: $viewModel.linkedinUrl)
                        .textFieldStyle(.roundedBorder)
                    TextField("GitHub URL", text: $viewModel.githubUrl)
                        .textFieldStyle(.roundedBorder)
                    Button {
                        Task { await viewModel.saveProfile() }
                    } label: {
                        Text(viewModel.isSavingProfile ? "Saving…" : "Save Profile")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(AppColors.studioBrand)
                    .disabled(viewModel.isSavingProfile)
                }

                StudioSectionHeader("Model Routing", meta: "\(viewModel.routingSlots.count) slots")
                if viewModel.routingSlots.isEmpty {
                    StudioCard {
                        Text("Using default provider routing.")
                            .font(.system(size: 13))
                            .foregroundColor(AppColors.inkMuted)
                    }
                } else {
                    ForEach(Array(viewModel.routingSlots.keys.sorted()), id: \.self) { slot in
                        if let cfg = viewModel.routingSlots[slot] {
                            StudioCard {
                                HStack {
                                    Text(slot)
                                        .font(.system(size: 14, weight: .semibold))
                                        .foregroundColor(AppColors.ink)
                                    Spacer()
                                    StudioPill(
                                        text: cfg.primary.providerKey,
                                        foreground: AppColors.notebookTealDeep,
                                        background: AppColors.notebookTealSoft
                                    )
                                }
                                Text(cfg.primary.model)
                                    .font(.system(size: 12, design: .monospaced))
                                    .foregroundColor(AppColors.inkMuted)
                            }
                        }
                    }
                }
            }
            .padding(20)
        }
    }

    private var providersView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(alignment: .leading, spacing: 6) {
                    NotebookLabel("Settings register / providers")
                    Text("Configure the API endpoint and external model keys. Secrets are stored masked.")
                        .font(.system(size: 13))
                        .foregroundColor(AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }

                serverEndpointSection

                if case .authenticated = authViewModel.authState {
                    providersSection
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        NotebookLabel("Provider keys / signed out", color: AppColors.inkMuted)
                        Text("Sign in to configure LLM provider keys.")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(.vertical, 8)
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .background(AppColors.paper.ignoresSafeArea())
    }

    private var serverEndpointSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("01", "API server endpoint", meta: "Session resets")

            Text("Base URL of your self-hosted Rust API. Changing the server signs out the active session.")
                .font(.system(size: 12))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.vertical, 10)

            NotebookLabel("Server URL", color: AppColors.inkMuted)

            TextField("https://api.example.com", text: $serverUrlInput)
                .textFieldStyle(.plain)
                .autocapitalization(.none)
                .disableAutocorrection(true)
                .keyboardType(.URL)
                .font(.system(size: 14, design: .monospaced))
                .foregroundColor(AppColors.ink)
                .padding(.horizontal, 12)
                .frame(minHeight: 44)
                .background(AppColors.paperRecessed)
                .cornerRadius(2)
                .overlay(
                    RoundedRectangle(cornerRadius: 2)
                        .stroke(AppColors.rule, lineWidth: 1)
                )
                .padding(.top, 5)
                .accessibilityLabel("Server URL")
                .accessibilityIdentifier(AccessibilityID.settingsServerUrlInput)

            if let error = serverUrlError {
                inlineMessage(error, color: AppColors.notebookRust, identifier: AccessibilityID.serverUrlErrorMessage)
                    .padding(.top, 10)
            } else if serverSaveSuccess {
                HStack(spacing: 6) {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.system(size: 12))
                        .foregroundColor(AppColors.notebookTeal)
                        .accessibilityHidden(true)
                    Text("Server updated. Session reset.")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(AppColors.notebookTealDeep)
                }
                .padding(.top, 10)
                .accessibilityLabel("Server updated. Session reset.")
            }

            Button(action: saveServerEndpoint) {
                HStack(spacing: 8) {
                    if isSavingServer {
                        ProgressView()
                            .scaleEffect(0.7)
                    }
                    Text(isSavingServer ? "Saving…" : "Save Server URL")
                        .font(.system(size: 14, weight: .semibold, design: .monospaced))
                        .foregroundColor(AppColors.paperRaised)
                }
                .frame(maxWidth: .infinity, minHeight: 44)
                .background(AppColors.notebookTeal)
                .cornerRadius(2)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(isSavingServer)
            .opacity(isSavingServer ? 0.6 : 1.0)
            .padding(.top, 12)
            .accessibilityLabel(isSavingServer ? "Saving server URL" : "Save server URL")
            .accessibilityIdentifier(AccessibilityID.settingsSaveServerUrlButton)
        }
    }

    private var providersSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader(
                "02",
                "LLM provider keys",
                meta: "\(viewModel.configs.count) configured"
            )

            Text("Configure API keys for external intelligence models. Keys are securely stored and masked.")
                .font(.system(size: 12))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.vertical, 10)

            if viewModel.isLoading && viewModel.configs.isEmpty {
                HStack(spacing: 8) {
                    ProgressView()
                        .scaleEffect(0.8)
                        .tint(AppColors.notebookTeal)
                        .accessibilityIdentifier(AccessibilityID.settingsLoadingIndicator)
                    Text("Loading provider settings…")
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundColor(AppColors.inkMuted)
                }
                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .accessibilityElement(children: .contain)
                .accessibilityLabel("Loading provider settings")
            } else if let error = viewModel.errorMessage, viewModel.configs.isEmpty {
                inlineErrorBanner(error)
                    .accessibilityIdentifier(AccessibilityID.settingsErrorBanner)
            } else {
                if let error = viewModel.errorMessage {
                    inlineErrorBanner(error)
                        .accessibilityIdentifier(AccessibilityID.settingsErrorBanner)
                        .padding(.bottom, 10)
                }

                if viewModel.configs.isEmpty {
                    Text("No provider settings available.")
                        .font(.system(size: 13))
                        .foregroundColor(AppColors.inkMuted)
                        .padding(.vertical, 10)
                } else {
                    ForEach($viewModel.configs, id: \.provider) { $config in
                        ProviderConfigRow(config: $config, onSave: { key in
                            Task { await viewModel.saveKey(provider: config.provider, key: key) }
                        })
                        .accessibilityIdentifier(AccessibilityID.providerRow(provider: config.provider))
                        NotebookRule()
                    }
                }
            }
        }
        .accessibilityIdentifier(AccessibilityID.llmProvidersList)
    }

    private var tokenUsageView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                if case .authenticated = authViewModel.authState {
                    VStack(alignment: .leading, spacing: 6) {
                        NotebookLabel("Usage register / token accounting")
                        Text("Request totals and history recorded from provider responses.")
                            .font(.system(size: 13))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    usageTotalsSection
                    requestHistorySection
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        NotebookLabel("Usage register / signed out", color: AppColors.inkMuted)
                        Text("Sign in to view token usage analytics.")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(.vertical, 8)
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .background(AppColors.paper.ignoresSafeArea())
    }

    private var usageTotalsSection: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("01", "Usage totals", meta: "All recorded requests")

            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text("Per-model-request totals from recorded provider responses.")
                    .font(.system(size: 12))
                    .foregroundColor(AppColors.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)

                Spacer(minLength: 8)

                Button(action: {
                    Task { await viewModel.loadTokenUsage() }
                }) {
                    HStack(spacing: 5) {
                        if viewModel.isTokenUsageLoading {
                            ProgressView()
                                .scaleEffect(0.7)
                        } else {
                            Image(systemName: "arrow.clockwise")
                                .font(.system(size: 11))
                                .accessibilityHidden(true)
                        }
                        Text("Refresh")
                            .font(.system(size: 11, weight: .semibold, design: .monospaced))
                    }
                    .foregroundColor(AppColors.notebookTeal)
                    .padding(.horizontal, 10)
                    .frame(minHeight: 44)
                    .background(AppColors.paperRecessed)
                    .cornerRadius(2)
                    .overlay(
                        RoundedRectangle(cornerRadius: 2)
                            .stroke(AppColors.rule, lineWidth: 1)
                    )
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(viewModel.isTokenUsageLoading || viewModel.isLoadingOlder)
                .accessibilityLabel(viewModel.isTokenUsageLoading ? "Refreshing token usage" : "Refresh token usage")
            }
            .padding(.vertical, 10)

            let totals = viewModel.tokenUsage?.totals
            let columns = [
                GridItem(.flexible(), spacing: 8),
                GridItem(.flexible(), spacing: 8)
            ]
            LazyVGrid(columns: columns, spacing: 8) {
                kpiMetricCard(title: "REQUESTS", value: formatNumber(totals?.requestCount ?? 0), isAccent: false)
                kpiMetricCard(title: "INPUT TOKENS", value: formatNumber(totals?.inputTokens ?? 0), isAccent: false)
                kpiMetricCard(title: "OUTPUT TOKENS", value: formatNumber(totals?.outputTokens ?? 0), isAccent: false)
                kpiMetricCard(title: "ALL TOKENS", value: formatNumber(totals?.totalTokens ?? 0), isAccent: true)
            }
            .accessibilityLabel("Token usage totals")
        }
    }

    private var requestHistorySection: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("02", "Request history", meta: "Newest first")

            if viewModel.isTokenUsageLoading && viewModel.tokenUsage == nil {
                HStack(spacing: 8) {
                    ProgressView()
                        .scaleEffect(0.8)
                        .tint(AppColors.notebookTeal)
                    Text("Loading token usage…")
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundColor(AppColors.inkMuted)
                }
                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .padding(.vertical, 8)
                .accessibilityElement(children: .contain)
                .accessibilityLabel("Loading token usage")
            } else if let error = viewModel.tokenUsageError, viewModel.tokenUsage == nil {
                inlineErrorBanner(error)
                    .padding(.vertical, 8)
            } else {
                if let error = viewModel.tokenUsageError {
                    inlineErrorBanner(error)
                        .padding(.vertical, 8)
                }

                let rows = (viewModel.tokenUsage?.items ?? []) + viewModel.olderRows
                if rows.isEmpty {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("No model request usage has been recorded yet.")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.ink)
                        Text("Requests appear here once a provider response is recorded.")
                            .font(.system(size: 12))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(.vertical, 14)
                } else {
                    ForEach(rows, id: \.id) { item in
                        TokenUsageRowView(item: item)
                        NotebookRule()
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("\(rows.count) requests loaded; aggregate covers \(formatNumber(viewModel.tokenUsage?.totals.requestCount ?? 0)).")
                            .font(.system(size: 11, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)

                        if let olderError = viewModel.olderError {
                            Text(olderError)
                                .font(.system(size: 12))
                                .foregroundColor(AppColors.notebookRustDeep)
                        }

                        if viewModel.tokenUsage?.nextCursor != nil {
                            Button(action: {
                                Task { await viewModel.loadOlderTokenUsage() }
                            }) {
                                HStack(spacing: 8) {
                                    if viewModel.isLoadingOlder {
                                        ProgressView()
                                            .scaleEffect(0.8)
                                    }
                                    Text(viewModel.isLoadingOlder ? "Loading older requests…" : "Load older requests")
                                        .font(.system(size: 12, weight: .semibold, design: .monospaced))
                                        .foregroundColor(AppColors.notebookTeal)
                                }
                                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .disabled(viewModel.isLoadingOlder || viewModel.isTokenUsageLoading)
                            .accessibilityLabel(viewModel.isLoadingOlder ? "Loading older requests" : "Load older requests")
                        }
                    }
                    .padding(.vertical, 10)
                }
            }
        }
    }

    private func kpiMetricCard(title: String, value: String, isAccent: Bool) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            NotebookLabel(title, color: AppColors.inkMuted)
            Text(value)
                .font(.system(size: 17, weight: .semibold, design: .monospaced))
                .foregroundColor(isAccent ? AppColors.notebookTeal : AppColors.ink)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(AppColors.paperRaised)
        .cornerRadius(2)
        .overlay(
            RoundedRectangle(cornerRadius: 2)
                .stroke(AppColors.rule, lineWidth: 1)
        )
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(title): \(value)")
    }

    private func inlineMessage(_ message: String, color: Color, identifier: String) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.system(size: 12))
                .foregroundColor(color)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppColors.notebookRustDeep)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Error: \(message)")
        .accessibilityIdentifier(identifier)
    }

    private func inlineErrorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.system(size: 12))
                .foregroundColor(AppColors.notebookRust)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppColors.notebookRustDeep)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            Button("Retry") {
                Task { await viewModel.loadSettings() }
            }
            .font(.system(size: 12, weight: .semibold))
            .foregroundColor(AppColors.notebookTeal)
            .frame(minWidth: 44, minHeight: 44)
            .accessibilityLabel("Retry loading provider settings")
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 4)
        .background(AppColors.notebookRustSoft)
        .overlay(alignment: .leading) {
            Rectangle()
                .fill(AppColors.notebookRust)
                .frame(width: 2)
                .accessibilityHidden(true)
        }
        .accessibilityElement(children: .contain)
    }

    private func saveServerEndpoint() {
        serverUrlError = nil
        serverSaveSuccess = false
        do {
            let validated = try AppConfig.normalizeAndValidateUrl(serverUrlInput)
            isSavingServer = true
            Task {
                defer { isSavingServer = false }
                do {
                    try await authViewModel.resetSessionForServerChange(newServerUrl: validated)
                    try AppConfig.saveServerUrl(validated)
                    serverUrlInput = validated
                    serverSaveSuccess = true
                    presentationMode.wrappedValue.dismiss()
                } catch {
                    serverUrlError = "Failed to reset session: \(error.localizedDescription)"
                }
            }
        } catch {
            serverUrlError = error.localizedDescription
        }
    }
}

public struct ProviderConfigRow: View {
    @Binding var config: LlmConfigItemDto
    var onSave: (String) -> Void

    @State private var inputKey: String = ""
    @State private var isEditing: Bool = false

    public var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(config.provider.uppercased())
                    .font(.system(size: 13, weight: .semibold, design: .monospaced))
                    .foregroundColor(AppColors.ink)
                Spacer(minLength: 8)
                if config.hasKey {
                    NotebookStamp(
                        text: "Configured",
                        foreground: AppColors.notebookTealDeep,
                        background: AppColors.notebookTealSoft
                    )
                    .accessibilityLabel("Configured")
                } else {
                    NotebookStamp(
                        text: "No key",
                        foreground: AppColors.notebookNeutral,
                        background: AppColors.notebookNeutralSoft
                    )
                    .accessibilityLabel("No key")
                }
            }

            if let masked = config.maskedKey, !isEditing {
                Text(masked)
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundColor(AppColors.inkMuted)
                    .lineLimit(1)
                    .truncationMode(.middle)
            }

            if isEditing {
                VStack(alignment: .leading, spacing: 8) {
                    SecureField("Enter API Key (sk-...)", text: $inputKey)
                        .textFieldStyle(.plain)
                        .font(.system(size: 14, design: .monospaced))
                        .foregroundColor(AppColors.ink)
                        .padding(.horizontal, 12)
                        .frame(minHeight: 44)
                        .background(AppColors.paperRecessed)
                        .cornerRadius(2)
                        .overlay(
                            RoundedRectangle(cornerRadius: 2)
                                .stroke(AppColors.rule, lineWidth: 1)
                        )
                        .accessibilityLabel("\(config.provider) API key")
                        .accessibilityIdentifier(AccessibilityID.providerKeyField(provider: config.provider))

                    HStack(spacing: 8) {
                        Button("Save") {
                            let trimmed = inputKey.trimmingCharacters(in: .whitespaces)
                            if !trimmed.isEmpty {
                                onSave(trimmed)
                                isEditing = false
                                inputKey = ""
                            }
                        }
                        .font(.system(size: 12, weight: .semibold, design: .monospaced))
                        .foregroundColor(AppColors.paperRaised)
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .background(AppColors.notebookTeal)
                        .cornerRadius(2)
                        .buttonStyle(.plain)
                        .disabled(inputKey.trimmingCharacters(in: .whitespaces).isEmpty)
                        .opacity(inputKey.trimmingCharacters(in: .whitespaces).isEmpty ? 0.6 : 1.0)
                        .accessibilityLabel("Save \(config.provider) API key")
                        .accessibilityIdentifier(AccessibilityID.providerSaveButton(provider: config.provider))

                        Button("Cancel") {
                            isEditing = false
                            inputKey = ""
                        }
                        .font(.system(size: 12, weight: .medium, design: .monospaced))
                        .foregroundColor(AppColors.inkMuted)
                        .frame(minWidth: 44, minHeight: 44)
                        .buttonStyle(.plain)
                        .accessibilityLabel("Cancel editing \(config.provider) API key")
                    }
                }
            } else {
                Button(action: { isEditing = true }) {
                    HStack(spacing: 4) {
                        Text(config.hasKey ? "Update Key" : "Add Key")
                            .font(.system(size: 12, weight: .semibold, design: .monospaced))
                        Image(systemName: "chevron.right")
                            .font(.system(size: 10, weight: .semibold))
                            .accessibilityHidden(true)
                    }
                    .foregroundColor(AppColors.notebookTeal)
                    .frame(minHeight: 44, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(config.hasKey ? "Update \(config.provider) API key" : "Add \(config.provider) API key")
            }
        }
        .padding(.vertical, 8)
        .accessibilityElement(children: .contain)
    }
}

public struct TokenUsageRowView: View {
    let item: TokenUsageRowDto

    public var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(item.modelName)
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundColor(AppColors.ink)
                    .lineLimit(1)
                Spacer(minLength: 8)
                Text("\(formatNumber(item.totalTokens)) tok")
                    .font(.system(size: 12, weight: .bold, design: .monospaced))
                    .foregroundColor(AppColors.notebookTeal)
                    .accessibilityLabel("\(formatNumber(item.totalTokens)) total tokens")
            }

            HStack(spacing: 8) {
                NotebookLabel(item.modelProvider, color: AppColors.inkMuted)
                Text(item.agentId)
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundColor(AppColors.inkMuted)
                    .lineLimit(1)
                    .truncationMode(.middle)
                Spacer(minLength: 8)
                Text("IN \(formatNumber(item.inputTokens)) · OUT \(formatNumber(item.outputTokens))")
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundColor(AppColors.inkMuted)
            }

            Text(formatTimestamp(item.timestamp))
                .font(.system(size: 10, design: .monospaced))
                .foregroundColor(AppColors.inkMuted)
        }
        .padding(.vertical, 10)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(item.modelName), \(item.modelProvider), \(formatNumber(item.totalTokens)) total tokens, \(formatTimestamp(item.timestamp))")
    }
}

@MainActor
public final class SettingsViewModel: ObservableObject {
    @Published public var configs: [LlmConfigItemDto] = []
    @Published public var isLoading: Bool = false
    @Published public var errorMessage: String? = nil

    @Published public var tokenUsage: TokenUsageResponseDto? = nil
    @Published public var olderRows: [TokenUsageRowDto] = []
    @Published public var isTokenUsageLoading: Bool = false
    @Published public var tokenUsageError: String? = nil
    @Published public var isLoadingOlder: Bool = false
    @Published public var olderError: String? = nil

    @Published public var targetRole: String = ""
    @Published public var location: String = ""
    @Published public var linkedinUrl: String = ""
    @Published public var githubUrl: String = ""
    @Published public var isSavingProfile: Bool = false
    @Published public var routingSlots: [String: ModelRoutingConfigDto] = [:]

    private let service: WorkspaceServiceProtocol

    public init(service: WorkspaceServiceProtocol = WorkspaceService()) {
        self.service = service
    }

    public func loadSettings() async {
        isLoading = true
        errorMessage = nil
        do {
            configs = try await service.getLlmSettings()
        } catch {
            errorMessage = error.localizedDescription
        }
        isLoading = false
    }

    public func loadProfileAndRouting() async {
        if let profile = try? await service.getCandidateProfile() {
            targetRole = profile.targetRole ?? ""
            location = profile.location ?? ""
            linkedinUrl = profile.linkedinUrl ?? ""
            githubUrl = profile.githubUrl ?? ""
        }
        if let routing = try? await service.getUserRouting() {
            routingSlots = routing.slots
        }
    }

    public func saveProfile() async {
        isSavingProfile = true
        defer { isSavingProfile = false }
        let req = UpdateCandidateProfileRequestDto(
            excludedKeywords: [],
            githubUrl: githubUrl.trimmingCharacters(in: .whitespaces).isEmpty ? nil : githubUrl.trimmingCharacters(in: .whitespaces),
            linkedinUrl: linkedinUrl.trimmingCharacters(in: .whitespaces).isEmpty ? nil : linkedinUrl.trimmingCharacters(in: .whitespaces),
            location: location.trimmingCharacters(in: .whitespaces).isEmpty ? nil : location.trimmingCharacters(in: .whitespaces),
            requiredKeywords: [],
            targetLocations: [],
            targetRole: targetRole.trimmingCharacters(in: .whitespaces).isEmpty ? nil : targetRole.trimmingCharacters(in: .whitespaces)
        )
        _ = try? await service.updateCandidateProfile(request: req)
    }

    public func saveKey(provider: String, key: String) async {
        do {
            let updated = try await service.updateLlmSetting(provider: provider, apiKey: key, isShared: false)
            configs = configs.map { item in
                if item.provider == provider {
                    return updated
                }
                return item
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    public func loadTokenUsage() async {
        guard !isTokenUsageLoading, !isLoadingOlder else { return }
        isTokenUsageLoading = true
        tokenUsageError = nil
        olderRows = []
        olderError = nil
        do {
            let res: TokenUsageResponseDto = try await NetworkClient.shared.executeWithAuthRetry { _ in
                try await withCheckedThrowingContinuation { continuation in
                    TokenUsageAPI.userTokenUsage { data, error in
                        if let error = error {
                            continuation.resume(throwing: error)
                        } else if let data = data {
                            continuation.resume(returning: data)
                        } else {
                            continuation.resume(throwing: APIError.invalidResponse)
                        }
                    }
                }
            }
            tokenUsage = res
        } catch {
            tokenUsageError = error.localizedDescription
        }
        isTokenUsageLoading = false
    }

    public func loadOlderTokenUsage() async {
        guard !isTokenUsageLoading, let cursor = tokenUsage?.nextCursor, !isLoadingOlder else { return }
        isLoadingOlder = true
        olderError = nil
        do {
            let page: TokenUsageResponseDto = try await NetworkClient.shared.executeWithAuthRetry { _ in
                try await withCheckedThrowingContinuation { continuation in
                    TokenUsageAPI.userTokenUsage(
                        beforeTimestamp: cursor.beforeTimestamp,
                        beforeEventId: cursor.beforeEventId
                    ) { data, error in
                        if let error = error {
                            continuation.resume(throwing: error)
                        } else if let data = data {
                            continuation.resume(returning: data)
                        } else {
                            continuation.resume(throwing: APIError.invalidResponse)
                        }
                    }
                }
            }
            olderRows.append(contentsOf: page.items)
            if let current = tokenUsage {
                tokenUsage = TokenUsageResponseDto(
                    items: current.items,
                    nextCursor: page.nextCursor,
                    totals: page.totals
                )
            }
        } catch {
            olderError = "Older requests could not be loaded."
        }
        isLoadingOlder = false
    }
}

private func formatNumber(_ value: Int64) -> String {
    let formatter = NumberFormatter()
    formatter.numberStyle = .decimal
    return formatter.string(from: NSNumber(value: value)) ?? "\(value)"
}

private func formatTimestamp(_ isoString: String) -> String {
    let iso = ISO8601DateFormatter()
    iso.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    var date = iso.date(from: isoString)
    if date == nil {
        iso.formatOptions = [.withInternetDateTime]
        date = iso.date(from: isoString)
    }
    if let date = date {
        let df = DateFormatter()
        df.dateStyle = .short
        df.timeStyle = .short
        return df.string(from: date)
    }
    if isoString.count >= 16 {
        let start = isoString.index(isoString.startIndex, offsetBy: 5)
        let end = isoString.index(isoString.startIndex, offsetBy: 16)
        return String(isoString[start..<end]).replacingOccurrences(of: "T", with: " ")
    }
    return isoString
}
