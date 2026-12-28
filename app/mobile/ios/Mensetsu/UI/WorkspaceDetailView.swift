
import SwiftUI
import MensetsuContracts

public struct WorkspaceDetailView: View {
    public let workspaceId: String

    @StateObject private var viewModel: WorkspaceDetailViewModel
    @State private var selectedTab: DetailTab = .overview
    @State private var showMoreSheet: Bool = false
    @State private var showObjectiveSheet: Bool = false
    @State private var objectiveInput: String = ""

    public enum DetailTab: String, CaseIterable, Identifiable {
        case overview = "Overview"
        case match = "Match"
        case company = "Company"
        case learning = "Study"
        case questions = "Questions"
        case chat = "Chat"
        case skills = "Skills"

        public var id: String { rawValue }
    }

    public init(workspaceId: String) {
        self.workspaceId = workspaceId
        _viewModel = StateObject(wrappedValue: WorkspaceDetailViewModel(workspaceId: workspaceId))
    }

    public var body: some View {
        VStack(spacing: 0) {
            if viewModel.isLoading && viewModel.workspace == nil {
                Spacer()
                VStack(spacing: 10) {
                    ProgressView()
                        .tint(AppColors.notebookTeal)
                    Text("Loading workspace...")
                        .font(.system(size: 13))
                        .foregroundColor(AppColors.inkMuted)
                }
                .accessibilityElement(children: .combine)
                .accessibilityLabel("Loading workspace")
                .accessibilityIdentifier(AccessibilityID.detailLoadingIndicator)
                Spacer()
            } else if let error = viewModel.errorMessage, viewModel.workspace == nil {
                Spacer()
                VStack(spacing: 12) {
                    Image(systemName: "exclamationmark.triangle")
                        .font(.system(size: 38))
                        .foregroundColor(AppColors.notebookRust)
                        .accessibilityHidden(true)
                    NotebookLabel("Workspace / unavailable", color: AppColors.notebookRust)
                    Text("Error Loading Workspace")
                        .font(.system(size: 20, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                    Text(error)
                        .font(.subheadline)
                        .foregroundColor(AppColors.inkMuted)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 32)
                    Button("Retry") {
                        Task { await viewModel.loadAllData() }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(AppColors.notebookTeal)
                    .frame(minHeight: 44)
                }
                .accessibilityIdentifier(AccessibilityID.detailErrorBanner)
                Spacer()
            } else {
                if viewModel.isLoading {
                    HStack(spacing: 8) {
                        ProgressView()
                            .scaleEffect(0.8)
                        Text("Refreshing workspace")
                            .font(.system(size: 11, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(.vertical, 4)
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("Refreshing workspace")
                }

                Group {
                    switch selectedTab {
                    case .overview:
                        overviewView
                            .accessibilityIdentifier(AccessibilityID.tabOverview)
                    case .match:
                        matchView
                            .accessibilityIdentifier(AccessibilityID.tabMatch)
                    case .company:
                        companyView
                            .accessibilityIdentifier(AccessibilityID.tabCompany)
                    case .learning:
                        learningView
                            .accessibilityIdentifier(AccessibilityID.tabLearning)
                    case .questions:
                        questionsView
                            .accessibilityIdentifier(AccessibilityID.tabQuestions)
                    case .chat:
                        StudyChatView(workspaceId: workspaceId)
                    case .skills:
                        SkillsKnowledgeView(workspaceId: workspaceId)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)

                NotebookRule()

                HStack {
                    bottomBarButton(title: "Overview", icon: "square.grid.2x2", isSelected: selectedTab == .overview) {
                        selectedTab = .overview
                    }
                    bottomBarButton(title: "Study", icon: "book", isSelected: selectedTab == .learning) {
                        selectedTab = .learning
                    }
                    bottomBarButton(title: "Chat", icon: "bubble.left.and.bubble.right", isSelected: selectedTab == .chat) {
                        selectedTab = .chat
                    }
                    bottomBarButton(
                        title: "More",
                        icon: "ellipsis.circle",
                        isSelected: [.match, .skills, .company, .questions].contains(selectedTab)
                    ) {
                        showMoreSheet = true
                    }
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 8)
                .background(AppColors.paperRaised)
            }
        }
        .background(AppColors.paper.ignoresSafeArea())
        .tint(AppColors.notebookTeal)
        .navigationTitle(viewModel.workspace?.companyName ?? "Workspace")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                if let ws = viewModel.workspace {
                    Button {
                        objectiveInput = ws.currentObjective ?? ""
                        showObjectiveSheet = true
                    } label: {
                        Image(systemName: "pencil")
                    }
                    .accessibilityLabel("Edit objective")
                }
            }
        }
        .task {
            await viewModel.loadAllData()
            await viewModel.observeLiveEvents()
        }
        .sheet(isPresented: $showMoreSheet) {
            NavigationView {
                List {
                    Button("Match Analysis") { selectedTab = .match; showMoreSheet = false }
                    Button("Skills & Knowledge + Q&A") { selectedTab = .skills; showMoreSheet = false }
                    Button("Company, Role & Sources") { selectedTab = .company; showMoreSheet = false }
                    Button("Question Bank") { selectedTab = .questions; showMoreSheet = false }
                }
                .navigationTitle("Workspace Sections")
                .navigationBarTitleDisplayMode(.inline)
            }
            .mediumPresentationDetent()
        }
        .sheet(isPresented: $showObjectiveSheet) {
            NavigationView {
                Form {
                    Section("Preparation Objective") {
                        TextEditor(text: $objectiveInput)
                            .frame(minHeight: 110)
                    }
                }
                .navigationTitle("Update Objective")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Cancel") { showObjectiveSheet = false }
                    }
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Save & Resume") {
                            let text = objectiveInput
                            showObjectiveSheet = false
                            Task { await viewModel.updateObjective(prompt: text) }
                        }
                        .disabled(objectiveInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }
                }
            }
        }
        .accessibilityIdentifier(AccessibilityID.workspaceDetailScreen)
    }

    private func bottomBarButton(title: String, icon: String, isSelected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 4) {
                Image(systemName: icon)
                    .font(.system(size: 18))
                Text(title)
                    .font(.system(size: 11, weight: isSelected ? .semibold : .regular))
            }
            .foregroundColor(isSelected ? AppColors.studioBrand : AppColors.inkMuted)
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(.plain)
    }

