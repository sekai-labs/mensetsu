package org.mensetsu.app.features.chat

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.TutorProviderItem
import org.mensetsu.app.core.network.decodeAnyPayload
import org.mensetsu.app.core.network.decodeTutorModels
import org.mensetsu.app.core.network.decodeTutorProviders
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.StudioCard
import org.mensetsu.app.core.theme.StudioPill
import org.mensetsu.contracts.models.WorkspaceChatCitationDto
import org.mensetsu.contracts.models.WorkspaceChatRequestDto
import org.mensetsu.contracts.models.WorkspaceChatResponseDto
import org.mensetsu.contracts.models.WorkspaceChatTurnDto
import org.mensetsu.contracts.models.WorkspaceChatVideoDto

data class ChatMessageItem(
    val id: String,
    val role: String,
    val content: String,
    val citations: List<WorkspaceChatCitationDto> = emptyList(),
    val videos: List<WorkspaceChatVideoDto> = emptyList(),
    val modelUsed: String? = null
)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun StudyChatTab(
    workspaceId: String,
    networkManager: NetworkManager,
    lessonId: String? = null,
    sessionTitle: String? = null,
    sectionContext: String? = null,
    onSessionExpired: () -> Unit = {}
) {
    val coroutineScope = rememberCoroutineScope()
    val listState = rememberLazyListState()
    val uriHandler = LocalUriHandler.current

    var messages by remember(workspaceId, lessonId, sessionTitle) {
        mutableStateOf<List<ChatMessageItem>>(emptyList())
    }
    var inputText by remember { mutableStateOf("") }
    var isSending by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }

    var providers by remember { mutableStateOf<List<TutorProviderItem>>(emptyList()) }
    var selectedProvider by remember { mutableStateOf<String?>(null) }
    var models by remember { mutableStateOf<List<String>>(emptyList()) }
    var selectedModel by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(workspaceId) {
        withContext(Dispatchers.IO) {
            runCatching {
                decodeTutorProviders(networkManager.getLearningHandlersApi().listTutorProviders())
            }.onSuccess { list ->
                providers = list.filter { it.configured }
                if (selectedProvider == null) {
                    selectedProvider = providers.firstOrNull()?.providerKey
                }
            }
        }
    }

    LaunchedEffect(selectedProvider) {
        val key = selectedProvider ?: return@LaunchedEffect
        withContext(Dispatchers.IO) {
            runCatching {
                decodeTutorModels(networkManager.getLearningHandlersApi().listTutorProviderModels(key))
            }.onSuccess { list ->
                models = list
                if (selectedModel == null || selectedModel !in list) {
                    selectedModel = list.firstOrNull()
                }
            }
        }
    }

    fun sendMessage() {
        val trimmed = inputText.trim()
        if (trimmed.isEmpty() || isSending) return
        val userMsg = ChatMessageItem(
            id = "u-${System.currentTimeMillis()}",
            role = "user",
            content = trimmed
        )
        val history = messages.map { WorkspaceChatTurnDto(role = it.role, content = it.content) }
        messages = messages + userMsg
        inputText = ""
        isSending = true
        errorMessage = null

        coroutineScope.launch {
            try {
                val resp = withContext(Dispatchers.IO) {
                    val raw = networkManager.getLearningHandlersApi().workspaceTutorChat(
                        id = workspaceId,
                        workspaceChatRequestDto = WorkspaceChatRequestDto(
                            message = trimmed,
                            history = history,
                            lessonId = lessonId,
                            sessionTitle = sessionTitle,
                            sectionContext = sectionContext,
                            providerKey = selectedProvider,
                            model = selectedModel,
                            mode = if (lessonId == null) "study_agent" else "lesson_tutor"
                        )
                    )
                    decodeAnyPayload<WorkspaceChatResponseDto>(raw)
                }
                if (resp != null) {
                    messages = messages + ChatMessageItem(
                        id = "a-${System.currentTimeMillis()}",
                        role = "assistant",
                        content = resp.reply,
                        citations = resp.citations.orEmpty(),
                        videos = resp.videos.orEmpty(),
                        modelUsed = resp.modelUsed?.takeIf { it.isNotBlank() }
                    )
                    if (messages.isNotEmpty()) {
                        listState.animateScrollToItem(messages.lastIndex)
                    }
                }
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) {
                    onSessionExpired()
                } else {
                    errorMessage = networkManager.userFacingMessage(e)
                }
            } finally {
                isSending = false
            }
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Surface(
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 0.dp
        ) {
            Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
                Text(
                    text = if (sessionTitle != null) "Tutor: $sessionTitle" else "Study Agent Chat",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(6.dp))
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf("CV & JD", "Role-Fit Gaps", "Hybrid RAG", "Lesson Notes", "YouTube & Web").forEach { cap ->
                        StudioPill(text = cap, tone = StatusTone.Neutral)
                    }
                }
                if (providers.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        var providerMenu by remember { mutableStateOf(false) }
                        Box {
                            OutlinedButton(
                                onClick = { providerMenu = true },
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Text(
                                    text = providers.firstOrNull { it.providerKey == selectedProvider }?.label
                                        ?: selectedProvider ?: "Provider",
                                    style = MaterialTheme.typography.labelMedium
                                )
                            }
                            DropdownMenu(expanded = providerMenu, onDismissRequest = { providerMenu = false }) {
                                providers.forEach { p ->
                                    DropdownMenuItem(
                                        text = { Text(p.label) },
                                        onClick = {
                                            selectedProvider = p.providerKey
                                            providerMenu = false
                                        }
                                    )
                                }
                            }
                        }

                        if (models.isNotEmpty()) {
                            var modelMenu by remember { mutableStateOf(false) }
                            Box {
                                OutlinedButton(
                                    onClick = { modelMenu = true },
                                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                                ) {
                                    Text(
                                        text = selectedModel ?: "Model",
                                        style = MaterialTheme.typography.labelMedium,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                                DropdownMenu(expanded = modelMenu, onDismissRequest = { modelMenu = false }) {
                                    models.take(25).forEach { m ->
                                        DropdownMenuItem(
                                            text = { Text(m) },
                                            onClick = {
                                                selectedModel = m
                                                modelMenu = false
                                            }
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.outline)

        if (errorMessage != null) {
            Surface(
                color = MaterialTheme.colorScheme.errorContainer,
                contentColor = MaterialTheme.colorScheme.onErrorContainer,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                shape = RoundedCornerShape(8.dp)
            ) {
                Text(
                    text = errorMessage.orEmpty(),
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(12.dp)
                )
            }
        }

        LazyColumn(
            state = listState,
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (messages.isEmpty()) {
                item {
                    StudioCard {
                        Text(
                            text = "Ask about your CV gaps, company research, lesson concepts, or interview strategy.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }
            items(messages, key = { it.id }) { msg ->
                val isUser = msg.role == "user"
                StudioCard(
                    containerColor = if (isUser) {
                        MaterialTheme.colorScheme.primaryContainer
                    } else {
                        MaterialTheme.colorScheme.surface
                    }
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = if (isUser) "You" else "Study Agent",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = if (isUser) {
                                MaterialTheme.colorScheme.onPrimaryContainer
                            } else {
                                MaterialTheme.colorScheme.primary
                            }
                        )
                        msg.modelUsed?.let { model ->
                            Text(
                                text = model,
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = msg.content,
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (isUser) {
                            MaterialTheme.colorScheme.onPrimaryContainer
                        } else {
                            MaterialTheme.colorScheme.onSurface
                        }
                    )
                    if (msg.citations.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = "Citations",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        msg.citations.forEach { cit ->
                            Text(
                                text = "• ${cit.title}: ${cit.snippet}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.padding(vertical = 2.dp)
                            )
                        }
                    }
                    if (msg.videos.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = "Video Resources",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        msg.videos.forEach { vid ->
                            OutlinedButton(
                                onClick = { runCatching { uriHandler.openUri(vid.url) } },
                                modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp)
                            ) {
                                Icon(Icons.Default.PlayCircle, contentDescription = null)
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = "${vid.title} (${vid.channel})",
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f)
                                )
                            }
                        }
                    }
                }
            }
        }

        HorizontalDivider(color = MaterialTheme.colorScheme.outline)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText = it },
                placeholder = { Text("Ask the study agent…") },
                modifier = Modifier.weight(1f),
                maxLines = 3
            )
            FilledIconButton(
                onClick = ::sendMessage,
                enabled = !isSending && inputText.isNotBlank()
            ) {
                if (isSending) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                } else {
                    Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Send message")
                }
            }
        }
    }
}
