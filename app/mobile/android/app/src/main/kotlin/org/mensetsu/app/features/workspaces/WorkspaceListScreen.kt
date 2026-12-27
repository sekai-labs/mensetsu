package org.mensetsu.app.features.workspaces

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ExitToApp
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.SelectedPdf
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.app.core.theme.statusColors
import org.mensetsu.contracts.models.CreateWorkspaceRequestDto
import org.mensetsu.contracts.models.WorkspaceResponseDto
import org.mensetsu.contracts.models.WorkspaceStatus

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WorkspaceListScreen(
    networkManager: NetworkManager,
    onNavigateToDetail: (workspaceId: String) -> Unit,
    onNavigateToSettings: () -> Unit,
    onLogout: () -> Unit,
    onSessionExpired: () -> Unit = {}
) {
    var workspaces by remember { mutableStateOf<List<WorkspaceResponseDto>>(emptyList()) }
    var isInitialLoading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var selectedFilter by rememberSaveable { mutableStateOf("all") }

    var showCreateDialog by remember { mutableStateOf(false) }

    val coroutineScope = rememberCoroutineScope()

    fun loadWorkspaces() {
        if (isRefreshing) return
        if (workspaces.isEmpty()) isInitialLoading = true else isRefreshing = true
        errorMessage = null
        coroutineScope.launch {
            try {
                val list = withContext(Dispatchers.IO) {
                    val api = networkManager.getWorkspacesApi()
                    val loaded = mutableListOf<WorkspaceResponseDto>()
                    var cursor: String? = null
                    do {
                        val page = api.listWorkspaces(limit = 100, cursor = cursor)
                        loaded.addAll(page.items)
                        cursor = page.nextCursor
                    } while (cursor != null)
                    loaded
                }
                workspaces = list
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) {
                    onSessionExpired()
                } else {
                    errorMessage = networkManager.userFacingMessage(e)
                }
            } finally {
                isInitialLoading = false
                isRefreshing = false
            }
        }
    }

    LaunchedEffect(Unit) {
        loadWorkspaces()
    }

    val filteredList = remember(workspaces, selectedFilter) {
        when (selectedFilter) {
            "ready" -> workspaces.filter { it.status == WorkspaceStatus.ready }
            "processing" -> workspaces.filter {
                it.status == WorkspaceStatus.processing || it.status == WorkspaceStatus.pending
            }
            else -> workspaces
        }
    }

    Scaffold(
        modifier = Modifier.testTag(AppTestTags.WORKSPACE_LIST_SCREEN),
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            "Workspaces",
                            modifier = Modifier.semantics { heading() }
                        )
                        Text(
                            text = "Interview preparation register",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                },
                actions = {
                    if (isRefreshing) {
                        Box(
                            modifier = Modifier
                                .size(48.dp)
                                .testTag(AppTestTags.WORKSPACE_LIST_RETRY_BUTTON),
                            contentAlignment = Alignment.Center
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp
                            )
                        }
                    } else {
                        IconButton(
                            onClick = { loadWorkspaces() },
                            enabled = !isInitialLoading,
                            modifier = Modifier.testTag(AppTestTags.WORKSPACE_LIST_RETRY_BUTTON)
                        ) {
                            Icon(Icons.Default.Refresh, contentDescription = "Refresh workspaces")
                        }
                    }
                    IconButton(
                        onClick = onNavigateToSettings,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_SETTINGS)
                    ) {
                        Icon(Icons.Default.Settings, contentDescription = "LLM settings")
                    }
                    IconButton(
                        onClick = {
                            coroutineScope.launch {
                                try {
                                    withContext(Dispatchers.IO) {
                                        networkManager.getAuthApi().logout()
                                    }
                                } catch (_: Exception) {}
                                networkManager.clearSession()
                                onLogout()
                            }
                        },
                        modifier = Modifier.testTag(AppTestTags.BUTTON_LOGOUT)
                    ) {
                        Icon(Icons.Default.ExitToApp, contentDescription = "Log out")
                    }
                }
            )
        },
        floatingActionButton = {
            FloatingActionButton(
                onClick = { showCreateDialog = true },
                modifier = Modifier.testTag(AppTestTags.BUTTON_NEW_WORKSPACE)
            ) {
                Icon(Icons.Default.Add, contentDescription = "New workspace")
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            TabRow(
                selectedTabIndex = when (selectedFilter) {
                    "ready" -> 1
                    "processing" -> 2
                    else -> 0
                },
                modifier = Modifier.fillMaxWidth(),
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.primary
            ) {
                val readyCount = workspaces.count { it.status == WorkspaceStatus.ready }
                val processingCount = workspaces.count {
                    it.status == WorkspaceStatus.processing || it.status == WorkspaceStatus.pending
                }
                Tab(
                    selected = selectedFilter == "all",
                    onClick = { selectedFilter = "all" },
                    text = { Text("All (${workspaces.size})") },
                    modifier = Modifier.testTag(AppTestTags.FILTER_TAB_ALL)
                )
                Tab(
                    selected = selectedFilter == "ready",
                    onClick = { selectedFilter = "ready" },
                    text = { Text("Ready ($readyCount)") },
                    modifier = Modifier.testTag(AppTestTags.FILTER_TAB_READY)
                )
                Tab(
                    selected = selectedFilter == "processing",
                    onClick = { selectedFilter = "processing" },
                    text = { Text("Processing ($processingCount)") },
                    modifier = Modifier.testTag(AppTestTags.FILTER_TAB_PROCESSING)
                )
            }

            if (isRefreshing) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            if (errorMessage != null && workspaces.isNotEmpty()) {
                InlineErrorBanner(
                    message = errorMessage ?: "",
                    onRetry = { loadWorkspaces() }
                )
            }

            when {
                isInitialLoading && workspaces.isEmpty() -> {
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(24.dp)
                            .testTag(AppTestTags.WORKSPACE_LIST_LOADING)
                            .semantics { liveRegion = LiveRegionMode.Polite },
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center
                    ) {
                        NotebookLabel(
                            text = "REGISTER / LOADING",
                            color = notebookTeal()
                        )
                        Spacer(modifier = Modifier.height(14.dp))
                        CircularProgressIndicator()
                        Spacer(modifier = Modifier.height(14.dp))
                        Text(
                            text = "Loading workspaces…",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = "Fetching the workspace register from your server.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
                errorMessage != null && workspaces.isEmpty() -> {
                    val colors = statusColors(StatusTone.Failed)
                    Surface(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(24.dp)
                            .testTag(AppTestTags.WORKSPACE_LIST_ERROR)
                            .semantics { liveRegion = LiveRegionMode.Polite },
                        color = colors.container,
                        contentColor = colors.content,
                        shape = MaterialTheme.shapes.extraSmall
                    ) {
                        Column(
                            modifier = Modifier.padding(20.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center
                        ) {
                            NotebookLabel(text = "REGISTER / UNAVAILABLE", color = colors.content)
                            Spacer(modifier = Modifier.height(8.dp))
                            Text(
                                text = "Workspaces couldn't load",
                                style = MaterialTheme.typography.titleLarge,
                                fontWeight = FontWeight.SemiBold
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            Text(
                                text = errorMessage ?: "Something went wrong.",
                                style = MaterialTheme.typography.bodyMedium,
                                textAlign = androidx.compose.ui.text.style.TextAlign.Center
                            )
                            Spacer(modifier = Modifier.height(20.dp))
                            Button(onClick = { loadWorkspaces() }) {
                                Text("Try again")
                            }
                        }
                    }
                }
                filteredList.isEmpty() -> {
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(32.dp)
                            .testTag(AppTestTags.WORKSPACE_LIST_EMPTY),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center
                    ) {
                        NotebookLabel(
                            text = if (workspaces.isEmpty()) {
                                "REGISTER / EMPTY"
                            } else {
                                "REGISTER / NO MATCHES"
                            },
                            color = notebookTeal()
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = if (workspaces.isEmpty()) {
                                "No workspaces yet"
                            } else {
                                "No ${selectedFilter} workspaces"
                            },
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = if (workspaces.isEmpty()) {
                                "Create a workspace to start preparing for an interview."
                            } else {
                                "Change the filter to see the rest of your workspaces."
                            },
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            textAlign = androidx.compose.ui.text.style.TextAlign.Center
                        )
                        Spacer(modifier = Modifier.height(16.dp))
                        if (workspaces.isEmpty()) {
                            Button(onClick = { showCreateDialog = true }) {
                                Text("New workspace")
                            }
                        } else {
                            TextButton(onClick = { selectedFilter = "all" }) {
                                Text("Show all workspaces")
                            }
                        }
                    }
                }
                else -> {
                    Box(
                        modifier = Modifier.fillMaxSize(),
                        contentAlignment = Alignment.TopCenter
                    ) {
                        LazyColumn(
                            modifier = Modifier
                                .fillMaxHeight()
                                .widthIn(max = 840.dp),
                            contentPadding = PaddingValues(
                                start = 20.dp,
                                end = 20.dp,
                                top = 16.dp,
                                bottom = 96.dp
                            ),
                            verticalArrangement = Arrangement.spacedBy(0.dp)
                        ) {
                            item {
                                NotebookLabel(
                                    text = "WORKSPACE REGISTER / ${filteredList.size} " +
                                        (if (filteredList.size == 1) "ENTRY" else "ENTRIES"),
                                    color = notebookTeal()
                                )
                                Spacer(modifier = Modifier.height(6.dp))
                                NotebookRule()
                            }
                            items(filteredList, key = { it.id }) { ws ->
                                WorkspaceCard(
                                    workspace = ws,
                                    onClick = { onNavigateToDetail(ws.id) }
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreateDialog) {
        CreateWorkspaceDialog(
            networkManager = networkManager,
            onDismiss = { showCreateDialog = false },
            onCreated = { newWs ->
                showCreateDialog = false
                loadWorkspaces()
                onNavigateToDetail(newWs.id)
            }
        )
    }
}

fun WorkspaceStatus.toStatusTone(): StatusTone = when (this) {
    WorkspaceStatus.ready -> StatusTone.Ready
    WorkspaceStatus.processing -> StatusTone.Processing
    WorkspaceStatus.failed -> StatusTone.Failed
    else -> StatusTone.Neutral
}

@Composable
private fun InlineErrorBanner(message: String, onRetry: () -> Unit) {
    val colors = statusColors(StatusTone.Failed)
    Surface(
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall,
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 20.dp, end = 20.dp, top = 12.dp)
            .semantics { liveRegion = LiveRegionMode.Polite }
    ) {
        Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
            NotebookLabel(text = "REGISTER / STALE DATA", color = colors.content)
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = message,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f)
                )
                TextButton(onClick = onRetry) {
                    Text("Retry")
                }
            }
        }
    }
}

@Composable
fun WorkspaceCard(
    workspace: WorkspaceResponseDto,
    onClick: () -> Unit
) {
    val tone = workspace.status.toStatusTone()
    val toneColors = statusColors(tone)
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("${AppTestTags.WORKSPACE_ITEM_PREFIX}${workspace.id}")
            .clickable(
                onClickLabel = "Open workspace ${workspace.companyName}",
                onClick = onClick
            )
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .defaultMinSize(minHeight = 72.dp)
                .padding(vertical = 14.dp),
            verticalAlignment = Alignment.Top
        ) {
            NotebookLabel(
                text = workspace.id.takeLast(6).uppercase(),
                modifier = Modifier
                    .width(52.dp)
                    .padding(top = 3.dp),
                color = notebookTeal()
            )
            Column(modifier = Modifier.weight(1f)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    Text(
                        text = workspace.companyName,
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    StatusChip(status = workspace.status)
                }
                Spacer(modifier = Modifier.height(2.dp))
                Text(
                    text = workspace.roleTitle,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    NotebookLabel(
                        text = workspace.currentPhase.value
                            .replace('_', ' ')
                            .uppercase()
                    )
                    Text(
                        text = "${workspace.progressPercent.coerceIn(0, 100)}% READY",
                        style = MaterialTheme.typography.labelSmall,
                        color = toneColors.content
                    )
                }
                Spacer(modifier = Modifier.height(6.dp))
                LinearProgressIndicator(
                    progress = { (workspace.progressPercent.coerceIn(0, 100)) / 100f },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(3.dp),
                    color = toneColors.content,
                    trackColor = MaterialTheme.colorScheme.surfaceVariant
                )
            }
        }
        NotebookRule()
    }
}

@Composable
fun StatusChip(status: WorkspaceStatus) {
    val colors = statusColors(status.toStatusTone())
    Surface(
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall
    ) {
        Text(
            text = status.value.uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
        )
    }
}

@Composable
fun CreateWorkspaceDialog(
    networkManager: NetworkManager,
    onDismiss: () -> Unit,
    onCreated: (WorkspaceResponseDto) -> Unit
) {
    var company by remember { mutableStateOf("") }
    var role by remember { mutableStateOf("") }
    var resumeText by remember { mutableStateOf("") }
    var jobDesc by remember { mutableStateOf("") }
    var jdUrl by remember { mutableStateOf("") }
    var companyUrlsText by remember { mutableStateOf("") }
    var usePdf by remember { mutableStateOf(false) }
    var selectedPdf by remember { mutableStateOf<SelectedPdf?>(null) }

    var isSubmitting by remember { mutableStateOf(false) }
    var dialogError by remember { mutableStateOf<String?>(null) }

    val coroutineScope = rememberCoroutineScope()
    val context = LocalContext.current
    val pdfPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            coroutineScope.launch {
                try {
                    selectedPdf = withContext(Dispatchers.IO) {
                        networkManager.inspectPdf(context.contentResolver, uri)
                    }
                    dialogError = null
                } catch (e: Exception) {
                    dialogError = e.message ?: "Cannot read the selected PDF."
                }
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!isSubmitting) onDismiss() },
        title = {
            Column {
                NotebookLabel(text = "NEW ENTRY / WORKSPACE", color = notebookTeal())
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    "New workspace",
                    modifier = Modifier.semantics { heading() }
                )
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
                    .padding(vertical = 4.dp)
            ) {
                Text(
                    text = "Create an evidence-backed interview workspace with résumé text or a PDF and job description.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(12.dp))

                if (dialogError != null) {
                    val colors = statusColors(StatusTone.Failed)
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .semantics { liveRegion = LiveRegionMode.Polite },
                        color = colors.container,
                        contentColor = colors.content,
                        shape = MaterialTheme.shapes.extraSmall
                    ) {
                        Column(modifier = Modifier.padding(10.dp)) {
                            NotebookLabel(
                                text = "NEW ENTRY / CANNOT CREATE",
                                color = colors.content
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = dialogError ?: "",
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.testTag(AppTestTags.CREATE_WORKSPACE_ERROR)
                            )
                        }
                    }
                    Spacer(modifier = Modifier.height(10.dp))
                }

                OutlinedTextField(
                    value = company,
                    onValueChange = { company = it },
                    label = { Text("Company Name *") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag(AppTestTags.INPUT_CREATE_COMPANY)
                )
                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = role,
                    onValueChange = { role = it },
                    label = { Text("Role Title *") },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag(AppTestTags.INPUT_CREATE_ROLE)
                )
                Spacer(modifier = Modifier.height(8.dp))

                Row(verticalAlignment = Alignment.CenterVertically) {
                    FilterChip(
                        selected = !usePdf,
                        onClick = { usePdf = false },
                        label = { Text("Paste text") },
                        enabled = !isSubmitting,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_CREATE_TEXT_MODE)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    FilterChip(
                        selected = usePdf,
                        onClick = { usePdf = true },
                        label = { Text("Upload PDF") },
                        enabled = !isSubmitting,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_CREATE_PDF_MODE)
                    )
                }
                if (usePdf) {
                    Button(
                        onClick = { pdfPicker.launch(arrayOf("application/pdf")) },
                        enabled = !isSubmitting,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_CREATE_PICK_PDF)
                    ) {
                        Text("Choose PDF")
                    }
                    Text(
                        selectedPdf?.filename ?: "PDF up to 5 MiB",
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.testTag(AppTestTags.CREATE_PDF_FILENAME)
                    )
                } else {
                    OutlinedTextField(
                        value = resumeText,
                        onValueChange = { resumeText = it },
                        label = { Text("Résumé Text") },
                        minLines = 3,
                        maxLines = 5,
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag(AppTestTags.INPUT_CREATE_RESUME_TEXT)
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = jobDesc,
                    onValueChange = { jobDesc = it },
                    label = { Text("Job Description") },
                    minLines = 3,
                    maxLines = 5,
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag(AppTestTags.INPUT_CREATE_JOB_DESC)
                )
                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = jdUrl,
                    onValueChange = { jdUrl = it },
                    label = { Text("Job Posting URL (optional)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = companyUrlsText,
                    onValueChange = { companyUrlsText = it },
                    label = { Text("Company URLs (comma-separated, optional)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    if (isSubmitting) return@Button
                    dialogError = null
                    isSubmitting = true
                    coroutineScope.launch {
                        try {
                            val companyName = company.trim()
                            val roleTitle = role.trim()
                            val description = jobDesc.trim()
                            val created = withContext(Dispatchers.IO) {
                                if (usePdf) {
                                    val document = selectedPdf ?: error("Choose a PDF résumé.")
                                    networkManager.createWorkspaceWithPdf(
                                        context.contentResolver, document,
                                        companyName, roleTitle, description
                                    )
                                } else {
                                    val urls = companyUrlsText.split(",")
                                        .map { it.trim() }
                                        .filter { it.isNotEmpty() }
                                    networkManager.getWorkspacesApi().createWorkspace(
                                        CreateWorkspaceRequestDto(
                                            companyName = companyName,
                                            roleTitle = roleTitle,
                                            resumeText = resumeText.trim().ifEmpty { null },
                                            jobDescription = description.ifEmpty { null },
                                            jdUrl = jdUrl.trim().ifEmpty { null },
                                            companyUrls = urls
                                        )
                                    )
                                }
                            }
                            isSubmitting = false
                            onCreated(created)
                        } catch (e: Exception) {
                            isSubmitting = false
                            dialogError = e.message ?: "Failed to create workspace."
                        }
                    }
                },
                enabled = !isSubmitting && company.isNotBlank() && role.isNotBlank() && (!usePdf || selectedPdf != null),
                modifier = Modifier.testTag(AppTestTags.BUTTON_CREATE_SUBMIT)
            ) {
                if (isSubmitting) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary
                        )
                        Text("Creating…")
                    }
                } else {
                    Text("Create")
                }
            }
        },
        dismissButton = {
            TextButton(
                onClick = onDismiss,
                enabled = !isSubmitting,
                modifier = Modifier.testTag(AppTestTags.BUTTON_CREATE_CANCEL)
            ) {
                Text("Cancel")
            }
        },
        modifier = Modifier.testTag(AppTestTags.DIALOG_CREATE_WORKSPACE)
    )
}