    private var overviewView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let ws = viewModel.workspace {
                    overviewHeader(ws)

                    if hasSectionErrors {
                        Spacer().frame(height: 12)
                        partialFailureBanner
                    }

                    Spacer().frame(height: 18)
                    readinessRegister(ws)
                    Spacer().frame(height: 22)
                    registerIndex
                    Spacer().frame(height: 22)
                    evidenceRegister
                    Spacer().frame(height: 22)
                    nextActionRegister
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .refreshable {
            await viewModel.loadAllData()
        }
    }

    private func overviewHeader(_ ws: WorkspaceResponseDto) -> some View {
        let tone = AppColors.statusTone(for: ws.status.rawValue)
        return VStack(alignment: .leading, spacing: 8) {
            NotebookLabel("Field note / workspace / updated \(NotebookDate.day(ws.updatedAt))")

            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(ws.companyName)
                        .font(.system(size: 24, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                        .lineLimit(2)
                        .accessibilityIdentifier(AccessibilityID.overviewCompanyName)

                    Text(ws.roleTitle)
                        .font(.system(size: 16))
                        .foregroundColor(AppColors.inkMuted)
                        .lineLimit(2)
                        .accessibilityIdentifier(AccessibilityID.overviewRoleTitle)
                }

                Spacer(minLength: 8)

                NotebookStamp(text: ws.status.rawValue, foreground: tone.foreground, background: tone.background)
                    .accessibilityIdentifier(AccessibilityID.overviewStatusBadge)
                    .accessibilityLabel("Status \(ws.status.rawValue)")
            }

            if let objective = ws.currentObjective, !objective.isEmpty {
                Text(objective)
                    .font(.system(size: 15))
                    .foregroundColor(AppColors.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func readinessRegister(_ ws: WorkspaceResponseDto) -> some View {
        let percent = min(max(ws.progressPercent, 0), 100)
        let tone = AppColors.statusTone(for: ws.status.rawValue)
        let phase = ws.currentPhase.rawValue.replacingOccurrences(of: "_", with: " ").uppercased()

        return VStack(alignment: .leading, spacing: 8) {
            NotebookSectionHeader("01", "Readiness", meta: phase)

            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text("\(percent)")
                    .font(.system(size: 34, weight: .semibold, design: .monospaced))
                    .foregroundColor(tone.foreground)
                Text("% ready")
                    .font(.system(size: 13))
                    .foregroundColor(AppColors.inkMuted)
            }

            ProgressView(value: Double(percent), total: 100)
                .tint(tone.foreground)
                .accessibilityLabel("Preparation readiness")
                .accessibilityValue("\(percent) percent")

            Text("Pipeline phase: \(phase)")
                .font(.system(size: 12))
                .foregroundColor(AppColors.inkMuted)
        }
    }

    private var registerIndex: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("02", "Register index", meta: "Tap to open")

            registerRow(
                index: "01",
                title: "Match analysis",
                detail: matchRegisterDetail,
                hasError: viewModel.matchError != nil
            ) {
                selectedTab = .match
            }
            .accessibilityIdentifier(AccessibilityID.overviewMatchMetric)

            NotebookRule()

            registerRow(
                index: "02",
                title: "Evidence & company",
                detail: evidenceRegisterDetail,
                hasError: viewModel.companyError != nil || viewModel.sourcesError != nil
            ) {
                selectedTab = .company
            }

            NotebookRule()

            registerRow(
                index: "03",
                title: "Learning path",
                detail: learningRegisterDetail,
                hasError: viewModel.lessonsError != nil
            ) {
                selectedTab = .learning
            }

            NotebookRule()

            registerRow(
                index: "04",
                title: "Question book",
                detail: questionsRegisterDetail,
                hasError: viewModel.questionsError != nil
            ) {
                selectedTab = .questions
            }
            .accessibilityIdentifier(AccessibilityID.overviewQuestionsMetric)

            NotebookRule()
        }
    }

    private func registerRow(
        index: String,
        title: String,
        detail: String,
        hasError: Bool,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            HStack(alignment: .top, spacing: 10) {
                Text(index)
                    .font(.system(size: 10, weight: .semibold, design: .monospaced))
                    .foregroundColor(hasError ? AppColors.notebookRust : AppColors.notebookTeal)
                    .frame(width: 22, alignment: .leading)
                    .padding(.top, 3)
                    .accessibilityHidden(true)

                VStack(alignment: .leading, spacing: 3) {
                    Text(title)
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                    Text(detail)
                        .font(.system(size: 12))
                        .foregroundColor(hasError ? AppColors.notebookRustDeep : AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }

                Spacer(minLength: 8)

                if hasError {
                    NotebookLabel("!", color: AppColors.notebookRust)
                        .accessibilityLabel("Unavailable")
                }

                Image(systemName: "chevron.right")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(AppColors.inkMuted)
                    .accessibilityHidden(true)
            }
            .padding(.vertical, 10)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .frame(minHeight: 44)
        .accessibilityLabel("\(title). \(detail)")
        .accessibilityHint("Opens the \(title) section")
    }

    private var matchRegisterDetail: String {
        if let match = viewModel.match {
            return "\(Int(match.overallMatchRatio * 100))% fit · \(match.strengths.count) strengths · \(match.gaps.count) gaps"
        }
        if viewModel.matchError != nil {
            return "Unavailable — retry from this register"
        }
        return "Not generated yet"
    }

    private var evidenceRegisterDetail: String {
        if viewModel.companyError != nil || viewModel.sourcesError != nil {
            return "Unavailable — retry from this register"
        }
        if viewModel.sourceCount > 0 {
            return "\(viewModel.sourceCount) source citations on file"
        }
        if viewModel.company != nil {
            return "Company dossier on file · no sources recorded"
        }
        return "No company dossier or sources recorded"
    }

    private var learningRegisterDetail: String {
        if viewModel.lessonsError != nil {
            return "Unavailable — retry from this register"
        }
        if viewModel.lessons.isEmpty {
            return "No learning units generated yet"
        }
        let completed = viewModel.lessons.filter { $0.completed == true }.count
        return "\(completed) of \(viewModel.lessons.count) units complete"
    }

    private var questionsRegisterDetail: String {
        if viewModel.questionsError != nil {
            return "Unavailable — retry from this register"
        }
        if viewModel.questions.isEmpty {
            return "No interview questions generated yet"
        }
        return "\(viewModel.questions.count) questions with rubric notes"
    }

    private var evidenceRegister: some View {
        VStack(alignment: .leading, spacing: 10) {
            NotebookSectionHeader(
                "03",
                "Evidence on file",
                meta: viewModel.match != nil ? "Match ledger" : "Partial"
            )

            if let match = viewModel.match {
                HStack(alignment: .top, spacing: 16) {
                    evidenceCount("Strengths mapped", "\(match.strengths.count)")
                    evidenceCount("Gaps flagged", "\(match.gaps.count)")
                        .accessibilityIdentifier(AccessibilityID.overviewGapsMetric)
                    evidenceCount("Sources cited", "\(viewModel.sourceCount)")
                }

                if let strength = match.strengths.first, !strength.evidenceQuote.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        NotebookLabel("Candidate evidence · \(strength.skill)")
                        Text("“\(strength.evidenceQuote)”")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.ink)
                            .fixedSize(horizontal: false, vertical: true)
                        Text("Relevance: \(strength.relevance)")
                            .font(.system(size: 11))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(AppColors.notebookTealSoft)
                    .cornerRadius(2)
                    .accessibilityElement(children: .combine)
                }
            } else {
                Text(evidenceEmptyMessage)
                    .font(.system(size: 13))
                    .foregroundColor(AppColors.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func evidenceCount(_ label: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            NotebookLabel(label, color: AppColors.inkMuted)
            Text(value)
                .font(.system(size: 22, weight: .semibold, design: .monospaced))
                .foregroundColor(AppColors.ink)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(label): \(value)")
    }

    private var evidenceEmptyMessage: String {
        if viewModel.matchError != nil {
            return "The match ledger is unavailable. Source citations remain readable in the Company register."
        }
        if viewModel.sourcesError != nil {
            return "Evidence could not be loaded. The match ledger is also not available yet."
        }
        if viewModel.sourceCount > 0 {
            return "No match ledger has been generated yet. \(viewModel.sourceCount) source citations are on file in the Company register."
        }
        return "No match ledger has been generated yet. Source citations appear here once research completes."
    }

    private var nextActionRegister: some View {
        VStack(alignment: .leading, spacing: 8) {
            NotebookSectionHeader(
                "04",
                "Next action",
                meta: nextGap != nil ? "From gap" : nil
            )

            if viewModel.match != nil, let gap = nextGap {
                let isCritical = importanceRank(gap.importance) >= 3
                let accent = isCritical ? AppColors.notebookRust : AppColors.notebookAmber
                let container = isCritical ? AppColors.notebookRustSoft : AppColors.notebookAmberSoft
                let content = isCritical ? AppColors.notebookRustDeep : AppColors.notebookAmberDeep

                VStack(alignment: .leading, spacing: 6) {
                    NotebookLabel("Skill · \(gap.skill)", color: accent)
                    Text(gap.recommendedFocus)
                        .font(.system(size: 14))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)

                    if !gap.requirementQuote.isEmpty {
                        NotebookLabel("Role requirement · \(gap.importance)", color: accent)
                        Text("“\(gap.requirementQuote)”")
                            .font(.system(size: 12))
                            .foregroundColor(content)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(container)
                .cornerRadius(2)
                .accessibilityElement(children: .combine)

                Button("Open evidence in match analysis") {
                    selectedTab = .match
                }
                .buttonStyle(.borderless)
                .font(.system(size: 13, weight: .semibold))
                .foregroundColor(AppColors.notebookTeal)
                .frame(minHeight: 44)
            } else if viewModel.match != nil {
                Text("No gaps were flagged in the current analysis. Rehearse the question book before the next session.")
                    .font(.system(size: 13))
                    .foregroundColor(AppColors.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)

                Button("Open question book") {
                    selectedTab = .questions
                }
                .buttonStyle(.borderless)
                .font(.system(size: 13, weight: .semibold))
                .foregroundColor(AppColors.notebookTeal)
                .frame(minHeight: 44)
            } else {
                Text(
                    viewModel.matchError != nil
                        ? "Match analysis is unavailable, so no next action can be drawn from it."
                        : "No match analysis has been generated yet, so no next action can be drawn from it."
                )
                .font(.system(size: 13))
                .foregroundColor(AppColors.inkMuted)
                .fixedSize(horizontal: false, vertical: true)

                Button("Open match analysis") {
                    selectedTab = .match
                }
                .buttonStyle(.borderless)
                .font(.system(size: 13, weight: .semibold))
                .foregroundColor(AppColors.notebookTeal)
                .frame(minHeight: 44)
            }
        }
    }

    private var nextGap: GapEvidence? {
        viewModel.match?.gaps.max { importanceRank($0.importance) < importanceRank($1.importance) }
    }

    private var hasSectionErrors: Bool {
        viewModel.matchError != nil
            || viewModel.companyError != nil
            || viewModel.sourcesError != nil
            || viewModel.questionsError != nil
            || viewModel.lessonsError != nil
    }

    private var partialFailureBanner: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundColor(AppColors.notebookAmber)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text("Some sections couldn't load")
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundColor(AppColors.notebookAmberDeep)
                Text("Your workspace is available; retry to refresh the incomplete sections.")
                    .font(.system(size: 12))
                    .foregroundColor(AppColors.inkMuted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 4)
            Button("Retry") {
                Task { await viewModel.loadAllData() }
            }
            .font(.system(size: 12, weight: .semibold))
            .foregroundColor(AppColors.notebookTeal)
            .frame(minWidth: 44, minHeight: 44)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 4)
        .background(AppColors.notebookAmberSoft)
        .overlay(alignment: .leading) {
            Rectangle()
                .fill(AppColors.notebookAmber)
                .frame(width: 2)
                .accessibilityHidden(true)
        }
        .accessibilityElement(children: .contain)
    }

    private func sectionUnavailable(title: String, message: String) -> some View {
        VStack(spacing: 10) {
            Image(systemName: "exclamationmark.triangle")
                .font(.system(size: 32))
                .foregroundColor(AppColors.notebookRust)
                .accessibilityHidden(true)
            NotebookLabel("Section / unavailable", color: AppColors.notebookRust)
            Text("\(title) unavailable")
                .font(.system(size: 18, weight: .semibold))
                .foregroundColor(AppColors.ink)
            Text(message)
                .font(.subheadline)
                .foregroundColor(AppColors.inkMuted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
            Button("Retry") {
                Task { await viewModel.loadAllData() }
            }
            .buttonStyle(.bordered)
            .tint(AppColors.notebookTeal)
            .frame(minHeight: 44)
        }
        .frame(maxWidth: .infinity, minHeight: 240)
        .padding(20)
    }

    private var matchView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let match = viewModel.match {
                    NotebookLabel("Match ledger / résumé evidence × role requirements")

                    Spacer().frame(height: 12)
                    NotebookSectionHeader("01", "Overall fit", meta: "Match ledger")
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("Synthesized from résumé claims and job description requirements.")
                                .font(.system(size: 12))
                                .foregroundColor(AppColors.inkMuted)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer(minLength: 8)
                        Text("\(Int(match.overallMatchRatio * 100))%")
                            .font(.system(size: 32, weight: .semibold, design: .monospaced))
                            .foregroundColor(AppColors.notebookTeal)
                            .accessibilityIdentifier(AccessibilityID.matchRatioText)
                            .accessibilityLabel("Overall fit ratio \(Int(match.overallMatchRatio * 100)) percent")
                    }
                    .padding(.vertical, 10)

                    Spacer().frame(height: 20)
                    strengthsRegister(match)

                    Spacer().frame(height: 20)
                    gapsRegister(match)

                    if !match.risks.isEmpty {
                        Spacer().frame(height: 20)
                        risksRegister(match)
                    }
                } else if let error = viewModel.matchError {
                    sectionUnavailable(title: "Match analysis", message: error)
                } else {
                    VStack(alignment: .leading, spacing: 8) {
                        NotebookLabel("Match ledger / empty")
                        Text("No match analysis has been generated yet.")
                            .font(.system(size: 14))
                            .foregroundColor(AppColors.inkMuted)
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .refreshable {
            await viewModel.loadAllData()
        }
    }

    private func strengthsRegister(_ match: MatchAnalysis) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("02", "Demonstrated strengths", meta: "\(match.strengths.count) recorded")

            if match.strengths.isEmpty {
                Text("No strengths have been recorded from the current résumé evidence.")
                    .font(.system(size: 13))
                    .foregroundColor(AppColors.inkMuted)
                    .padding(.vertical, 10)
            } else {
                ForEach(Array(match.strengths.enumerated()), id: \.offset) { index, strength in
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(alignment: .top, spacing: 10) {
                            Text("S\(String(format: "%02d", index + 1))")
                                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                                .foregroundColor(AppColors.notebookTeal)
                                .frame(width: 30, alignment: .leading)
                                .padding(.top, 2)
                                .accessibilityHidden(true)

                            VStack(alignment: .leading, spacing: 5) {
                                HStack(alignment: .firstTextBaseline, spacing: 8) {
                                    Text(strength.skill)
                                        .font(.system(size: 15, weight: .semibold))
                                        .foregroundColor(AppColors.ink)
                                    Spacer(minLength: 8)
                                    NotebookStamp(
                                        text: strength.relevance,
                                        foreground: AppColors.notebookTealDeep,
                                        background: AppColors.notebookTealSoft
                                    )
                                }

                                if strength.evidenceQuote.isEmpty {
                                    Text("No candidate evidence quote recorded for this strength.")
                                        .font(.system(size: 12))
                                        .foregroundColor(AppColors.inkMuted)
                                } else {
                                    NotebookLabel("Candidate evidence")
                                    Text("“\(strength.evidenceQuote)”")
                                        .font(.system(size: 14))
                                        .foregroundColor(AppColors.ink)
                                        .fixedSize(horizontal: false, vertical: true)
                                        .padding(.leading, 10)
                                        .overlay(alignment: .leading) {
                                            Rectangle()
                                                .fill(AppColors.rule)
                                                .frame(width: 1)
                                                .accessibilityHidden(true)
                                        }
                                }
                            }
                        }
                    }
                    .padding(.vertical, 10)
                    .accessibilityElement(children: .combine)

                    NotebookRule()
                }
            }
        }
        .accessibilityIdentifier(AccessibilityID.matchStrengthsList)
    }

    private func gapsRegister(_ match: MatchAnalysis) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("03", "Skill gaps", meta: "\(match.gaps.count) flagged")

            if match.gaps.isEmpty {
                Text("No gaps have been identified in the current analysis.")
                    .font(.system(size: 13))
                    .foregroundColor(AppColors.inkMuted)
                    .padding(.vertical, 10)
            } else {
                ForEach(Array(match.gaps.enumerated()), id: \.offset) { index, gap in
                    let isCritical = importanceRank(gap.importance) >= 3
                    let accent = isCritical ? AppColors.notebookRust : AppColors.notebookAmber
                    let container = isCritical ? AppColors.notebookRustSoft : AppColors.notebookAmberSoft
                    let content = isCritical ? AppColors.notebookRustDeep : AppColors.notebookAmberDeep

                    VStack(alignment: .leading, spacing: 6) {
                        HStack(alignment: .top, spacing: 10) {
                            Text("G\(String(format: "%02d", index + 1))")
                                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                                .foregroundColor(accent)
                                .frame(width: 30, alignment: .leading)
                                .padding(.top, 2)
                                .accessibilityHidden(true)

                            VStack(alignment: .leading, spacing: 6) {
                                HStack(alignment: .firstTextBaseline, spacing: 8) {
                                    Text(gap.skill)
                                        .font(.system(size: 15, weight: .semibold))
                                        .foregroundColor(AppColors.ink)
                                    Spacer(minLength: 8)
                                    NotebookStamp(
                                        text: gap.importance,
                                        foreground: content,
                                        background: container
                                    )
                                }

                                if !gap.requirementQuote.isEmpty {
                                    NotebookLabel("Role requirement", color: accent)
                                    Text("“\(gap.requirementQuote)”")
                                        .font(.system(size: 12))
                                        .foregroundColor(content)
                                        .fixedSize(horizontal: false, vertical: true)
                                        .padding(.leading, 10)
                                        .overlay(alignment: .leading) {
                                            Rectangle()
                                                .fill(accent)
                                                .frame(width: 1)
                                                .accessibilityHidden(true)
                                        }
                                }

                                if !gap.recommendedFocus.isEmpty {
                                    NotebookLabel("Next action", color: accent)
                                    Text(gap.recommendedFocus)
                                        .font(.system(size: 13))
                                        .foregroundColor(AppColors.ink)
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                            }
                        }
                    }
                    .padding(.vertical, 10)
                    .accessibilityElement(children: .combine)

                    NotebookRule()
                }
            }
        }
        .accessibilityIdentifier(AccessibilityID.matchGapsList)
    }

