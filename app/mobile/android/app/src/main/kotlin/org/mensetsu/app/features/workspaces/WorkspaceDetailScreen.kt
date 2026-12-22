package org.mensetsu.app.features.workspaces

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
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
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.features.company.CompanyDossierTab
import org.mensetsu.app.features.learning.LearningPathTab
import org.mensetsu.app.features.match.MatchAnalysisTab
import org.mensetsu.app.features.questions.QuestionBookTab
import org.mensetsu.app.features.settings.LlmSettingsScreen
import org.mensetsu.contracts.infrastructure.Serializer
import org.mensetsu.contracts.models.CompanyDossierResponseDto
import org.mensetsu.contracts.models.SourceCitationResponseDto
import org.mensetsu.contracts.models.InterviewQuestion
import org.mensetsu.contracts.models.LearningUnit
import org.mensetsu.contracts.models.MatchAnalysis
import org.mensetsu.contracts.models.WorkspaceResponseDto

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
                        Icon(Icons.Default.ArrowBack, contentDescription = "Back to workspaces")
                    }
                },
                actions = {
                    workspace?.let { ws ->
                        Box(modifier = Modifier.padding(end = 12.dp)) {
                            StatusChip(status = ws.status)
                        }
                    }
                }
            )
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
                    ScrollableTabRow(
                        selectedTabIndex = selectedTabIndex,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Tab(
                            selected = selectedTabIndex == 0,
                            onClick = { selectedTabIndex = 0 },
                            text = { Text("Overview") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_OVERVIEW)
                        )
                        Tab(
                            selected = selectedTabIndex == 1,
                            onClick = { selectedTabIndex = 1 },
                            text = { Text("Match") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_MATCH)
                        )
                        Tab(
                            selected = selectedTabIndex == 2,
                            onClick = { selectedTabIndex = 2 },
                            text = { Text("Company") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_COMPANY)
                        )
                        Tab(
                            selected = selectedTabIndex == 3,
                            onClick = { selectedTabIndex = 3 },
                            text = { Text("Learning") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_LEARNING)
                        )
                        Tab(
                            selected = selectedTabIndex == 4,
                            onClick = { selectedTabIndex = 4 },
                            text = { Text("Questions") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_QUESTIONS)
                        )
                        Tab(
                            selected = selectedTabIndex == 5,
                            onClick = { selectedTabIndex = 5 },
                            text = { Text("LLM") },
                            modifier = Modifier.testTag(AppTestTags.DETAIL_TAB_SETTINGS)
                        )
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
                                onRetry = { loadAllData() }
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
                                        lessons = learning,
                                        onToggleCompleted = { toggleLesson(it) }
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
                            5 -> LlmSettingsScreen(
                                networkManager = networkManager,
                                onSessionExpired = onSessionExpired
                            )
                        }
                    }
                }
            }
        }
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
