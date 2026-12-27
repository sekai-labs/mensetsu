package org.mensetsu.app.features.knowledge

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.KnowledgeQaResult
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.decodeAnyPayload
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.StudioCard
import org.mensetsu.app.core.theme.StudioPill
import org.mensetsu.app.core.theme.StudioSectionHeader
import org.mensetsu.contracts.models.KnowledgeEdge
import org.mensetsu.contracts.models.KnowledgeQaRequestDto
import org.mensetsu.contracts.models.KnowledgeSkillNode

@Composable
fun SkillsKnowledgeTab(
    workspaceId: String,
    networkManager: NetworkManager,
    onSessionExpired: () -> Unit = {}
) {
    val coroutineScope = rememberCoroutineScope()
    var nodes by remember { mutableStateOf<List<KnowledgeSkillNode>>(emptyList()) }
    var edges by remember { mutableStateOf<List<KnowledgeEdge>>(emptyList()) }
    var isLoading by remember { mutableStateOf(true) }
    var errorMessage by remember { mutableStateOf<String?>(null) }

    var qaQuery by remember { mutableStateOf("") }
    var isAsking by remember { mutableStateOf(false) }
    var qaResult by remember { mutableStateOf<KnowledgeQaResult?>(null) }
    var qaError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(workspaceId) {
        isLoading = true
        errorMessage = null
        withContext(Dispatchers.IO) {
            runCatching {
                networkManager.getLearningHandlersApi().getWorkspaceKnowledge(id = workspaceId, limit = 100)
            }.onSuccess { page ->
                nodes = page.nodes
                edges = page.edges
            }.onFailure { err ->
                if (networkManager.isSessionExpired(err)) onSessionExpired()
                else errorMessage = networkManager.userFacingMessage(err)
            }
        }
        isLoading = false
    }

    fun askQa() {
        val trimmed = qaQuery.trim()
        if (trimmed.isEmpty() || isAsking) return
        isAsking = true
        qaError = null
        coroutineScope.launch {
            try {
                val res = withContext(Dispatchers.IO) {
                    val raw = networkManager.getResearchHandlersApi().askWorkspaceKnowledgeQa(
                        id = workspaceId,
                        knowledgeQaRequestDto = KnowledgeQaRequestDto(query = trimmed)
                    )
                    decodeAnyPayload<KnowledgeQaResult>(raw)
                }
                qaResult = res
            } catch (e: Exception) {
                if (networkManager.isSessionExpired(e)) onSessionExpired()
                else qaError = networkManager.userFacingMessage(e)
            } finally {
                isAsking = false
            }
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            StudioSectionHeader(
                title = "Knowledge Q&A",
                meta = "Grounded in workspace claims"
            )
            StudioCard {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = qaQuery,
                        onValueChange = { qaQuery = it },
                        placeholder = { Text("Ask about company claims or tech stack…") },
                        modifier = Modifier.weight(1f),
                        singleLine = true
                    )
                    FilledIconButton(
                        onClick = ::askQa,
                        enabled = !isAsking && qaQuery.isNotBlank()
                    ) {
                        if (isAsking) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                        } else {
                            Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Ask")
                        }
                    }
                }
                qaError?.let { err ->
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(err, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                }
                qaResult?.let { result ->
                    Spacer(modifier = Modifier.height(10.dp))
                    Text(result.answer, style = MaterialTheme.typography.bodyMedium)
                    if (result.citations.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(6.dp))
                        result.citations.forEach { cit ->
                            Text(
                                text = "• ${cit.title ?: cit.url ?: "Source"}: ${cit.snippet.orEmpty()}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }
        }

        item {
            StudioSectionHeader(
                title = "Skill Matrix & Graph",
                meta = "${nodes.size} skills · ${edges.size} links"
            )
        }

        if (isLoading) {
            item {
                Box(modifier = Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
            }
        } else if (errorMessage != null) {
            item {
                StudioCard {
                    Text(errorMessage.orEmpty(), color = MaterialTheme.colorScheme.error)
                }
            }
        } else if (nodes.isEmpty()) {
            item {
                StudioCard {
                    Text(
                        text = "No knowledge graph nodes generated yet.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        } else {
            items(nodes, key = { it.id }) { node ->
                StudioCard {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = node.name,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.weight(1f)
                        )
                        StudioPill(
                            text = node.category,
                            tone = StatusTone.Neutral
                        )
                    }
                    node.description?.takeIf { it.isNotBlank() }?.let { desc ->
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = desc,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }
        }
    }
}
