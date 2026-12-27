package org.mensetsu.app.features.settings

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.EndpointValidator
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.*
import org.mensetsu.contracts.models.LlmConfigItemDto
import org.mensetsu.contracts.models.ModelRoutingConfigDto
import org.mensetsu.contracts.models.TokenUsageCursorDto
import org.mensetsu.contracts.models.TokenUsageResponseDto
import org.mensetsu.contracts.models.TokenUsageRowDto
import org.mensetsu.contracts.models.UpdateCandidateProfileRequestDto
import org.mensetsu.contracts.models.UpsertLlmConfigRequestDto
import java.text.NumberFormat

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LlmSettingsScreen(
    networkManager: NetworkManager,
    onBack: (() -> Unit)? = null,
    onEndpointChanged: (() -> Unit)? = null,
    onSessionExpired: () -> Unit = {}
) {
    var selectedTab by remember { mutableIntStateOf(0) }

    var settings by remember { mutableStateOf<List<LlmConfigItemDto>>(emptyList()) }
    var isLoadingSettings by remember { mutableStateOf(true) }
    var settingsErrorMessage by remember { mutableStateOf<String?>(null) }
    var editingConfig by remember { mutableStateOf<LlmConfigItemDto?>(null) }

    var endpointInput by remember { mutableStateOf(networkManager.getBaseUrl()) }
    var endpointError by remember { mutableStateOf<String?>(null) }
    var endpointSuccessMessage by remember { mutableStateOf<String?>(null) }

    var tokenUsageResponse by remember { mutableStateOf<TokenUsageResponseDto?>(null) }
    var olderRows by remember { mutableStateOf<List<TokenUsageRowDto>>(emptyList()) }
    var isTokenLoading by remember { mutableStateOf(false) }
    var tokenErrorMessage by remember { mutableStateOf<String?>(null) }
    var isLoadingOlder by remember { mutableStateOf(false) }
    var olderErrorMessage by remember { mutableStateOf<String?>(null) }
    var nextCursor by remember { mutableStateOf<TokenUsageCursorDto?>(null) }

    var targetRole by remember { mutableStateOf("") }
    var profileLocation by remember { mutableStateOf("") }
    var linkedinUrl by remember { mutableStateOf("") }
    var githubUrl by remember { mutableStateOf("") }
    var isSavingProfile by remember { mutableStateOf(false) }
    var routingSlots by remember { mutableStateOf<Map<String, ModelRoutingConfigDto>>(emptyMap()) }

    val coroutineScope = rememberCoroutineScope()

    fun handledBySessionExpiry(error: Exception): Boolean {
        if (networkManager.isSessionExpired(error)) {
            onSessionExpired()
            return true
        }
        return false
    }

    fun loadSettings() {
        isLoadingSettings = true
        settingsErrorMessage = null
        coroutineScope.launch {
            try {
                val list = withContext(Dispatchers.IO) {
                    networkManager.getSettingsApi().getLlmSettings()
                }
                settings = list
                isLoadingSettings = false
            } catch (e: Exception) {
                isLoadingSettings = false
                if (!handledBySessionExpiry(e)) {
                    settingsErrorMessage = networkManager.userFacingMessage(e)
                }
            }
        }
    }

    fun loadTokenUsage() {
        if (isTokenLoading || isLoadingOlder) return
        isTokenLoading = true
        tokenErrorMessage = null
        olderRows = emptyList()
        olderErrorMessage = null
        coroutineScope.launch {
            try {
                val res = withContext(Dispatchers.IO) {
                    networkManager.getTokenUsageApi().userTokenUsage()
                }
                tokenUsageResponse = res
                nextCursor = res.nextCursor
            } catch (e: Exception) {
                if (!handledBySessionExpiry(e)) {
                    tokenErrorMessage = networkManager.userFacingMessage(e)
                }
            } finally {
                isTokenLoading = false
            }
        }
    }

    fun loadOlderTokens() {
        if (isTokenLoading || isLoadingOlder) return
        val cursor = nextCursor ?: return
        isLoadingOlder = true
        olderErrorMessage = null
        coroutineScope.launch {
            try {
                val res = withContext(Dispatchers.IO) {
                    networkManager.getTokenUsageApi().userTokenUsage(
                        beforeTimestamp = cursor.beforeTimestamp,
                        beforeEventId = cursor.beforeEventId
                    )
                }
                olderRows = olderRows + res.items
                nextCursor = res.nextCursor
                tokenUsageResponse = tokenUsageResponse?.copy(totals = res.totals)
            } catch (e: Exception) {
                if (!handledBySessionExpiry(e)) {
                    olderErrorMessage = networkManager.userFacingMessage(e)
                }
            } finally {
                isLoadingOlder = false
            }
        }
    }

    LaunchedEffect(Unit) {
        loadSettings()
    }

    LaunchedEffect(selectedTab) {
        if (selectedTab == 1 && tokenUsageResponse == null && !isTokenLoading) {
            loadTokenUsage()
        }
        if (selectedTab == 2) {
            withContext(Dispatchers.IO) {
                runCatching { networkManager.getSettingsApi().getCandidateProfile() }
                    .onSuccess { p ->
                        targetRole = p.targetRole.orEmpty()
                        profileLocation = p.location.orEmpty()
                        linkedinUrl = p.linkedinUrl.orEmpty()
                        githubUrl = p.githubUrl.orEmpty()
                    }
                runCatching { networkManager.getSettingsApi().getUserRouting() }
                    .onSuccess { r -> routingSlots = r.slots }
            }
        }
    }

    Scaffold(
        modifier = Modifier.testTag(AppTestTags.SETTINGS_SCREEN),
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            "Settings",
                            modifier = Modifier.semantics { heading() }
                        )
                        Text(
                            text = "Configuration register",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                },
                navigationIcon = {
                    if (onBack != null) {
                        IconButton(onClick = onBack) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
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
            TabRow(
                selectedTabIndex = selectedTab,
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.primary,
                indicator = { tabPositions ->
                    TabRowDefaults.SecondaryIndicator(
                        modifier = Modifier.tabIndicatorOffset(tabPositions[selectedTab]),
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            ) {
                Tab(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    text = {
                        Text(
                            text = "Providers",
                            fontWeight = if (selectedTab == 0) FontWeight.SemiBold else FontWeight.Normal
                        )
                    }
                )
                Tab(
                    selected = selectedTab == 1,
                    onClick = { selectedTab = 1 },
                    text = {
                        Text(
                            text = "Token Usage",
                            fontWeight = if (selectedTab == 1) FontWeight.SemiBold else FontWeight.Normal
                        )
                    }
                )
                Tab(
                    selected = selectedTab == 2,
                    onClick = { selectedTab = 2 },
                    text = {
                        Text(
                            text = "Profile",
                            fontWeight = if (selectedTab == 2) FontWeight.SemiBold else FontWeight.Normal
                        )
                    }
                )
            }

            if (selectedTab == 0) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 20.dp, vertical = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(0.dp)
                ) {
                    item {
                        NotebookLabel(text = "SETTINGS / PROVIDERS", color = notebookTeal())
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = "Server & provider configuration",
                            style = MaterialTheme.typography.headlineMedium,
                            modifier = Modifier.semantics { heading() }
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = "Configured self-hosted Rust API endpoint. Changing this clears credentials and resets your session.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Spacer(modifier = Modifier.height(18.dp))
                        NotebookSectionHeader(
                            index = "01",
                            title = "Server endpoint",
                            meta = "SESSION RESET"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = MaterialTheme.shapes.extraSmall,
                            color = MaterialTheme.colorScheme.surface,
                            border = BorderStroke(1.dp, notebookRule())
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(16.dp)
                            ) {
                                if (endpointError != null) {
                                    EndpointProblemCallout(message = endpointError ?: "")
                                    Spacer(modifier = Modifier.height(10.dp))
                                }
                                if (endpointSuccessMessage != null) {
                                    val colors = statusColors(StatusTone.Ready)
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
                                                text = "ENDPOINT / UNCHANGED",
                                                color = colors.content
                                            )
                                            Spacer(modifier = Modifier.height(4.dp))
                                            Text(
                                                text = endpointSuccessMessage ?: "",
                                                style = MaterialTheme.typography.bodySmall
                                            )
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(10.dp))
                                }
                                OutlinedTextField(
                                    value = endpointInput,
                                    onValueChange = {
                                        endpointInput = it
                                        endpointError = null
                                        endpointSuccessMessage = null
                                    },
                                    label = { Text("Server base URL") },
                                    singleLine = true,
                                    isError = endpointError != null,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .testTag(AppTestTags.SETTINGS_INPUT_SERVER_URL)
                                )
                                Spacer(modifier = Modifier.height(12.dp))
                                Button(
                                    onClick = {
                                        endpointError = null
                                        endpointSuccessMessage = null
                                        when (val res = EndpointValidator.validate(endpointInput)) {
                                            is EndpointValidator.ValidationResult.Valid -> {
                                                val newUrl = res.normalizedUrl
                                                if (networkManager.getBaseUrl() == newUrl) {
                                                    endpointSuccessMessage = "Server URL unchanged."
                                                } else {
                                                    networkManager.setBaseUrl(newUrl)
                                                    endpointInput = newUrl
                                                    onEndpointChanged?.invoke()
                                                }
                                            }
                                            is EndpointValidator.ValidationResult.Invalid -> {
                                                endpointError = res.reason
                                            }
                                        }
                                    },
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .heightIn(min = 48.dp)
                                        .testTag(AppTestTags.SETTINGS_BUTTON_SAVE_SERVER_URL)
                                ) {
                                    Text("Update server URL")
                                }
                                Spacer(modifier = Modifier.height(8.dp))
                                NotebookLabel(
                                    text = "VALIDATED LOCALLY · A NEW URL SIGNS YOU OUT",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    }

                    item {
                        Spacer(modifier = Modifier.height(24.dp))
                        NotebookSectionHeader(
                            index = "02",
                            title = "Provider keys",
                            meta = "${settings.size} IN REGISTER"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = "Configure underlying LLM provider keys for research synthesis and interview questions.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                    }

                    when {
                        isLoadingSettings -> {
                            item {
                                RegisterLoadingState(
                                    label = "PROVIDERS / LOADING",
                                    message = "Loading provider configuration…"
                                )
                            }
                        }
                        settingsErrorMessage != null -> {
                            item {
                                RegisterErrorState(
                                    label = "PROVIDERS / UNAVAILABLE",
                                    message = settingsErrorMessage ?: "Error loading settings",
                                    onRetry = { loadSettings() }
                                )
                            }
                        }
                        settings.isEmpty() -> {
                            item {
                                RegisterEmptyState(
                                    label = "PROVIDERS / EMPTY",
                                    title = "No LLM providers configured yet.",
                                    detail = "Add a provider key below to enable research synthesis and interview questions."
                                )
                            }
                        }
                        else -> {
                            items(settings, key = { it.provider }) { config ->
                                ProviderKeyRow(
                                    index = settings.indexOf(config) + 1,
                                    config = config,
                                    onEdit = { editingConfig = config }
                                )
                            }
                        }
                    }
                }
            } else if (selectedTab == 1) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 20.dp, vertical = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(0.dp)
                ) {
                    item {
                        NotebookLabel(text = "SETTINGS / TOKEN USAGE", color = notebookTeal())
                        Spacer(modifier = Modifier.height(4.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.Top
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "Token usage",
                                    style = MaterialTheme.typography.headlineMedium,
                                    modifier = Modifier.semantics { heading() }
                                )
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = "Per-model-request totals from recorded provider responses.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            OutlinedButton(
                                onClick = { loadTokenUsage() },
                                enabled = !isTokenLoading && !isLoadingOlder,
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                            ) {
                                if (isTokenLoading) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(14.dp),
                                        strokeWidth = 2.dp,
                                        color = MaterialTheme.colorScheme.primary
                                    )
                                } else {
                                    Icon(
                                        Icons.Default.Refresh,
                                        contentDescription = null,
                                        modifier = Modifier.size(14.dp)
                                    )
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(if (isTokenLoading) "Loading…" else "Refresh")
                            }
                        }
                        Spacer(modifier = Modifier.height(18.dp))
                        NotebookSectionHeader(
                            index = "01",
                            title = "Usage totals",
                            meta = "RECORDED"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                    }

                    item {
                        val totals = tokenUsageResponse?.totals
                        Column(modifier = Modifier.fillMaxWidth()) {
                            Spacer(modifier = Modifier.height(12.dp))
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(16.dp)
                            ) {
                                KpiValue(
                                    modifier = Modifier.weight(1f),
                                    title = "REQUESTS",
                                    value = formatNumber(totals?.requestCount ?: 0L)
                                )
                                KpiValue(
                                    modifier = Modifier.weight(1f),
                                    title = "INPUT TOKENS",
                                    value = formatNumber(totals?.inputTokens ?: 0L)
                                )
                            }
                            Spacer(modifier = Modifier.height(10.dp))
                            NotebookRule()
                            Spacer(modifier = Modifier.height(10.dp))
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(16.dp)
                            ) {
                                KpiValue(
                                    modifier = Modifier.weight(1f),
                                    title = "OUTPUT TOKENS",
                                    value = formatNumber(totals?.outputTokens ?: 0L)
                                )
                                KpiValue(
                                    modifier = Modifier.weight(1f),
                                    title = "ALL TOKENS",
                                    value = formatNumber(totals?.totalTokens ?: 0L),
                                    isAccent = true
                                )
                            }
                            Spacer(modifier = Modifier.height(20.dp))
                        }
                    }

                    item {
                        NotebookSectionHeader(
                            index = "02",
                            title = "Request history",
                            meta = "PAGED"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                    }

                    when {
                        isTokenLoading && tokenUsageResponse == null -> {
                            item {
                                RegisterLoadingState(
                                    label = "HISTORY / LOADING",
                                    message = "Loading recorded model requests…"
                                )
                            }
                        }
                        tokenErrorMessage != null && tokenUsageResponse == null -> {
                            item {
                                RegisterErrorState(
                                    label = "HISTORY / UNAVAILABLE",
                                    message = tokenErrorMessage ?: "Failed to load token usage",
                                    onRetry = { loadTokenUsage() }
                                )
                            }
                        }
                        else -> {
                            if (tokenErrorMessage != null) {
                                item {
                                    InlineRetryNotice(
                                        label = "HISTORY / STALE DATA",
                                        message = tokenErrorMessage ?: "",
                                        onRetry = { loadTokenUsage() }
                                    )
                                }
                            }
                            val allRows = (tokenUsageResponse?.items.orEmpty()) + olderRows
                            if (allRows.isEmpty()) {
                                item {
                                    RegisterEmptyState(
                                        label = "HISTORY / EMPTY",
                                        title = "No model request usage has been recorded yet.",
                                        detail = "Totals will appear here after provider requests are recorded."
                                    )
                                }
                            } else {
                                item {
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .padding(horizontal = 12.dp, vertical = 8.dp),
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        NotebookLabel(text = "MODEL / AGENT")
                                        NotebookLabel(text = "TOKENS (TOTAL)")
                                    }
                                }
                                item {
                                    NotebookRule()
                                }

                                items(allRows, key = { it.id }) { row ->
                                    TokenUsageHistoryRow(item = row)
                                    NotebookRule()
                                }

                                item {
                                    Column(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .padding(vertical = 10.dp),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        NotebookLabel(
                                            text = "${allRows.size} REQUESTS LOADED · AGGREGATE COVERS " +
                                                formatNumber(tokenUsageResponse?.totals?.requestCount ?: 0L)
                                        )

                                        if (olderErrorMessage != null) {
                                            Text(
                                                text = olderErrorMessage ?: "",
                                                color = notebookRust(),
                                                fontSize = 12.sp
                                            )
                                        }

                                        if (nextCursor != null) {
                                            OutlinedButton(
                                                onClick = { loadOlderTokens() },
                                                enabled = !isLoadingOlder && !isTokenLoading,
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .heightIn(min = 48.dp)
                                            ) {
                                                if (isLoadingOlder) {
                                                    CircularProgressIndicator(
                                                        modifier = Modifier.size(16.dp),
                                                        strokeWidth = 2.dp,
                                                        color = MaterialTheme.colorScheme.primary
                                                    )
                                                    Spacer(modifier = Modifier.width(6.dp))
                                                    Text("Loading older requests…")
                                                } else {
                                                    Text("Load older requests")
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            } else if (selectedTab == 2) {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    item {
                        StudioSectionHeader(title = "Candidate Profile")
                        StudioCard {
                            OutlinedTextField(
                                value = targetRole,
                                onValueChange = { targetRole = it },
                                label = { Text("Target role") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = profileLocation,
                                onValueChange = { profileLocation = it },
                                label = { Text("Location") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = linkedinUrl,
                                onValueChange = { linkedinUrl = it },
                                label = { Text("LinkedIn URL") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = githubUrl,
                                onValueChange = { githubUrl = it },
                                label = { Text("GitHub URL") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(12.dp))
                            Button(
                                onClick = {
                                    if (isSavingProfile) return@Button
                                    isSavingProfile = true
                                    coroutineScope.launch {
                                        runCatching {
                                            withContext(Dispatchers.IO) {
                                                networkManager.getSettingsApi().updateCandidateProfile(
                                                    UpdateCandidateProfileRequestDto(
                                                        excludedKeywords = emptyList(),
                                                        requiredKeywords = emptyList(),
                                                        targetLocations = emptyList(),
                                                        targetRole = targetRole.trim().ifEmpty { null },
                                                        location = profileLocation.trim().ifEmpty { null },
                                                        linkedinUrl = linkedinUrl.trim().ifEmpty { null },
                                                        githubUrl = githubUrl.trim().ifEmpty { null }
                                                    )
                                                )
                                            }
                                        }
                                        isSavingProfile = false
                                    }
                                },
                                enabled = !isSavingProfile,
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Text(if (isSavingProfile) "Saving…" else "Save Profile")
                            }
                        }
                    }

                    item {
                        StudioSectionHeader(
                            title = "Model Routing",
                            meta = "${routingSlots.size} slots"
                        )
                    }

                    if (routingSlots.isEmpty()) {
                        item {
                            StudioCard {
                                Text(
                                    text = "Using default provider routing.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    } else {
                        items(routingSlots.entries.sortedBy { it.key }) { (slot, cfg) ->
                            StudioCard {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(slot, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                    StudioPill(text = cfg.primary.providerKey, tone = StatusTone.Ready)
                                }
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = cfg.primary.model,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    if (editingConfig != null) {
        val config = editingConfig!!
        var apiKey by remember { mutableStateOf("") }
        var isSaving by remember { mutableStateOf(false) }
        var saveError by remember { mutableStateOf<String?>(null) }

        AlertDialog(
            onDismissRequest = { if (!isSaving) editingConfig = null },
            title = {
                Column {
                    NotebookLabel(text = "PROVIDER / KEY", color = notebookTeal())
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Configure ${config.provider.uppercase()} key",
                        modifier = Modifier.semantics { heading() }
                    )
                }
            },
            text = {
                Column {
                    Text("Provide a custom API key for ${config.provider}. The key is sent once to your server.")
                    Spacer(modifier = Modifier.height(12.dp))
                    if (saveError != null) {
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
                                NotebookLabel(text = "KEY / SAVE FAILED", color = colors.content)
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = saveError ?: "",
                                    style = MaterialTheme.typography.bodySmall
                                )
                            }
                        }
                        Spacer(modifier = Modifier.height(8.dp))
                    }
                    OutlinedTextField(
                        value = apiKey,
                        onValueChange = { apiKey = it },
                        label = { Text("API key") },
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true,
                        isError = saveError != null,
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag(AppTestTags.SETTINGS_KEY_INPUT)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        isSaving = true
                        saveError = null
                        coroutineScope.launch {
                            try {
                                val req = UpsertLlmConfigRequestDto(
                                    provider = config.provider,
                                    apiKey = apiKey.trim(),
                                    isShared = config.isShared
                                )
                                withContext(Dispatchers.IO) {
                                    networkManager.getSettingsApi().upsertLlmSetting(req)
                                }
                                isSaving = false
                                editingConfig = null
                                loadSettings()
                            } catch (e: Exception) {
                                isSaving = false
                                if (!handledBySessionExpiry(e)) {
                                    saveError = networkManager.userFacingMessage(e)
                                }
                            }
                        }
                    },
                    enabled = !isSaving && apiKey.isNotBlank(),
                    modifier = Modifier.testTag(AppTestTags.SETTINGS_SAVE_BUTTON)
                ) {
                    if (isSaving) {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = MaterialTheme.colorScheme.onPrimary
                            )
                            Text("Saving…")
                        }
                    } else {
                        Text("Save")
                    }
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { editingConfig = null },
                    enabled = !isSaving
                ) {
                    Text("Cancel")
                }
            }
        )
    }
}

@Composable
private fun KpiValue(
    modifier: Modifier = Modifier,
    title: String,
    value: String,
    isAccent: Boolean = false
) {
    Column(modifier = modifier) {
        NotebookLabel(text = title)
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.headlineMedium.copy(fontFeatureSettings = "tnum"),
            color = if (isAccent) notebookTeal() else MaterialTheme.colorScheme.onSurface
        )
    }
}

@Composable
private fun ProviderKeyRow(
    index: Int,
    config: LlmConfigItemDto,
    onEdit: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("${AppTestTags.SETTINGS_PROVIDER_PREFIX}${config.provider}")
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .defaultMinSize(minHeight = 72.dp)
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.Top
        ) {
            NotebookLabel(
                text = "P${index.toString().padStart(2, '0')}",
                modifier = Modifier
                    .width(44.dp)
                    .padding(top = 3.dp),
                color = notebookTeal()
            )
            Column(modifier = Modifier.weight(1f)) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = config.provider.uppercase(),
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold
                    )
                    NotebookStamp(
                        text = if (config.hasKey) "Key set" else "No key",
                        tone = if (config.hasKey) StatusTone.Ready else StatusTone.Neutral
                    )
                }
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = if (config.hasKey) {
                        config.maskedKey ?: "Key configured"
                    } else {
                        "Not configured"
                    },
                    fontFamily = FontFamily.Monospace,
                    fontSize = 12.sp,
                    color = if (config.hasKey) notebookTeal() else MaterialTheme.colorScheme.onSurfaceVariant
                )
                if (!config.modelChat.isNullOrBlank()) {
                    Spacer(modifier = Modifier.height(4.dp))
                    NotebookLabel(text = "CHAT · ${config.modelChat}")
                }
            }
            Spacer(modifier = Modifier.width(8.dp))
            Button(
                onClick = onEdit,
                modifier = Modifier.heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Icon(
                    Icons.Default.Edit,
                    contentDescription = null,
                    modifier = Modifier.size(14.dp)
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(if (config.hasKey) "Update" else "Set key")
            }
        }
        NotebookRule()
    }
}

@Composable
private fun RegisterLoadingState(
    label: String,
    message: String
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 28.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        NotebookLabel(text = label, color = notebookTeal())
        Spacer(modifier = Modifier.height(12.dp))
        CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
        Spacer(modifier = Modifier.height(12.dp))
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun RegisterErrorState(
    label: String,
    message: String,
    onRetry: () -> Unit
) {
    val colors = statusColors(StatusTone.Failed)
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .semantics { liveRegion = LiveRegionMode.Polite },
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall,
        border = BorderStroke(1.dp, notebookRust())
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            NotebookLabel(text = label, color = colors.content)
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.bodySmall,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center
            )
            Spacer(modifier = Modifier.height(12.dp))
            Button(onClick = onRetry) {
                Text("Retry")
            }
        }
    }
}

@Composable
private fun RegisterEmptyState(
    label: String,
    title: String,
    detail: String
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        NotebookLabel(text = label, color = notebookTeal())
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = title,
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface
        )
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = detail,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center
        )
    }
}

@Composable
private fun InlineRetryNotice(
    label: String,
    message: String,
    onRetry: () -> Unit
) {
    val colors = statusColors(StatusTone.Failed)
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .semantics { liveRegion = LiveRegionMode.Polite },
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall
    ) {
        Row(
            modifier = Modifier.padding(start = 10.dp, top = 6.dp, bottom = 6.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                NotebookLabel(text = label, color = colors.content)
                Text(
                    text = message,
                    style = MaterialTheme.typography.bodySmall
                )
            }
            TextButton(onClick = onRetry) {
                Text("Retry")
            }
        }
    }
}

@Composable
private fun EndpointProblemCallout(message: String) {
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
            NotebookLabel(text = "ENDPOINT / INVALID URL", color = colors.content)
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.testTag(AppTestTags.SERVER_URL_ERROR_MESSAGE)
            )
        }
    }
}

