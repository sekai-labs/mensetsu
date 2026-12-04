import SwiftUI

public struct AuthView: View {
    @ObservedObject var viewModel: AuthViewModel

    @State private var isRegisterMode = false
    @State private var name = ""
    @State private var email = ""
    @State private var password = ""
    @State private var twoFaCode = ""
    @State private var showingServerSettings = false
    public init(viewModel: AuthViewModel) {
        self.viewModel = viewModel
    }

    public var body: some View {
        NavigationView {
            ZStack {
                AppColors.paper.ignoresSafeArea()

                VStack(spacing: 20) {
                    header

                    if case .requires2FA(let tempToken) = viewModel.authState {
                        twoFaChallengeView(tempToken: tempToken)
                    } else {
                        authFormCard
                    }

                    serverEndpointButton

                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 20)
                .padding(.top, 28)

                if viewModel.isLoading {
                    Color.black.opacity(0.12).ignoresSafeArea()
                    VStack(spacing: 10) {
                        ProgressView()
                            .progressViewStyle(CircularProgressViewStyle())
                            .tint(AppColors.notebookTeal)
                            .scaleEffect(1.2)
                            .accessibilityLabel(isRegisterMode ? "Creating account" : "Authenticating")
                            .accessibilityIdentifier(AccessibilityID.authLoadingIndicator)
                        Text(isRegisterMode ? "Creating account…" : "Authenticating…")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                            .accessibilityHidden(true)
                    }
                    .padding(20)
                    .background(AppColors.paperRaised)
                    .cornerRadius(2)
                    .overlay(
                        RoundedRectangle(cornerRadius: 2)
                            .stroke(AppColors.rule, lineWidth: 1)
                    )
                }
            }
            .sheet(isPresented: $showingServerSettings) {
                SettingsView(authViewModel: viewModel)
            }
            .navigationBarHidden(true)
        }
        .tint(AppColors.notebookTeal)
        .accessibilityIdentifier(AccessibilityID.authScreen)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                NotebookLabel("Access ledger / sign in")
                Spacer(minLength: 8)
                Image(systemName: "book.closed")
                    .font(.system(size: 14, weight: .semibold))
                    .foregroundColor(AppColors.notebookTeal)
                    .accessibilityHidden(true)
            }

            Text("Mensetsu")
                .font(.system(size: 30, weight: .semibold))
                .foregroundColor(AppColors.ink)

