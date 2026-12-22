import SwiftUI

public struct ServerSetupView: View {
    @ObservedObject var authViewModel: AuthViewModel
    var onConfigured: (String) -> Void

    @State private var serverUrlInput: String = ""
    @State private var errorMessage: String? = nil
    @State private var isSaving: Bool = false

    public init(authViewModel: AuthViewModel, onConfigured: @escaping (String) -> Void) {
        self.authViewModel = authViewModel
        self.onConfigured = onConfigured
    }

    public var body: some View {
        NavigationView {
            ZStack {
                AppColors.paper.ignoresSafeArea()

                VStack(alignment: .leading, spacing: 20) {
                    header

                    VStack(alignment: .leading, spacing: 0) {
                        NotebookSectionHeader("01", "Server endpoint", meta: "Required")

                        NotebookLabel("Server URL", color: AppColors.inkMuted)
                            .padding(.top, 14)

                        TextField("https://api.example.com", text: $serverUrlInput)
                            .textFieldStyle(.plain)
                            .autocapitalization(.none)
                            .disableAutocorrection(true)
                            .keyboardType(.URL)
                            .font(.system(size: 15, design: .monospaced))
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
                            .accessibilityIdentifier(AccessibilityID.inputServerUrl)

                        Text("Use HTTPS for remote deployments. Loopback (http://localhost or http://127.0.0.1) is permitted for local development.")
                            .font(.system(size: 12))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                            .padding(.top, 8)

                        if let error = errorMessage {
                            errorBanner(error)
                                .padding(.top, 12)
                        }

                        if isSaving {
                            HStack(spacing: 8) {
                                ProgressView()
                                    .scaleEffect(0.8)
                                    .tint(AppColors.notebookTeal)
                                Text("Connecting to server…")
                                    .font(.system(size: 12, design: .monospaced))
                                    .foregroundColor(AppColors.inkMuted)
                            }
                            .frame(minHeight: 44)
                            .accessibilityElement(children: .combine)
                            .accessibilityLabel("Connecting to server")
                        }

                        Button(action: saveServer) {
                            HStack(spacing: 8) {
                                if isSaving {
                                    ProgressView()
                                        .scaleEffect(0.7)
                                }
                                Text(isSaving ? "Connecting…" : "Connect")
                                    .font(.system(size: 15, weight: .semibold, design: .monospaced))
                                    .foregroundColor(AppColors.paperRaised)
                            }
                            .frame(maxWidth: .infinity, minHeight: 44)
                            .background(AppColors.notebookTeal)
                            .cornerRadius(2)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .disabled(isSaving || serverUrlInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        .opacity((isSaving || serverUrlInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) ? 0.6 : 1.0)
                        .padding(.top, 16)
                        .accessibilityLabel(isSaving ? "Connecting to server" : "Connect to server")
                        .accessibilityIdentifier(AccessibilityID.buttonSaveServerUrl)
                    }
                    .padding(16)
                    .background(AppColors.paperRaised)
                    .cornerRadius(2)
                    .overlay(
                        RoundedRectangle(cornerRadius: 2)
                            .stroke(AppColors.rule, lineWidth: 1)
                    )

                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 20)
                .padding(.top, 28)
            }
            .navigationBarHidden(true)
        }
        .tint(AppColors.notebookTeal)
        .accessibilityIdentifier(AccessibilityID.serverSetupScreen)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            NotebookLabel("Endpoint register / server")

            Text("Connect Server")
                .font(.system(size: 26, weight: .semibold))
                .foregroundColor(AppColors.ink)

            Text("Enter the base URL of your self-hosted Rust API to get started.")
                .font(.system(size: 14))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)

            NotebookRule()
                .padding(.top, 2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func errorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.circle.fill")
                .font(.system(size: 13))
                .foregroundColor(AppColors.notebookRust)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppColors.notebookRustDeep)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .background(AppColors.notebookRustSoft)
        .overlay(alignment: .leading) {
            Rectangle()
                .fill(AppColors.notebookRust)
                .frame(width: 2)
                .accessibilityHidden(true)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Error: \(message)")
        .accessibilityIdentifier(AccessibilityID.serverUrlErrorMessage)
    }

    private func saveServer() {
        errorMessage = nil
        do {
            let validated = try AppConfig.normalizeAndValidateUrl(serverUrlInput)
            isSaving = true
            Task {
                defer { isSaving = false }
                do {
                    try await authViewModel.resetSessionForServerChange(newServerUrl: validated)
                    try AppConfig.saveServerUrl(validated)
                    onConfigured(validated)
                } catch {
                    errorMessage = "Failed to clear existing credentials: \(error.localizedDescription)"
                }
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}