@Composable
private fun TokenUsageHistoryRow(
    item: TokenUsageRowDto
) {
    val numberFormat = remember { NumberFormat.getIntegerInstance() }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp, horizontal = 12.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.weight(1f, fill = false)
            ) {
                Text(
                    text = item.modelName,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.width(6.dp))
                Surface(
                    shape = RoundedCornerShape(3.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant
                ) {
                    Text(
                        text = item.modelProvider,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Medium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 4.dp, vertical = 1.dp)
                    )
                }
            }
            Spacer(modifier = Modifier.width(8.dp))
            Text(
                text = "${numberFormat.format(item.totalTokens)} tok",
                fontFamily = FontFamily.Monospace,
                fontWeight = FontWeight.Bold,
                fontSize = 12.sp,
                color = MaterialTheme.colorScheme.primary
            )
        }
        Spacer(modifier = Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = item.agentId,
                fontFamily = FontFamily.Monospace,
                fontSize = 11.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false)
            )
            Spacer(modifier = Modifier.width(8.dp))
            Text(
                text = "In: ${numberFormat.format(item.inputTokens)} · Out: ${numberFormat.format(item.outputTokens)}",
                fontFamily = FontFamily.Monospace,
                fontSize = 10.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = formatTimestamp(item.timestamp),
            fontFamily = FontFamily.Monospace,
            fontSize = 10.sp,
            color = MaterialTheme.colorScheme.outline
        )
    }
}

private fun formatNumber(value: Long): String {
    return NumberFormat.getIntegerInstance().format(value)
}

private fun formatTimestamp(isoString: String): String {
    return try {
        if (isoString.length >= 16) {
            val datePart = isoString.substring(5, 10)
            val timePart = isoString.substring(11, 16)
            "$datePart $timePart"
        } else {
            isoString
        }
    } catch (_: Exception) {
        isoString
    }
}