    private func risksRegister(_ match: MatchAnalysis) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            NotebookSectionHeader("04", "Potential interview risks", meta: "\(match.risks.count) noted")

            ForEach(match.risks, id: \.self) { risk in
                HStack(alignment: .top, spacing: 8) {
                    Text("—")
                        .font(.system(size: 13, design: .monospaced))
                        .foregroundColor(AppColors.notebookRust)
                        .accessibilityHidden(true)
                    Text(risk)
                        .font(.system(size: 14))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(.vertical, 3)
                .accessibilityElement(children: .combine)
            }
        }
        .accessibilityIdentifier(AccessibilityID.matchRisksList)
    }

    private var companyView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let error = viewModel.companyError {
                    inlineErrorBanner(error)
                    Spacer().frame(height: 14)
                }

                if let company = viewModel.company {
                    NotebookLabel("Evidence register / company dossier")
                    Text(company.companyName)
                        .font(.system(size: 24, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, 4)

                    Spacer().frame(height: 16)

                    if let overview = company.overview, !overview.isEmpty {
                        dossierTextSection(index: "01", title: "Executive overview", text: overview)
                            .accessibilityIdentifier(AccessibilityID.companyOverviewText)
                    } else if let summary = company.summary, !summary.isEmpty {
                        dossierTextSection(index: "01", title: "Dossier summary", text: summary)
                    }
                    if let businessModel = company.businessModel, !businessModel.isEmpty {
                        dossierTextSection(index: "02", title: "Business model", text: businessModel)
                    }
                    if let notes = company.architectureNotes, !notes.isEmpty {
                        dossierListSection(index: "03", title: "Architecture notes", items: notes)
                    }
                    if let realities = company.operationalRealities, !realities.isEmpty {
                        dossierListSection(index: "04", title: "Operational realities", items: realities)
                    }
                    if let process = company.interviewProcessNotes, !process.isEmpty {
                        dossierListSection(index: "05", title: "Interview process", items: process)
                    }
                    if let culture = company.engineeringCulture, !culture.isEmpty {
                        dossierListSection(index: "06", title: "Engineering culture", items: culture)
                            .accessibilityIdentifier(AccessibilityID.companyCultureList)
                    }
                    if let techStack = company.techStack, !techStack.isEmpty {
                        VStack(alignment: .leading, spacing: 0) {
                            NotebookSectionHeader("07", "Technology stack", meta: "\(techStack.count) entries")
                            ForEach(Array(techStack.enumerated()), id: \.offset) { entry in
                                HStack(alignment: .firstTextBaseline, spacing: 12) {
                                    Text(entry.element.name)
                                        .font(.system(size: 13, weight: .medium, design: .monospaced))
                                        .foregroundColor(AppColors.ink)
                                    Spacer(minLength: 8)
                                    Text(entry.element.category)
                                        .font(.system(size: 11))
                                        .foregroundColor(AppColors.inkMuted)
                                }
                                .padding(.vertical, 8)
                                .accessibilityElement(children: .combine)

                                NotebookRule()
                            }
                        }
                        .accessibilityIdentifier(AccessibilityID.companyTechStackList)
                    }
                } else if viewModel.companyError == nil {
                    VStack(alignment: .leading, spacing: 6) {
                        NotebookLabel("Company dossier / empty")
                        Text("No company dossier has been generated yet.")
                            .font(.system(size: 18, weight: .semibold))
                            .foregroundColor(AppColors.ink)
                        Text("Source citations, when recorded, are listed independently below.")
                            .font(.system(size: 13))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                Spacer().frame(height: 24)
                sourcesRegister
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .refreshable {
            await viewModel.loadAllData()
        }
    }

    private var sourcesRegister: some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader("S", "Source citations", meta: "\(viewModel.sourceCount) on file")

            if let error = viewModel.sourcesError {
                inlineErrorBanner(error)
                    .padding(.vertical, 8)
            }

            if viewModel.sources.isEmpty {
                if viewModel.sourceCount == 0 && viewModel.sourcesError == nil {
                    Text("No sources have been recorded.")
                        .font(.system(size: 13))
                        .foregroundColor(AppColors.inkMuted)
                        .padding(.vertical, 10)
                }
            } else {
                ForEach(Array(viewModel.sources.enumerated()), id: \.element.id) { index, source in
                    sourceRow(index: index + 1, source: source)
                    NotebookRule()
                }

                if viewModel.sourceCursor != nil {
                    Button {
                        Task { await viewModel.loadMoreSources() }
                    } label: {
                        HStack(spacing: 8) {
                            if viewModel.isLoadingMoreSources {
                                ProgressView()
                                    .scaleEffect(0.8)
                            }
                            Text(viewModel.isLoadingMoreSources ? "Loading more sources..." : "Load more sources")
                                .font(.system(size: 13, weight: .semibold))
                                .foregroundColor(AppColors.notebookTeal)
                        }
                        .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(viewModel.isLoadingMoreSources)
                    .accessibilityLabel(viewModel.isLoadingMoreSources ? "Loading more sources" : "Load more sources")
                }
            }
        }
        .accessibilityIdentifier(AccessibilityID.companyCitationsList)
    }

    private func sourceRow(index: Int, source: SourceCitationResponseDto) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .top, spacing: 10) {
                Text("S\(String(format: "%02d", index))")
                    .font(.system(size: 10, weight: .semibold, design: .monospaced))
                    .foregroundColor(AppColors.notebookTeal)
                    .frame(width: 30, alignment: .leading)
                    .padding(.top, 2)
                    .accessibilityHidden(true)

                VStack(alignment: .leading, spacing: 4) {
                    Text(source.title)
                        .font(.system(size: 14, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)

                    HStack(spacing: 10) {
                        NotebookLabel(source.domain.isEmpty ? "Domain not recorded" : source.domain, color: AppColors.inkMuted)
                        NotebookLabel("Conf \(String(format: "%.2f", source.confidence))", color: AppColors.inkMuted)
                        if !source.sourceType.isEmpty {
                            NotebookLabel(source.sourceType, color: AppColors.inkMuted)
                        }
                    }

                    if let url = safeSourceURL(source.sourceUrl) {
                        Link(destination: url) {
                            HStack(spacing: 4) {
                                Text(source.sourceUrl)
                                    .font(.system(size: 11, design: .monospaced))
                                    .foregroundColor(AppColors.notebookTeal)
                                    .lineLimit(1)
                                    .truncationMode(.middle)
                                Image(systemName: "arrow.up.right")
                                    .font(.system(size: 9, weight: .semibold))
                                    .foregroundColor(AppColors.notebookTeal)
                                    .accessibilityHidden(true)
                            }
                            .frame(minHeight: 44, alignment: .leading)
                            .contentShape(Rectangle())
                        }
                        .accessibilityLabel("Open source: \(source.title), \(source.domain)")
                    } else {
                        Text(source.sourceUrl.isEmpty ? "No source URL recorded." : source.sourceUrl)
                            .font(.system(size: 11, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    if !source.retrievedAt.isEmpty {
                        Text("Retrieved \(source.retrievedAt)")
                            .font(.system(size: 10, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
        .padding(.vertical, 10)
        .accessibilityElement(children: .contain)
    }

    private func inlineErrorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundColor(AppColors.notebookRust)
                .accessibilityHidden(true)
            Text(message)
                .font(.system(size: 12))
                .foregroundColor(AppColors.notebookRustDeep)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            Button("Retry") {
                Task { await viewModel.loadAllData() }
            }
            .font(.system(size: 12, weight: .semibold))
            .foregroundColor(AppColors.notebookTeal)
            .frame(minWidth: 44, minHeight: 44)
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

    private func dossierTextSection(index: String, title: String, text: String) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader(index, title)
            Text(text)
                .font(.system(size: 14))
                .foregroundColor(AppColors.ink)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.vertical, 10)
        }
    }

    private func dossierListSection(index: String, title: String, items: [String]) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            NotebookSectionHeader(index, title, meta: "\(items.count) notes")
            ForEach(Array(items.enumerated()), id: \.offset) { item in
                HStack(alignment: .top, spacing: 8) {
                    Text("—")
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundColor(AppColors.notebookTeal)
                        .accessibilityHidden(true)
                    Text(item.element)
                        .font(.system(size: 14))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(.vertical, 4)
                .accessibilityElement(children: .combine)
            }
            Spacer().frame(height: 6)
        }
    }

    private var learningView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let error = viewModel.lessonsError {
                    inlineErrorBanner(error)
                    Spacer().frame(height: 14)
                }

                NotebookLabel("Learning register")

                if viewModel.lessons.isEmpty {
                    if viewModel.lessonsError == nil {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("No learning units have been generated yet.")
                                .font(.system(size: 18, weight: .semibold))
                                .foregroundColor(AppColors.ink)
                            Text("Units appear here with their skill, reading time and completion record.")
                                .font(.system(size: 13))
                                .foregroundColor(AppColors.inkMuted)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(.top, 10)
                    }
                } else {
                    let completedCount = viewModel.lessons.filter { $0.completed == true }.count

                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text("Learning path")
                            .font(.system(size: 24, weight: .semibold))
                            .foregroundColor(AppColors.ink)
                        Spacer(minLength: 8)
                        Text("\(completedCount) / \(viewModel.lessons.count) COMPLETE")
                            .font(.system(size: 10, weight: .medium, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .padding(.top, 4)

                    ProgressView(value: Double(completedCount), total: Double(max(viewModel.lessons.count, 1)))
                        .tint(AppColors.notebookTeal)
                        .padding(.vertical, 8)
                        .accessibilityLabel("Learning path progress")
                        .accessibilityValue("\(completedCount) of \(viewModel.lessons.count) units complete")

                    Text("Mark a unit complete when you have finished it. Completion is saved to the workspace.")
                        .font(.system(size: 12))
                        .foregroundColor(AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.bottom, 10)

                    NotebookRule()

                    ForEach(Array(viewModel.lessons.enumerated()), id: \.element.id) { index, lesson in
                        NavigationLink(
                            destination: LessonDetailView(
                                workspaceId: workspaceId,
                                lesson: lesson,
                                onRefresh: { await viewModel.loadAllData() }
                            )
                        ) {
                            lessonRegisterRow(lesson, index: index + 1)
                        }
                        .buttonStyle(.plain)
                        NotebookRule()
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .refreshable {
            await viewModel.loadAllData()
        }
        .accessibilityIdentifier(AccessibilityID.learningUnitsList)
    }

    private func lessonRegisterRow(_ lesson: LearningUnit, index: Int) -> some View {
        let completed = lesson.completed == true
        let stampForeground = completed ? AppColors.notebookTealDeep : AppColors.notebookNeutral
        let stampBackground = completed ? AppColors.notebookTealSoft : AppColors.notebookNeutralSoft

        return HStack(alignment: .top, spacing: 8) {
            Text("L\(String(format: "%02d", index))")
                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                .foregroundColor(AppColors.notebookTeal)
                .frame(width: 30, alignment: .leading)
                .padding(.top, 13)
                .accessibilityHidden(true)

            Button {
                Task { await viewModel.toggleLesson(lessonId: lesson.id) }
            } label: {
                Image(systemName: completed ? "checkmark.circle.fill" : "circle")
                    .font(.system(size: 22))
                    .foregroundColor(completed ? AppColors.notebookTeal : AppColors.inkMuted)
                    .frame(width: 44, height: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier(AccessibilityID.lessonToggle(id: lesson.id))
            .accessibilityLabel(completed ? "Mark \(lesson.title) incomplete" : "Mark \(lesson.title) complete")
            .accessibilityValue(completed ? "Complete" : "Incomplete")

            VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(lesson.title)
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundColor(AppColors.ink)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 8)
                    NotebookStamp(
                        text: completed ? "Complete" : "Open",
                        foreground: stampForeground,
                        background: stampBackground
                    )
                }

                if !lesson.summary.isEmpty {
                    Text(lesson.summary)
                        .font(.system(size: 13))
                        .foregroundColor(AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }

                HStack(spacing: 10) {
                    NotebookLabel("Skill · \(lesson.skill)")
                    Spacer(minLength: 8)
                    Text("~\(lesson.estimatedMinutes) MIN")
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundColor(AppColors.inkMuted)
                }
            }
        }
        .padding(.vertical, 10)
        .accessibilityIdentifier(AccessibilityID.lessonRow(id: lesson.id))
        .accessibilityElement(children: .contain)
    }

    @State private var selectedDifficulty: String = "all"

    private var filteredQuestions: [InterviewQuestion] {
        viewModel.questions.filter { q in
            if selectedDifficulty == "all" { return true }
            return q.difficulty.rawValue.lowercased() == selectedDifficulty.lowercased()
        }
    }

    private var questionsView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let error = viewModel.questionsError {
                    inlineErrorBanner(error)
                    Spacer().frame(height: 14)
                }

                NotebookLabel("Question register / interview prompts")

                if viewModel.isLoading && viewModel.questions.isEmpty {
                    HStack(spacing: 8) {
                        ProgressView()
                            .scaleEffect(0.8)
                            .tint(AppColors.notebookTeal)
                        Text("Loading question register…")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                    }
                    .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                    .padding(.top, 10)
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("Loading interview questions")
                } else if viewModel.questions.isEmpty {
                    if viewModel.questionsError == nil {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("No interview questions have been generated yet.")
                                .font(.system(size: 18, weight: .semibold))
                                .foregroundColor(AppColors.ink)
                            Text("Prompts appear here with their difficulty, interviewer intent and rubric once the dossier has been generated.")
                                .font(.system(size: 13))
                                .foregroundColor(AppColors.inkMuted)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(.top, 10)
                    }
                } else {
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Text("Interview questions")
                            .font(.system(size: 24, weight: .semibold))
                            .foregroundColor(AppColors.ink)
                        Spacer(minLength: 8)
                        Text("\(filteredQuestions.count) PROMPTS")
                            .font(.system(size: 10, weight: .medium, design: .monospaced))
                            .foregroundColor(AppColors.inkMuted)
                            .accessibilityLabel("\(filteredQuestions.count) questions shown")
                    }
                    .padding(.top, 4)

                    Text("Generated from the role description and résumé evidence.")
                        .font(.system(size: 12))
                        .foregroundColor(AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, 2)

                    Picker("Difficulty", selection: $selectedDifficulty) {
                        Text("All Difficulties").tag("all")
                        Text("Easy").tag("easy")
                        Text("Medium").tag("medium")
                        Text("Hard").tag("hard")
                    }
                    .pickerStyle(SegmentedPickerStyle())
                    .tint(AppColors.notebookTeal)
                    .frame(minHeight: 44)
                    .padding(.vertical, 12)
                    .accessibilityLabel("Filter questions by difficulty")
                    .accessibilityIdentifier(AccessibilityID.questionsDifficultyPicker)

                    if filteredQuestions.isEmpty {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("No interview questions match this difficulty.")
                                .font(.system(size: 14, weight: .semibold))
                                .foregroundColor(AppColors.ink)
                            Text("Switch to All Difficulties to inspect every recorded prompt.")
                                .font(.system(size: 12))
                                .foregroundColor(AppColors.inkMuted)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(.vertical, 12)
                    } else {
                        ForEach(Array(filteredQuestions.enumerated()), id: \.element.id) { index, q in
                            questionRegisterRow(q, index: index + 1)
                            NotebookRule()
                        }
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 18)
        }
        .refreshable {
            await viewModel.loadAllData()
        }
        .accessibilityIdentifier(AccessibilityID.questionsList)
    }

    private func questionRegisterRow(_ q: InterviewQuestion, index: Int) -> some View {
        let tone = difficultyTone(q.difficulty.rawValue)

        return HStack(alignment: .top, spacing: 10) {
            Text("Q\(String(format: "%02d", index))")
                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                .foregroundColor(AppColors.notebookTeal)
                .frame(width: 32, alignment: .leading)
                .padding(.top, 3)
                .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    NotebookLabel(q.category.rawValue)
                    Spacer(minLength: 8)
                    NotebookStamp(
                        text: q.difficulty.rawValue,
                        foreground: tone.foreground,
                        background: tone.background
                    )
                    .accessibilityLabel("Difficulty \(q.difficulty.rawValue)")
                }

                Text(q.question)
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundColor(AppColors.ink)
                    .fixedSize(horizontal: false, vertical: true)

                VStack(alignment: .leading, spacing: 3) {
                    NotebookLabel("Interviewer intent", color: AppColors.inkMuted)
                    Text(q.interviewerIntent)
                        .font(.system(size: 12))
                        .foregroundColor(AppColors.inkMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if !q.strongAnswerRubric.isEmpty {
                    VStack(alignment: .leading, spacing: 5) {
                        NotebookLabel("Strong answer rubric")
                        ForEach(q.strongAnswerRubric, id: \.self) { item in
                            HStack(alignment: .top, spacing: 6) {
                                Image(systemName: "checkmark")
                                    .font(.system(size: 9, weight: .bold))
                                    .foregroundColor(AppColors.notebookTeal)
                                    .padding(.top, 3)
                                    .accessibilityHidden(true)
                                Text(item)
                                    .font(.system(size: 12))
                                    .foregroundColor(AppColors.ink)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }
                    .padding(.leading, 10)
                    .overlay(alignment: .leading) {
                        Rectangle()
                            .fill(AppColors.rule)
                            .frame(width: 1)
                            .accessibilityHidden(true)
                    }
                }
            }
        }
        .padding(.vertical, 12)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier(AccessibilityID.questionRow(id: q.id))
    }

    private func difficultyTone(_ diff: String) -> (foreground: Color, background: Color) {
        switch diff.lowercased() {
        case "easy":
            return (AppColors.notebookTealDeep, AppColors.notebookTealSoft)
        case "medium":
            return (AppColors.notebookAmberDeep, AppColors.notebookAmberSoft)
        case "hard":
            return (AppColors.notebookRustDeep, AppColors.notebookRustSoft)
        default:
            return (AppColors.notebookNeutral, AppColors.notebookNeutralSoft)
        }
    }
}

private enum NotebookDate {
    private static let formatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter
    }()

    static func day(_ date: Date) -> String {
        formatter.string(from: date)
    }
}

private func importanceRank(_ importance: String) -> Int {
    switch importance.lowercased() {
    case "critical", "high":
        return 3
    case "medium", "moderate":
        return 2
    case "low":
        return 1
    default:
        return 0
    }
}

private func safeSourceURL(_ raw: String) -> URL? {
    guard let url = URL(string: raw),
          let scheme = url.scheme?.lowercased(),
          scheme == "http" || scheme == "https",
          url.host != nil else {
        return nil
    }
    return url
}

@MainActor
public final class WorkspaceDetailViewModel: ObservableObject {
    public let workspaceId: String

    @Published public var workspace: WorkspaceResponseDto?
    @Published public var match: MatchAnalysis?
    @Published public var company: CompanyDossierResponseDto?
    @Published public var sources: [SourceCitationResponseDto] = []
    @Published public var sourceCount: Int64 = 0
    @Published public var sourceCursor: String?
    @Published public var isLoadingMoreSources = false
    @Published public var sourcesError: String?
    @Published public var questions: [InterviewQuestion] = []
    @Published public var lessons: [LearningUnit] = []

    @Published public var matchError: String?
    @Published public var companyError: String?
    @Published public var questionsError: String?
    @Published public var lessonsError: String?

    @Published public var isLoading: Bool = false
    @Published public var errorMessage: String? = nil

    private let service: WorkspaceServiceProtocol

    public init(workspaceId: String, service: WorkspaceServiceProtocol = WorkspaceService()) {
        self.workspaceId = workspaceId
        self.service = service
    }

    public func loadAllData() async {
        isLoading = true
        errorMessage = nil
        matchError = nil
        companyError = nil
        questionsError = nil
        lessonsError = nil

        let ws: WorkspaceResponseDto
        do {
            ws = try await service.getWorkspace(id: workspaceId)
            self.workspace = ws
        } catch {
            errorMessage = sectionErrorMessage(error)
            isLoading = false
            return
        }

        async let matchResult = capture { try await service.getWorkspaceMatch(id: workspaceId) }
        async let companyResult = capture { try await service.getWorkspaceCompany(id: workspaceId) }
        async let questionsResult = capture { try await service.getWorkspaceQuestions(id: workspaceId) }
        async let lessonsResult = capture { try await service.getWorkspaceLearning(id: workspaceId, q: nil) }

        let (matchOutcome, companyOutcome, questionsOutcome, lessonsOutcome) =
            await (matchResult, companyResult, questionsResult, lessonsResult)

        switch matchOutcome {
        case let .success(value):
            match = value
        case let .failure(error):
            match = nil
            matchError = sectionErrorMessage(error)
        }

        switch companyOutcome {
        case let .success(value):
            company = value
        case let .failure(error):
            company = nil
            companyError = sectionErrorMessage(error)
        }

        switch questionsOutcome {
        case let .success(value):
            questions = value
        case let .failure(error):
            questions = []
            questionsError = sectionErrorMessage(error)
        }

        switch lessonsOutcome {
        case let .success(value):
            lessons = value
        case let .failure(error):
            lessons = []
            lessonsError = sectionErrorMessage(error)
        }

        do {
            let page = try await service.getWorkspaceSourcesPage(id: workspaceId, cursor: nil)
            self.sources = page.items
            self.sourceCursor = page.nextCursor
            self.sourceCount = page.totalCount
            self.sourcesError = nil
        } catch {
            self.sources = []
            self.sourceCursor = nil
            self.sourceCount = 0
            self.sourcesError = sectionErrorMessage(error)
        }

        isLoading = false
    }

    public func loadMoreSources() async {
        guard !isLoadingMoreSources, let cursor = sourceCursor else { return }
        isLoadingMoreSources = true
        defer { isLoadingMoreSources = false }
        do {
            let page = try await service.getWorkspaceSourcesPage(id: workspaceId, cursor: cursor)
            sources.append(contentsOf: page.items)
            sourceCursor = page.nextCursor
            sourceCount = page.totalCount
            sourcesError = nil
        } catch {
            sourcesError = sectionErrorMessage(error)
        }
    }

    public func toggleLesson(lessonId: String) async {
        do {
            try await service.toggleLearningUnit(id: workspaceId, lessonId: lessonId)
            lessons = lessons.map { lesson in
                if lesson.id == lessonId {
                    var updated = lesson
                    updated.completed = !(lesson.completed ?? false)
                    return updated
                }
                return lesson
            }
            lessonsError = nil
        } catch {
            lessonsError = sectionErrorMessage(error)
        }
    }

    public func updateObjective(prompt: String) async {
        let trimmed = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        do {
            try await service.updateObjective(id: workspaceId, prompt: trimmed)
            await loadAllData()
        } catch {
            errorMessage = sectionErrorMessage(error)
        }
    }

    public func observeLiveEvents() async {
        guard let status = workspace?.status, status == .pending || status == .processing else { return }
        do {
            for try await event in service.observeWorkspaceEvents(id: workspaceId) {
                if var ws = workspace {
                    ws.currentPhase = event.phase
                    ws.progressPercent = event.percent
                    workspace = ws
                }
                if event.percent >= 100 {
                    await loadAllData()
                    break
                }
            }
        } catch {
            // SSE stream closed or cancelled
        }
    }
}

private func capture<T>(_ operation: () async throws -> T) async -> Result<T, Error> {
    do {
        return .success(try await operation())
    } catch {
        return .failure(error)
    }
}

private extension View {
    @ViewBuilder
    func mediumPresentationDetent() -> some View {
        if #available(iOS 16.0, *) {
            presentationDetents([.medium])
        } else {
            self
        }
    }
}

private func sectionErrorMessage(_ error: Error) -> String {
    if let response = error as? ErrorResponse,
       case let .error(statusCode, _, _, _) = response {
        switch statusCode {
        case 401:
            return "Your session expired. Sign in again."
        case 403:
            return "You do not have access to this section."
        case 404:
            return "This section hasn't been generated yet."
        case 500...599:
            return "The server had a problem. Try again in a moment."
        default:
            return "This section couldn't load."
        }
    }
    if error is URLError {
        return "Can't reach the server. Check your connection and try again."
    }
    return error.localizedDescription
}
