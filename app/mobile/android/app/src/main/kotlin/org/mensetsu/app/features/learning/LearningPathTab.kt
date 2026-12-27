package org.mensetsu.app.features.learning

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.ChatBubbleOutline
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.SessionDetailPayload
import org.mensetsu.app.core.network.decodeAnyPayload
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.StudioCard
import org.mensetsu.app.core.theme.StudioPill
import org.mensetsu.app.core.theme.StudioSectionHeader
import org.mensetsu.app.features.chat.StudyChatTab
import org.mensetsu.contracts.models.LearningUnit

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LearningPathTab(
    workspaceId: String,
    networkManager: NetworkManager,
    lessons: List<LearningUnit>,
    onToggleCompleted: (lessonId: String) -> Unit,
    onRefreshLessons: () -> Unit = {},
    onSessionExpired: () -> Unit = {}
) {
    val coroutineScope = rememberCoroutineScope()
    val uriHandler = LocalUriHandler.current

    var searchQuery by remember { mutableStateOf("") }
    var activeLesson by remember { mutableStateOf<LearningUnit?>(null) }
    var activeSession by remember { mutableStateOf<SessionDetailPayload?>(null) }
    var isLoadingSession by remember { mutableStateOf(false) }
    var isDeepening by remember { mutableStateOf(false) }
    var actionError by remember { mutableStateOf<String?>(null) }
    var showTutorSheet by remember { mutableStateOf(false) }

    val filteredLessons = remember(lessons, searchQuery) {
        val q = searchQuery.trim().lowercase()
        if (q.isEmpty()) lessons
        else lessons.filter {
            it.title.lowercase().contains(q) ||
                it.skill.lowercase().contains(q) ||
                it.summary.lowercase().contains(q)
        }
    }

    val completedCount = lessons.count { it.completed == true }

    fun openSession(lessonId: String, sessionId: String) {
        isLoadingSession = true
        actionError = null
        coroutineScope.launch {
            try {
                val payload = withContext(Dispatchers.IO) {
                    val raw = networkManager.getLearningHandlersApi().getWorkspaceLearningSession(
                        id = workspaceId,
                        lessonId = lessonId,
                        sessionId = sessionId
                    )
                    decodeAnyPayload<SessionDetailPayload>(raw)
                }
                activeSession = payload
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else actionError = networkManager.userFacingMessage(e)
            } finally {
                isLoadingSession = false
            }
        }
    }

    fun toggleActiveSession() {
        val session = activeSession ?: return
        val sid = session.session.stableId
        if (sid.isBlank()) return
        coroutineScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    networkManager.getLearningHandlersApi().toggleLearningSessionCompleted(
                        id = workspaceId,
                        lessonId = session.lessonId,
                        sessionId = sid
                    )
                }
                val nextDone = !(session.session.completed ?: false)
                activeSession = session.copy(session = session.session.copy(completed = nextDone))
                onRefreshLessons()
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else actionError = networkManager.userFacingMessage(e)
            }
        }
    }

    fun deepenLesson(lessonId: String) {
        if (isDeepening) return
        isDeepening = true
        actionError = null
        coroutineScope.launch {
            try {
                val updated = withContext(Dispatchers.IO) {
                    networkManager.getLearningHandlersApi().deepenWorkspaceLearningUnit(
                        id = workspaceId,
                        lessonId = lessonId
                    )
                    networkManager.getLearningHandlersApi().getWorkspaceLearningUnit(
                        id = workspaceId,
                        lessonId = lessonId
                    )
                }
                activeLesson = updated
                onRefreshLessons()
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else actionError = networkManager.userFacingMessage(e)
            } finally {
                isDeepening = false
            }
        }
    }

    if (showTutorSheet) {
        ModalBottomSheet(onDismissRequest = { showTutorSheet = false }) {
            Box(modifier = Modifier.fillMaxHeight(0.82f)) {
                StudyChatTab(
                    workspaceId = workspaceId,
                    networkManager = networkManager,
                    lessonId = activeSession?.lessonId ?: activeLesson?.id,
                    sessionTitle = activeSession?.session?.title ?: activeLesson?.title,
                    sectionContext = activeSession?.session?.focusArea ?: activeLesson?.skill,
                    onSessionExpired = onSessionExpired
                )
            }
        }
    }

    if (activeSession != null) {
        val ses = activeSession!!
        val isDone = ses.session.completed == true
        Column(modifier = Modifier.fillMaxSize()) {
            Surface(color = MaterialTheme.colorScheme.surface) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    IconButton(onClick = { activeSession = null }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back to lesson")
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = ses.lessonTitle,
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = ses.session.title,
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    IconButton(onClick = { showTutorSheet = true }) {
                        Icon(Icons.Default.ChatBubbleOutline, contentDescription = "Ask Tutor")
                    }
                }
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outline)

            Column(
                modifier = Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StudioPill(
                        text = "Session ${ses.position} of ${ses.totalSessions}",
                        tone = StatusTone.Neutral
                    )
                    FilterChip(
                        selected = isDone,
                        onClick = ::toggleActiveSession,
                        label = { Text(if (isDone) "Completed" else "Mark complete") }
                    )
                }

                ses.session.focusArea?.takeIf { it.isNotBlank() }?.let { focus ->
                    StudioCard(containerColor = MaterialTheme.colorScheme.surfaceVariant) {
                        Text("Focus area", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(focus, style = MaterialTheme.typography.bodyMedium)
                    }
                }

                val bodyText = ses.session.content?.takeIf { it.isNotBlank() }
                    ?: ses.session.summary.orEmpty()
                if (bodyText.isNotBlank()) {
                    StudioCard {
                        Text(bodyText, style = MaterialTheme.typography.bodyMedium)
                    }
                }

                val videos = ses.videoResources.orEmpty()
                if (videos.isNotEmpty()) {
                    StudioSectionHeader(title = "Video resources")
                    videos.forEach { vid ->
                        OutlinedButton(
                            onClick = { runCatching { uriHandler.openUri(vid.url) } },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Icon(Icons.Default.PlayCircle, contentDescription = null)
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(vid.title, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                        }
                    }
                }

                actionError?.let { err ->
                    Text(err, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                }
            }

            HorizontalDivider(color = MaterialTheme.colorScheme.outline)
            Row(
                modifier = Modifier.fillMaxWidth().padding(12.dp),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                OutlinedButton(
                    onClick = { ses.prevSessionId?.let { openSession(ses.lessonId, it) } },
                    enabled = ses.prevSessionId != null && !isLoadingSession
                ) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = null)
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Previous")
                }
                Button(onClick = { showTutorSheet = true }) {
                    Icon(Icons.Default.ChatBubbleOutline, contentDescription = null)
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Ask Tutor")
                }
                OutlinedButton(
                    onClick = { ses.nextSessionId?.let { openSession(ses.lessonId, it) } },
                    enabled = ses.nextSessionId != null && !isLoadingSession
                ) {
                    Text("Next")
                    Spacer(modifier = Modifier.width(6.dp))
                    Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null)
                }
            }
        }
        return
    }

    if (activeLesson != null) {
        val lesson = activeLesson!!
        val sessions = lesson.chapters.orEmpty()
        Column(modifier = Modifier.fillMaxSize()) {
            Surface(color = MaterialTheme.colorScheme.surface) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    IconButton(onClick = { activeLesson = null }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back to study plan")
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = lesson.skill,
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary
                        )
                        Text(
                            text = lesson.title,
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    IconButton(onClick = { showTutorSheet = true }) {
                        Icon(Icons.Default.ChatBubbleOutline, contentDescription = "Ask Tutor")
                    }
                }
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outline)

            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                item {
                    StudioCard {
                        Text(lesson.summary, style = MaterialTheme.typography.bodyMedium)
                        Spacer(modifier = Modifier.height(10.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            StudioPill(text = "${lesson.estimatedMinutes} min", tone = StatusTone.Neutral)
                            lesson.depthTier?.takeIf { it.isNotBlank() }?.let { tier ->
                                StudioPill(text = tier, tone = StatusTone.Ready)
                            }
                            Spacer(modifier = Modifier.weight(1f))
                            FilledTonalButton(
                                onClick = { deepenLesson(lesson.id) },
                                enabled = !isDeepening
                            ) {
                                if (isDeepening) {
                                    CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                                } else {
                                    Icon(Icons.Default.AutoAwesome, contentDescription = null, modifier = Modifier.size(16.dp))
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(if (isDeepening) "Deepening…" else "Deepen unit")
                            }
                        }
                    }
                }

                if (actionError != null) {
                    item {
                        Text(actionError.orEmpty(), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                    }
                }

                item {
                    StudioSectionHeader(
                        title = "Study sessions",
                        meta = "${sessions.size} sessions"
                    )
                }

                if (sessions.isEmpty()) {
                    item {
                        StudioCard {
                            Text(
                                text = lesson.contentMarkdown.ifBlank { "Tap Deepen unit to generate structured study sessions for this topic." },
                                style = MaterialTheme.typography.bodyMedium
                            )
                        }
                    }
                } else {
                    items(sessions) { chapter ->
                        val sid = chapter.id ?: chapter.sessionId
                        val done = chapter.completed == true
                        StudioCard(
                            onClick = {
                                if (!sid.isNullOrBlank()) {
                                    openSession(lesson.id, sid)
                                }
                            }
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = chapter.title,
                                    style = MaterialTheme.typography.titleSmall,
                                    fontWeight = FontWeight.SemiBold,
                                    modifier = Modifier.weight(1f)
                                )
                                StudioPill(
                                    text = if (done) "Done" else (chapter.estimatedMinutes?.let { "${it}m" } ?: "Open"),
                                    tone = if (done) StatusTone.Ready else StatusTone.Neutral
                                )
                            }
                            chapter.summary?.takeIf { it.isNotBlank() }?.let { summary ->
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = summary,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }
                    }
                }
            }
        }
        return
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            StudioSectionHeader(
                title = "Study Plan",
                meta = "$completedCount / ${lessons.size} complete"
            )
            LinearProgressIndicator(
                progress = { completedCount.toFloat() / lessons.size.coerceAtLeast(1) },
                modifier = Modifier.fillMaxWidth(),
                color = MaterialTheme.colorScheme.primary,
                trackColor = MaterialTheme.colorScheme.surfaceVariant
            )
            Spacer(modifier = Modifier.height(10.dp))
            OutlinedTextField(
                value = searchQuery,
                onValueChange = { searchQuery = it },
                placeholder = { Text("Filter units by skill or topic…") },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
        }

        if (filteredLessons.isEmpty()) {
            item {
                StudioCard {
                    Text(
                        text = if (lessons.isEmpty()) {
                            "No learning units have been generated yet."
                        } else {
                            "No units match \"$searchQuery\"."
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        } else {
            items(filteredLessons, key = { it.id }) { lesson ->
                val completed = lesson.completed == true
                val sessionCount = lesson.chapters?.size ?: 0
                StudioCard(
                    modifier = Modifier.testTag("${AppTestTags.LEARNING_UNIT_PREFIX}${lesson.id}"),
                    onClick = { activeLesson = lesson }
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Checkbox(
                            checked = completed,
                            onCheckedChange = { onToggleCompleted(lesson.id) },
                            modifier = Modifier.testTag("${AppTestTags.LEARNING_TOGGLE_PREFIX}${lesson.id}")
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = lesson.title,
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis
                            )
                            Spacer(modifier = Modifier.height(2.dp))
                            Text(
                                text = "${lesson.skill} · ${lesson.estimatedMinutes} min" +
                                    if (sessionCount > 0) " · $sessionCount sessions" else "",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        StudioPill(
                            text = if (completed) "Done" else "Study",
                            tone = if (completed) StatusTone.Ready else StatusTone.Neutral
                        )
                    }
                    if (lesson.summary.isNotBlank()) {
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = lesson.summary,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }
        }
    }
}
