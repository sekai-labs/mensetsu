package org.mensetsu.app.features.workspaces

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.filled.Book
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.WorkspaceRolePayload
import org.mensetsu.app.core.network.decodeAnyPayload
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.features.chat.StudyChatTab
import org.mensetsu.app.features.company.CompanyDossierTab
import org.mensetsu.app.features.knowledge.SkillsKnowledgeTab
import org.mensetsu.app.features.learning.LearningPathTab
import org.mensetsu.app.features.match.MatchAnalysisTab
import org.mensetsu.app.features.questions.QuestionBookTab
import org.mensetsu.contracts.infrastructure.Serializer
import org.mensetsu.contracts.models.ClaimResponseDto
import org.mensetsu.contracts.models.CompanyDossierResponseDto
import org.mensetsu.contracts.models.ImportJdUrlRequestDto
import org.mensetsu.contracts.models.SourceCitationResponseDto
import org.mensetsu.contracts.models.InterviewQuestion
import org.mensetsu.contracts.models.LearningUnit
import org.mensetsu.contracts.models.MatchAnalysis
import org.mensetsu.contracts.models.PatchWorkspaceObjectiveDto
import org.mensetsu.contracts.models.WorkspaceResponseDto
import org.mensetsu.contracts.models.WorkspaceStatus

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WorkspaceDetailScreen(
    workspaceId: String,
    networkManager: NetworkManager,
    onBack: () -> Unit,
    onSessionExpired: () -> Unit = {}
) {
    var workspace by remember { mutableStateOf<WorkspaceResponseDto?>(null) }
    var match by remember { mutableStateOf<MatchAnalysis?>(null) }
    var company by remember { mutableStateOf<CompanyDossierResponseDto?>(null) }
    var sources by remember { mutableStateOf<List<SourceCitationResponseDto>>(emptyList()) }
    var sourceCount by remember { mutableStateOf(0L) }
    var sourceCursor by remember { mutableStateOf<String?>(null) }
    var isLoadingMoreSources by remember { mutableStateOf(false) }
    var questions by remember { mutableStateOf<List<InterviewQuestion>>(emptyList()) }
    var learning by remember { mutableStateOf<List<LearningUnit>>(emptyList()) }
    var role by remember { mutableStateOf<WorkspaceRolePayload?>(null) }
    var claims by remember { mutableStateOf<List<ClaimResponseDto>>(emptyList()) }
    var isImportingJd by remember { mutableStateOf(false) }

    var showMoreSheet by remember { mutableStateOf(false) }
    var showObjectiveDialog by remember { mutableStateOf(false) }
    var objectiveInput by remember { mutableStateOf("") }
    var isUpdatingObjective by remember { mutableStateOf(false) }

    var isLoading by remember { mutableStateOf(true) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var matchError by remember { mutableStateOf<String?>(null) }
    var companyError by remember { mutableStateOf<String?>(null) }
    var sourcesError by remember { mutableStateOf<String?>(null) }
    var questionsError by remember { mutableStateOf<String?>(null) }
    var learningError by remember { mutableStateOf<String?>(null) }
    var selectedTabIndex by rememberSaveable { mutableStateOf(0) }

    val coroutineScope = rememberCoroutineScope()

    fun sectionError(error: Exception): String? {
        if (networkManager.isSessionExpired(error)) {
            onSessionExpired()
            return null
        }
        return networkManager.userFacingMessage(error)
    }

    fun loadAllData() {
        isLoading = true
        errorMessage = null
        matchError = null
        companyError = null
        sourcesError = null
        questionsError = null
        learningError = null
        coroutineScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    val ws = networkManager.getWorkspacesApi().getWorkspace(workspaceId)
                    workspace = ws

                    try {
                        val rawMatch = networkManager.getLearningHandlersApi().getWorkspaceMatch(workspaceId)
                        val matchJson = Serializer.moshi.adapter(Any::class.java).toJson(rawMatch)
                        match = Serializer.moshi.adapter(MatchAnalysis::class.java).fromJson(matchJson)
                    } catch (e: Exception) {
                        match = null
                        matchError = sectionError(e)
                    }

                    try {
                        company = networkManager.getResearchHandlersApi().getWorkspaceCompany(workspaceId)
                    } catch (e: Exception) {
                        company = null
                        companyError = sectionError(e)
                    }

                    runCatching {
                        val rawRole = networkManager.getRoleHandlersApi().getWorkspaceRole(workspaceId)
                        decodeAnyPayload<WorkspaceRolePayload>(rawRole)
                    }.onSuccess { role = it }

                    runCatching {
                        networkManager.getResearchHandlersApi().getWorkspaceClaims(
                            id = workspaceId,
                            limit = 100
                        ).items
                    }.onSuccess { claims = it }

                    try {
                        val sourcePage = networkManager.getResearchHandlersApi().getWorkspaceSources(
                            id = workspaceId,
                            limit = 25,
                            cursor = null,
                            q = null
                        )
                        sources = sourcePage.items
                        sourceCount = sourcePage.totalCount
                        sourceCursor = sourcePage.nextCursor
                    } catch (e: Exception) {
                        sources = emptyList()
                        sourceCount = 0L
                        sourceCursor = null
                        sourcesError = sectionError(e)
                    }

                    try {
                        val api = networkManager.getLearningHandlersApi()
                        val allQuestions = mutableListOf<InterviewQuestion>()
                        var cursor: String? = null
                        do {
                            val page = api.getWorkspaceQuestions(
                                id = workspaceId,
                                limit = 100,
                                cursor = cursor
                            )
                            allQuestions.addAll(page.items)
                            cursor = page.nextCursor
                        } while (cursor != null)
                        questions = allQuestions
                    } catch (e: Exception) {
                        questions = emptyList()
                        questionsError = sectionError(e)
                    }

                    try {
                        val api = networkManager.getLearningHandlersApi()
                        val allLessons = mutableListOf<LearningUnit>()
                        var cursor: String? = null
                        do {
                            val page = api.getWorkspaceLearning(
                                id = workspaceId,
                                limit = 100,
                                cursor = cursor
                            )
                            allLessons.addAll(page.items)
                            cursor = page.nextCursor
                        } while (cursor != null)
                        learning = allLessons
                    } catch (e: Exception) {
                        learning = emptyList()
                        learningError = sectionError(e)
                    }
                }
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) {
                    onSessionExpired()
                } else {
                    errorMessage = networkManager.userFacingMessage(e)
                }
            } finally {
                isLoading = false
            }
        }
    }

    fun loadMoreSources() {
        val cursor = sourceCursor ?: return
        if (isLoadingMoreSources) return
        isLoadingMoreSources = true
        coroutineScope.launch {
            try {
                val page = withContext(Dispatchers.IO) {
                    networkManager.getResearchHandlersApi().getWorkspaceSources(
                        id = workspaceId,
                        limit = 25,
                        cursor = cursor,
                        q = null
                    )
                }
                sources = sources + page.items
                sourceCursor = page.nextCursor
                sourcesError = null
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) {
                    onSessionExpired()
                } else {
                    sourcesError = networkManager.userFacingMessage(e)
                }
            } finally {
                isLoadingMoreSources = false
            }
        }
    }

    LaunchedEffect(workspaceId) {
        loadAllData()
    }

    LaunchedEffect(workspaceId, workspace?.status) {
        val status = workspace?.status
        if (status == WorkspaceStatus.pending || status == WorkspaceStatus.processing) {
            runCatching {
                networkManager.observeWorkspaceEvents(workspaceId).collect { event ->
                    workspace = workspace?.copy(
                        currentPhase = event.phase,
                        progressPercent = event.percent
                    )
                    if (event.percent >= 100) {
                        loadAllData()
                    }
                }
            }
        }
    }

    fun importJdUrl(url: String) {
        if (isImportingJd) return
        isImportingJd = true
        coroutineScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    networkManager.getRoleHandlersApi().importJobDescriptionUrl(
                        id = workspaceId,
                        importJdUrlRequestDto = ImportJdUrlRequestDto(url = url)
                    )
                    val rawRole = networkManager.getRoleHandlersApi().getWorkspaceRole(workspaceId)
                    role = decodeAnyPayload<WorkspaceRolePayload>(rawRole)
                }
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else errorMessage = networkManager.userFacingMessage(e)
            } finally {
                isImportingJd = false
            }
        }
    }

    fun saveObjective() {
        val trimmed = objectiveInput.trim()
        if (trimmed.isEmpty() || isUpdatingObjective) return
        isUpdatingObjective = true
        coroutineScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    networkManager.getWorkspacesApi().updateWorkspaceObjective(
                        id = workspaceId,
                        patchWorkspaceObjectiveDto = PatchWorkspaceObjectiveDto(prompt = trimmed)
                    )
                }
                workspace = workspace?.copy(currentObjective = trimmed)
                showObjectiveDialog = false
                loadAllData()
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else errorMessage = networkManager.userFacingMessage(e)
            } finally {
                isUpdatingObjective = false
            }
        }
    }

    fun toggleLesson(lessonId: String) {
        coroutineScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    networkManager.getWorkspacesApi().toggleLearningUnitCompleted(workspaceId, lessonId)
                }
                learning = learning.map { l ->
                    if (l.id == lessonId) {
                        l.copy(completed = !(l.completed ?: false))
                    } else {
                        l
                    }
                }
                learningError = null
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) {
                    onSessionExpired()
                } else {
                    learningError = networkManager.userFacingMessage(e)
                }
            }
        }
    }

    Scaffold(
        modifier = Modifier.testTag(AppTestTags.WORKSPACE_DETAIL_SCREEN),
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = workspace?.companyName ?: "Workspace",
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        workspace?.let { ws ->
                            Text(
                                text = ws.roleTitle,
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                },
                navigationIcon = {
                    IconButton(
                        onClick = onBack,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_DETAIL_BACK)
                    ) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back to workspaces")
                    }
                },
                actions = {
                    workspace?.let { ws ->
                        IconButton(
                            onClick = {
                                objectiveInput = ws.currentObjective.orEmpty()
                                showObjectiveDialog = true
                            }
                        ) {
                            Icon(Icons.Default.Edit, contentDescription = "Edit objective")
                        }
                        Box(modifier = Modifier.padding(end = 12.dp)) {
                            StatusChip(status = ws.status)
                        }
                    }
                }
            )
        },
        bottomBar = {
            if (workspace != null) {
                NavigationBar {
                    NavigationBarItem(
                        selected = selectedTabIndex == 0,
                        onClick = { selectedTabIndex = 0 },
                        icon = { Icon(Icons.Default.Dashboard, contentDescription = null) },
                        label = { Text("Overview") },
                        modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_OVERVIEW)
                    )
                    NavigationBarItem(
                        selected = selectedTabIndex == 3,
                        onClick = { selectedTabIndex = 3 },
                        icon = { Icon(Icons.Default.Book, contentDescription = null) },
                        label = { Text("Study") },
                        modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_LEARNING)
                    )
                    NavigationBarItem(
                        selected = selectedTabIndex == 6,
                        onClick = { selectedTabIndex = 6 },
                        icon = { Icon(Icons.AutoMirrored.Filled.Chat, contentDescription = null) },
                        label = { Text("Chat") }
                    )
                    NavigationBarItem(
                        selected = selectedTabIndex in listOf(1, 2, 4, 7),
                        onClick = { showMoreSheet = true },
                        icon = { Icon(Icons.Default.MoreHoriz, contentDescription = null) },
                        label = { Text("More") }
                    )
                }
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            val loadedWorkspace = workspace
            when {
                loadedWorkspace == null && isLoading -> {
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .testTag(AppTestTags.DETAIL_LOADING)
                            .semantics { liveRegion = LiveRegionMode.Polite },
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center
                    ) {
                        CircularProgressIndicator()
                        Spacer(modifier = Modifier.height(16.dp))
                        Text(
                            text = "Loading workspace…",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
                loadedWorkspace == null && errorMessage != null -> {
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(32.dp)
                            .testTag(AppTestTags.DETAIL_ERROR)
                            .semantics { liveRegion = LiveRegionMode.Polite },
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center
                    ) {
                        Text(
                            text = "This workspace couldn't load",
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.SemiBold
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = errorMessage ?: "Something went wrong.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            style = MaterialTheme.typography.bodyMedium
                        )
                        Spacer(modifier = Modifier.height(20.dp))
                        Button(onClick = { loadAllData() }) {
                            Text("Try again")
                        }
                    }
                }
                loadedWorkspace == null -> {
                    Box(modifier = Modifier.fillMaxSize())
                }
                else -> {
                    if (isLoading) {
                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    }

                    if (errorMessage != null) {
                        Surface(
                            color = MaterialTheme.colorScheme.errorContainer,
                            contentColor = MaterialTheme.colorScheme.onErrorContainer,
                            shape = MaterialTheme.shapes.small,
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(start = 16.dp, end = 16.dp, top = 12.dp)
                                .semantics { liveRegion = LiveRegionMode.Polite }
                        ) {
                            Row(
                                modifier = Modifier.padding(start = 12.dp, end = 4.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = errorMessage ?: "",
                                    style = MaterialTheme.typography.bodySmall,
                                    modifier = Modifier.weight(1f)
                                )
                                TextButton(onClick = { loadAllData() }) {
                                    Text("Retry")
                                }
                            }
                        }
                    }

                    Box(modifier = Modifier.fillMaxSize()) {
                        when (selectedTabIndex) {
                            0 -> WorkspaceOverviewTab(
                                workspace = loadedWorkspace,
                                match = match,
                                sourceCount = sourceCount,
                                questions = questions,
                                learning = learning,
                                onSelectTab = { selectedTabIndex = it },
                                matchError = matchError,
                                evidenceError = companyError ?: sourcesError,
                                learningError = learningError,
                                questionsError = questionsError
                            )
                            1 -> {
                                val message = matchError
                                if (message != null) {
                                    SectionErrorState(
                                        title = "Match analysis",
                                        message = message,
                                        onRetry = { loadAllData() }
                                    )
                                } else {
                                    MatchAnalysisTab(match = match)
                                }
                            }
                            2 -> CompanyDossierTab(
                                company = company,
                                sources = sources,
                                sourceCount = sourceCount,
                                hasMoreSources = sourceCursor != null,
                                isLoadingMoreSources = isLoadingMoreSources,
                                onLoadMoreSources = { loadMoreSources() },
                                errorMessage = companyError,
                                sourcesError = sourcesError,
                                onRetry = { loadAllData() },
                                role = role,
                                claims = claims,
                                isImportingJd = isImportingJd,
                                onImportJdUrl = ::importJdUrl
                            )
                            3 -> {
                                val message = learningError
                                if (message != null) {
                                    SectionErrorState(
                                        title = "Learning path",
                                        message = message,
                                        onRetry = { loadAllData() }
                                    )
                                } else {
                                    LearningPathTab(
                                        workspaceId = workspaceId,
                                        networkManager = networkManager,
                                        lessons = learning,
                                        onToggleCompleted = { toggleLesson(it) },
                                        onRefreshLessons = { loadAllData() },
                                        onSessionExpired = onSessionExpired
                                    )
                                }
                            }
                            4 -> {
                                val message = questionsError
                                if (message != null) {
                                    SectionErrorState(
                                        title = "Question book",
                                        message = message,
                                        onRetry = { loadAllData() }
                                    )
                                } else {
                                    QuestionBookTab(questions = questions, isLoading = isLoading)
                                }
                            }
                            6 -> StudyChatTab(
                                workspaceId = workspaceId,
                                networkManager = networkManager,
                                onSessionExpired = onSessionExpired
                            )
                            7 -> SkillsKnowledgeTab(
                                workspaceId = workspaceId,
                                networkManager = networkManager,
                                onSessionExpired = onSessionExpired
                            )
                        }
                    }
                }
            }
        }
    }

    if (showMoreSheet) {
        ModalBottomSheet(onDismissRequest = { showMoreSheet = false }) {
            Column(modifier = Modifier.fillMaxWidth().padding(bottom = 24.dp)) {
                Text(
                    text = "Workspace Sections",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp)
                )
                listOf(
                    1 to "Match Analysis",
                    7 to "Skills & Knowledge + Q&A",
                    2 to "Company, Role & Sources",
                    4 to "Question Bank"
                ).forEach { (tabIdx, title) ->
                    NavigationDrawerItem(
                        label = { Text(title) },
                        selected = selectedTabIndex == tabIdx,
                        onClick = {
                            selectedTabIndex = tabIdx
                            showMoreSheet = false
                        },
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 2.dp)
                    )
                }
            }
        }
    }

    if (showObjectiveDialog) {
        AlertDialog(
            onDismissRequest = { if (!isUpdatingObjective) showObjectiveDialog = false },
            title = { Text("Update preparation objective") },
            text = {
                OutlinedTextField(
                    value = objectiveInput,
                    onValueChange = { objectiveInput = it },
                    label = { Text("Objective prompt") },
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth()
                )
            },
            confirmButton = {
                Button(
                    onClick = ::saveObjective,
                    enabled = !isUpdatingObjective && objectiveInput.isNotBlank()
                ) {
                    Text(if (isUpdatingObjective) "Saving…" else "Save & Resume")
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { showObjectiveDialog = false },
                    enabled = !isUpdatingObjective
                ) {
                    Text("Cancel")
                }
            }
        )
    }
}

@Composable
private fun SectionErrorState(
    title: String,
    message: String,
    onRetry: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(32.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text(
            text = "$title unavailable",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = message,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center
        )
        Spacer(modifier = Modifier.height(16.dp))
        Button(onClick = onRetry) {
            Text("Try again")
        }
    }
}
