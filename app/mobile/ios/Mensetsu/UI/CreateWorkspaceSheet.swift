import SwiftUI
import MensetsuContracts
import UniformTypeIdentifiers

public struct CreateWorkspaceSheet: View {
    private enum ResumeSource: String, CaseIterable {
        case text = "Text"
        case pdf = "PDF"
    }

    @Environment(\.presentationMode) var presentationMode
    var onCreated: (WorkspaceResponseDto) -> Void

    @State private var companyName = ""
    @State private var roleTitle = ""
    @State private var resumeText = ""
    @State private var jobDescription = ""
    @State private var jdUrl = ""
    @State private var companyUrlsText = ""
    @State private var resumeSource: ResumeSource = .text
    @State private var selectedPDF: URL?
    @State private var isImportingPDF = false

    @State private var isSubmitting = false
    @State private var errorMessage: String? = nil

    private let service: WorkspaceServiceProtocol

    public init(service: WorkspaceServiceProtocol = WorkspaceService(), onCreated: @escaping (WorkspaceResponseDto) -> Void) {
        self.service = service
        self.onCreated = onCreated
    }

    public var body: some View {
        NavigationView {
            ZStack {
                AppColors.paper.ignoresSafeArea()

                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        VStack(alignment: .leading, spacing: 6) {
                            NotebookLabel("Intake form / role-fit workspace")
                            Text("Record the target role and the evidence to compare against it.")
                                .font(.system(size: 13))
                                .foregroundColor(AppColors.inkMuted)
                                .fixedSize(horizontal: false, vertical: true)
                        }

                        if let error = errorMessage {
                            errorBanner(error)
                        }

                        registerSection("01", "Target information") {
                            labeledTextField("Company name", placeholder: "Company Name (e.g. Acme Corp)", text: $companyName, identifier: AccessibilityID.createCompanyField)

                            labeledTextField("Role title", placeholder: "Role Title (e.g. Staff Backend Engineer)", text: $roleTitle, identifier: AccessibilityID.createRoleField)
                        }

                        registerSection("02", "Résumé") {
                            Picker("Résumé source", selection: $resumeSource) {
                                ForEach(ResumeSource.allCases, id: \.self) { source in
                                    Text(source.rawValue).tag(source)
                                }
                            }
                            .pickerStyle(.segmented)
                            .tint(AppColors.notebookTeal)
                            .frame(minHeight: 44)
                            .accessibilityLabel("Résumé source")
                            .accessibilityIdentifier(AccessibilityID.createResumeSourcePicker)

                            if resumeSource == .text {
                                labeledEditor("Résumé text", text: $resumeText, identifier: AccessibilityID.createResumeTextField)
                            } else {
                                Button {
                                    isImportingPDF = true
                                } label: {
                                    HStack(spacing: 8) {
                                        Image(systemName: "doc.badge.plus")
                                            .font(.system(size: 14, weight: .medium))
                                            .accessibilityHidden(true)
                                        Text("Choose PDF…")
                                            .font(.system(size: 14, weight: .semibold))
                                        Spacer()
                                    }
                                    .foregroundColor(AppColors.notebookTeal)
                                    .frame(minHeight: 44)
                                    .contentShape(Rectangle())
                                }
                                .buttonStyle(.plain)
                                .disabled(isSubmitting)
                                .accessibilityLabel("Choose résumé PDF")
                                .accessibilityIdentifier(AccessibilityID.createResumePDFButton)

                                if let selectedPDF = selectedPDF {
                                    HStack(spacing: 6) {
                                        NotebookLabel("File", color: AppColors.inkMuted)
                                        Text(selectedPDF.lastPathComponent)
                                            .font(.system(size: 12, design: .monospaced))
                                            .foregroundColor(AppColors.ink)
                                            .lineLimit(1)
                                            .truncationMode(.middle)
                                            .accessibilityIdentifier(AccessibilityID.createResumePDFName)
                                    }
                                    .accessibilityElement(children: .contain)
                                } else {
                                    Text("PDF up to 5 MiB")
                                        .font(.system(size: 12))
                                        .foregroundColor(AppColors.inkMuted)
                                }
                            }
                        }

                        registerSection("03", "Job description") {
                            labeledEditor("Job description text", text: $jobDescription, identifier: AccessibilityID.createJobDescriptionField)
                            labeledTextField("Job posting URL (optional)", placeholder: "https://...", text: $jdUrl, identifier: "create_jd_url_field")
                            labeledTextField("Company URLs (comma-separated, optional)", placeholder: "https://company.com", text: $companyUrlsText, identifier: "create_company_urls_field")
                        }
                    }
                    .padding(.horizontal, 20)
                    .padding(.vertical, 18)
                }
            }
            .navigationTitle("New Workspace")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") {
                        presentationMode.wrappedValue.dismiss()
                    }
                    .disabled(isSubmitting)
                    .accessibilityLabel("Cancel new workspace")
                    .accessibilityIdentifier(AccessibilityID.cancelCreateWorkspaceButton)
                }

                ToolbarItem(placement: .confirmationAction) {
                    Button("Create") {
                        Task { await createWorkspace() }
                    }
                    .disabled(isSubmitting || companyName.trimmingCharacters(in: .whitespaces).isEmpty || roleTitle.trimmingCharacters(in: .whitespaces).isEmpty || (resumeSource == .pdf && selectedPDF == nil))
                    .accessibilityLabel("Create workspace")
                    .accessibilityIdentifier(AccessibilityID.submitCreateWorkspaceButton)
                }
            }
            .overlay {
                if isSubmitting {
                    Color.black.opacity(0.1).ignoresSafeArea()
                    VStack(spacing: 10) {
                        ProgressView()
                            .tint(AppColors.notebookTeal)
                        Text("Creating workspace…")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(20)
                    .background(AppColors.paperRaised)
                    .cornerRadius(2)
                    .overlay(
                        RoundedRectangle(cornerRadius: 2)
                            .stroke(AppColors.rule, lineWidth: 1)
                    )
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("Creating workspace")
                }
            }
        }
        .tint(AppColors.notebookTeal)
        .fileImporter(isPresented: $isImportingPDF, allowedContentTypes: [.pdf]) { result in
            switch result {
            case let .success(url):
                selectedPDF = url
                errorMessage = nil
            case let .failure(error):
                errorMessage = error.localizedDescription
            }
        }
        .accessibilityIdentifier(AccessibilityID.createWorkspaceSheet)
    }

    private func registerSection<Content: View>(
        _ index: String,
        _ title: String,
        @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            NotebookSectionHeader(index, title)
            content()
        }
    }

    private func labeledTextField(_ label: String, placeholder: String, text: Binding<String>, identifier: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            NotebookLabel(label, color: AppColors.inkMuted)
            TextField(placeholder, text: text)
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
                .accessibilityLabel(label)
                .accessibilityIdentifier(identifier)
        }
    }

    private func labeledEditor(_ label: String, text: Binding<String>, identifier: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            NotebookLabel(label, color: AppColors.inkMuted)
            TextEditor(text: text)
                .font(.system(size: 15))
                .foregroundColor(AppColors.ink)
                .frame(minHeight: 120)
                .padding(8)
                .background(AppColors.paperRecessed)
                .cornerRadius(2)
                .overlay(
                    RoundedRectangle(cornerRadius: 2)
                        .stroke(AppColors.rule, lineWidth: 1)
                )
                .accessibilityLabel(label)
                .accessibilityIdentifier(identifier)
        }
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
        .accessibilityIdentifier(AccessibilityID.createWorkspaceErrorBanner)
    }

    @MainActor
    private func createWorkspace() async {
        isSubmitting = true
        errorMessage = nil
        do {
            let company = companyName.trimmingCharacters(in: .whitespaces)
            let role = roleTitle.trimmingCharacters(in: .whitespaces)
            let description = jobDescription.trimmingCharacters(in: .whitespaces)
            let jdUrlTrimmed = jdUrl.trimmingCharacters(in: .whitespaces)
            let companyUrls = companyUrlsText
                .split(separator: ",")
                .map { $0.trimmingCharacters(in: .whitespaces) }
                .filter { !$0.isEmpty }
            let uploadId: String?
            switch resumeSource {
            case .text:
                uploadId = nil
            case .pdf:
                guard let selectedPDF = selectedPDF else {
                    throw APIError.validation("Choose a PDF résumé.")
                }
                uploadId = try await service.uploadResumePDF(fileURL: selectedPDF)
            }
            let req = CreateWorkspaceRequestDto(
                companyName: company,
                companyUrls: companyUrls,
                jdUrl: jdUrlTrimmed.isEmpty ? nil : jdUrlTrimmed,
                jobDescription: description.isEmpty ? nil : description,
                resumeText: resumeSource == .text ? resumeText.trimmingCharacters(in: .whitespaces) : nil,
                resumeUploadId: uploadId,
                roleTitle: role
            )
            let workspace = try await service.createWorkspace(request: req)
            onCreated(workspace)
            presentationMode.wrappedValue.dismiss()
        } catch {
            errorMessage = error.localizedDescription
        }
        isSubmitting = false
    }
}