            Text("Evidence-backed interview preparation platform")
                .font(.system(size: 14))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)

            NotebookRule()
                .padding(.top, 2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var authFormCard: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader(
                "01",
                isRegisterMode ? "Create account" : "Sign in",
                meta: "Credentials"
            )

            Picker("Mode", selection: $isRegisterMode) {
                Text("Login").tag(false)
                    .accessibilityIdentifier(AccessibilityID.authLoginTab)
                Text("Register").tag(true)
                    .accessibilityIdentifier(AccessibilityID.authRegisterTab)
            }
            .pickerStyle(SegmentedPickerStyle())
            .tint(AppColors.notebookTeal)
            .frame(minHeight: 44)
            .padding(.vertical, 12)
            .accessibilityLabel("Authentication mode")
            .accessibilityIdentifier(AccessibilityID.authModeSegment)

            if let error = viewModel.errorMessage {
                errorBanner(error, identifier: AccessibilityID.authErrorBanner)
                    .padding(.bottom, 12)
            }

            VStack(alignment: .leading, spacing: 12) {
                if isRegisterMode {
                    labeledField("Full name") {
                        TextField("Full Name", text: $name)
                            .textContentType(.name)
                            .autocapitalization(.words)
                            .accessibilityLabel("Full name")
                            .accessibilityIdentifier(AccessibilityID.nameField)
                    }
                }

                labeledField("Email address") {
                    TextField("Email Address", text: $email)
                        .keyboardType(.emailAddress)
                        .autocapitalization(.none)
                        .disableAutocorrection(true)
                        .accessibilityLabel("Email address")
                        .accessibilityIdentifier(AccessibilityID.emailField)
                }

                labeledField("Password") {
                    SecureField("Password", text: $password)
                        .textContentType(isRegisterMode ? .newPassword : .password)
                        .accessibilityLabel("Password")
                        .accessibilityIdentifier(AccessibilityID.passwordField)
                }
            }

            Button(action: {
                Task {
                    if isRegisterMode {
                        await viewModel.register(name: name, email: email, password: password)
                    } else {
                        await viewModel.login(email: email, password: password)
                    }
                }
            }) {
                HStack {
                    Spacer()
                    Text(isRegisterMode ? "Create Account" : "Sign In")
                        .font(.system(size: 15, weight: .semibold, design: .monospaced))
                        .foregroundColor(AppColors.paperRaised)
                    Spacer()
                }
                .frame(minHeight: 44)
                .background(AppColors.notebookTeal)
                .cornerRadius(2)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(viewModel.isLoading || email.isEmpty || password.isEmpty || (isRegisterMode && name.isEmpty))
            .opacity((email.isEmpty || password.isEmpty || (isRegisterMode && name.isEmpty)) ? 0.6 : 1.0)
            .padding(.top, 16)
            .accessibilityLabel(isRegisterMode ? "Create account" : "Sign in")
            .accessibilityIdentifier(isRegisterMode ? AccessibilityID.registerButton : AccessibilityID.loginButton)
        }
        .padding(16)
        .background(AppColors.paperRaised)
        .cornerRadius(2)
        .overlay(
            RoundedRectangle(cornerRadius: 2)
                .stroke(AppColors.rule, lineWidth: 1)
        )
    }

    private func twoFaChallengeView(tempToken: String) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("02", "Two-Factor Authentication", meta: "6 digits")

            Text("Enter the 6-digit TOTP code from your authenticator app.")
                .font(.system(size: 13))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.vertical, 12)

            if let error = viewModel.errorMessage {
                errorBanner(error, identifier: AccessibilityID.twoFaErrorBanner)
                    .padding(.bottom, 12)
            }

            labeledField("Verification code") {
                TextField("6-digit code", text: $twoFaCode)
                    .keyboardType(.numberPad)
                    .font(.system(size: 20, weight: .semibold, design: .monospaced))
                    .multilineTextAlignment(.center)
                    .accessibilityLabel("Six-digit verification code")
                    .accessibilityIdentifier(AccessibilityID.twoFaCodeField)
            }

            Button(action: {
                Task {
                    await viewModel.verify2FA(code: twoFaCode, tempToken: tempToken)
                }
            }) {
                HStack {
                    Spacer()
                    Text("Verify & Continue")
                        .font(.system(size: 15, weight: .semibold, design: .monospaced))
                        .foregroundColor(AppColors.paperRaised)
                    Spacer()
                }
                .frame(minHeight: 44)
                .background(AppColors.notebookTeal)
                .cornerRadius(2)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(twoFaCode.count < 6 || viewModel.isLoading)
            .opacity(twoFaCode.count < 6 ? 0.6 : 1.0)
            .padding(.top, 16)
            .accessibilityLabel("Verify code and continue")
            .accessibilityIdentifier(AccessibilityID.twoFaVerifyButton)

            Button("Back to Login") {
                viewModel.cancel2FA()
            }
            .font(.system(size: 13, weight: .medium, design: .monospaced))
            .foregroundColor(AppColors.notebookTeal)
            .frame(minHeight: 44)
            .padding(.top, 4)
            .accessibilityLabel("Back to sign in")
        }
        .padding(16)
        .background(AppColors.paperRaised)
        .cornerRadius(2)
        .overlay(
            RoundedRectangle(cornerRadius: 2)
                .stroke(AppColors.rule, lineWidth: 1)
        )
        .accessibilityIdentifier(AccessibilityID.twoFaScreen)
    }

    private var serverEndpointButton: some View {
        let endpoint = AppConfig.apiBaseUrl.isEmpty ? "Not configured" : AppConfig.apiBaseUrl
        return Button(action: {
            showingServerSettings = true
        }) {
            HStack(spacing: 10) {
                Image(systemName: "server.rack")
                    .font(.system(size: 14, weight: .medium))
                    .foregroundColor(AppColors.notebookTeal)
                    .accessibilityHidden(true)

                VStack(alignment: .leading, spacing: 2) {
                    NotebookLabel("Server endpoint", color: AppColors.inkMuted)
                    Text(endpoint)
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundColor(AppColors.ink)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }

                Spacer(minLength: 8)

                Image(systemName: "chevron.right")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(AppColors.inkMuted)
                    .accessibilityHidden(true)
            }
            .padding(.horizontal, 12)
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .background(AppColors.paperRecessed)
        .overlay(
            RoundedRectangle(cornerRadius: 2)
                .stroke(AppColors.rule, lineWidth: 1)
        )
        .accessibilityLabel("Server settings. Current endpoint: \(endpoint)")
        .accessibilityHint("Opens server and settings")
        .accessibilityIdentifier(AccessibilityID.openServerSettingsButton)
    }

    private func labeledField<Content: View>(
        _ label: String,
        @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            NotebookLabel(label, color: AppColors.inkMuted)
            content()
                .font(.system(size: 15))
                .foregroundColor(AppColors.ink)
                .padding(.horizontal, 12)
                .frame(minHeight: 44)
                .background(AppColors.paperRecessed)
                .cornerRadius(2)
                .overlay(
                    RoundedRectangle(cornerRadius: 2)
                        .stroke(AppColors.rule, lineWidth: 1)
                )
        }
    }

    private func errorBanner(_ message: String, identifier: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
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
        .accessibilityIdentifier(identifier)
    }
}
