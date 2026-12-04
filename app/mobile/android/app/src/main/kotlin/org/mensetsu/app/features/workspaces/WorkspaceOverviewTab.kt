package org.mensetsu.app.features.workspaces

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.mensetsu.app.core.theme.NotebookCallout
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRegisterRow
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.NotebookStamp
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookAmber
import org.mensetsu.app.core.theme.notebookRust
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.app.core.theme.statusColors
import org.mensetsu.contracts.models.*

@Composable
fun WorkspaceOverviewTab(
    workspace: WorkspaceResponseDto,
    match: MatchAnalysis?,
    sourceCount: Long,
    questions: List<InterviewQuestion>,
    learning: List<LearningUnit>,
    onSelectTab: (Int) -> Unit,
    matchError: String? = null,
    evidenceError: String? = null,
    learningError: String? = null,
    questionsError: String? = null
) {
    val completedCount = learning.count { it.completed == true }
    val nextGap = match?.gaps?.maxByOrNull { importanceRank(it.importance) }
    val firstStrength = match?.strengths?.firstOrNull()
    val updated = workspace.updatedAt.toString().take(10)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 18.dp),
        verticalArrangement = Arrangement.spacedBy(0.dp)
    ) {
        NotebookLabel(
            text = "FIELD NOTE / WORKSPACE / UPDATED $updated",
            color = notebookTeal()
        )
        Spacer(modifier = Modifier.height(8.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(16.dp),
            verticalAlignment = Alignment.Top
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = workspace.companyName,
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(2.dp))
                Text(
                    text = workspace.roleTitle,
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }
            NotebookStamp(
                text = workspace.status.value,
                tone = workspace.status.toStatusTone()
            )
        }

        Spacer(modifier = Modifier.height(12.dp))
        Text(
            text = workspace.currentObjective
                ?: "Comprehensive interview readiness analysis",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 4,
            overflow = TextOverflow.Ellipsis
        )
        Spacer(modifier = Modifier.height(16.dp))
        NotebookRule()
        Spacer(modifier = Modifier.height(4.dp))

        BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
            val wide = maxWidth >= 720.dp
            if (wide) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(32.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    Column(modifier = Modifier.weight(1.1f)) {
                        ReadinessRegister(workspace)
                        Spacer(modifier = Modifier.height(24.dp))
                        RegisterIndex(
                            match = match,
                            sourceCount = sourceCount,
                            questions = questions,
                            learning = learning,
                            matchError = matchError,
                            evidenceError = evidenceError,
                            questionsError = questionsError,
                            learningError = learningError,
                            onSelectTab = onSelectTab
                        )
                    }
                    Column(modifier = Modifier.weight(0.9f)) {
                        EvidenceSummary(
                            match = match,
                            sourceCount = sourceCount,
                            matchError = matchError,
                            evidenceError = evidenceError,
                            firstStrength = firstStrength
                        )
                        Spacer(modifier = Modifier.height(24.dp))
                        NextAction(
                            match = match,
                            matchError = matchError,
                            nextGap = nextGap,
                            onOpenMatch = { onSelectTab(1) },
                            onOpenQuestions = { onSelectTab(4) }
                        )
                    }
                }
            } else {
                ReadinessRegister(workspace)
                Spacer(modifier = Modifier.height(24.dp))
                RegisterIndex(
                    match = match,
                    sourceCount = sourceCount,
                    questions = questions,
                    learning = learning,
                    matchError = matchError,
                    evidenceError = evidenceError,
                    questionsError = questionsError,
                    learningError = learningError,
                    onSelectTab = onSelectTab
                )
                Spacer(modifier = Modifier.height(24.dp))
                EvidenceSummary(
                    match = match,
                    sourceCount = sourceCount,
                    matchError = matchError,
                    evidenceError = evidenceError,
                    firstStrength = firstStrength
                )
                Spacer(modifier = Modifier.height(24.dp))
                NextAction(
                    match = match,
                    matchError = matchError,
                    nextGap = nextGap,
                    onOpenMatch = { onSelectTab(1) },
                    onOpenQuestions = { onSelectTab(4) }
                )
            }
        }
    }
}

@Composable
private fun ReadinessRegister(workspace: WorkspaceResponseDto) {
    val toneColors = statusColors(workspace.status.toStatusTone())
    Column(modifier = Modifier.fillMaxWidth()) {
        NotebookSectionHeader(
            index = "01",
            title = "Readiness",
            meta = workspace.currentPhase.value.replace('_', ' ').uppercase()
        )
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Bottom
        ) {
            Text(
                text = "${workspace.progressPercent.coerceIn(0, 100)}",
                style = MaterialTheme.typography.headlineLarge.copy(
                    fontSize = 34.sp,
                    fontWeight = FontWeight.SemiBold,
                    fontFeatureSettings = "tnum"
                ),
                color = toneColors.content
            )
            Text(
                text = "% ready",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(start = 6.dp, bottom = 5.dp)
            )
        }
        Spacer(modifier = Modifier.height(8.dp))
        LinearProgressIndicator(
            progress = { workspace.progressPercent.coerceIn(0, 100) / 100f },
            modifier = Modifier.fillMaxWidth(),
            color = toneColors.content,
            trackColor = MaterialTheme.colorScheme.surfaceVariant
        )
        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = "Pipeline phase: ${workspace.currentPhase.value.replace('_', ' ')}",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun RegisterIndex(
    match: MatchAnalysis?,
    sourceCount: Long,
    questions: List<InterviewQuestion>,
    learning: List<LearningUnit>,
    matchError: String?,
    evidenceError: String?,
    questionsError: String?,
    learningError: String?,
    onSelectTab: (Int) -> Unit
) {
    val completedCount = learning.count { it.completed == true }
    Column(modifier = Modifier.fillMaxWidth()) {
        NotebookSectionHeader(
            index = "02",
            title = "Register index",
            meta = "TAP TO OPEN"
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        NotebookRegisterRow(
            index = "01",
            title = "Match analysis",
            detail = when {
                match != null -> "${(match.overallMatchRatio * 100).toInt()}% fit · " +
                    "${match.strengths.size} strengths · ${match.gaps.size} gaps"
                matchError != null -> "Unavailable — retry from this register"
                else -> "Not generated yet"
            },
            meta = if (matchError != null) "!" else null,
            onClick = { onSelectTab(1) }
        )
        NotebookRule()

        NotebookRegisterRow(
            index = "02",
            title = "Evidence & company",
            detail = when {
                evidenceError != null -> "Unavailable — retry from this register"
                sourceCount > 0 -> "$sourceCount source citations on file"
                else -> "No company sources recorded"
            },
            meta = if (evidenceError != null) "!" else null,
            onClick = { onSelectTab(2) }
        )
        NotebookRule()

        NotebookRegisterRow(
            index = "03",
            title = "Learning path",
            detail = when {
                learningError != null -> "Unavailable — retry from this register"
                learning.isEmpty() -> "No learning units generated yet"
                else -> "$completedCount of ${learning.size} units complete"
            },
            meta = if (learningError != null) "!" else null,
            onClick = { onSelectTab(3) }
        )
        NotebookRule()

        NotebookRegisterRow(
            index = "04",
            title = "Question book",
            detail = when {
                questionsError != null -> "Unavailable — retry from this register"
                questions.isEmpty() -> "No interview questions generated yet"
                else -> "${questions.size} questions with rubric notes"
            },
            meta = if (questionsError != null) "!" else null,
            onClick = { onSelectTab(4) }
        )
        NotebookRule()
    }
}

@Composable
private fun EvidenceSummary(
    match: MatchAnalysis?,
    sourceCount: Long,
    matchError: String?,
    evidenceError: String?,
    firstStrength: StrengthEvidence?
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        NotebookSectionHeader(
            index = "03",
            title = "Evidence on file",
            meta = if (match != null) "MATCH LEDGER" else "PARTIAL"
        )
        Spacer(modifier = Modifier.height(10.dp))

        if (match != null) {
            Row(modifier = Modifier.fillMaxWidth()) {
                EvidenceCount(
                    label = "Strengths mapped",
                    value = match.strengths.size.toString(),
                    modifier = Modifier.weight(1f)
                )
                EvidenceCount(
                    label = "Gaps flagged",
                    value = match.gaps.size.toString(),
                    modifier = Modifier.weight(1f)
                )
                EvidenceCount(
                    label = "Sources cited",
                    value = sourceCount.toString(),
                    modifier = Modifier.weight(1f)
                )
            }
            if (firstStrength != null && firstStrength.evidenceQuote.isNotBlank()) {
                Spacer(modifier = Modifier.height(4.dp))
                NotebookCallout(
                    label = "CANDIDATE EVIDENCE · ${firstStrength.skill.uppercase()}",
                    tone = StatusTone.Ready
                ) {
                    Text(
                        text = "“${firstStrength.evidenceQuote}”",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 4,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "Relevance: ${firstStrength.relevance}",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        } else {
            Text(
                text = when {
                    matchError != null -> "The match ledger is unavailable. Source citations remain readable in the evidence register."
                    evidenceError != null -> "Evidence could not be loaded. The match ledger is also not available yet."
                    else -> "No match ledger has been generated yet. Source citations appear here once research completes."
                },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun EvidenceCount(label: String, value: String, modifier: Modifier = Modifier) {
    Column(modifier = modifier.padding(end = 8.dp)) {
        NotebookLabel(text = label.uppercase())
        Text(
            text = value,
            style = MaterialTheme.typography.titleLarge.copy(fontFeatureSettings = "tnum"),
            color = MaterialTheme.colorScheme.onSurface
        )
    }
}

@Composable
private fun NextAction(
    match: MatchAnalysis?,
    matchError: String?,
    nextGap: GapEvidence?,
    onOpenMatch: () -> Unit,
    onOpenQuestions: () -> Unit
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        NotebookSectionHeader(
            index = "04",
            title = "Next action",
            meta = if (nextGap != null) "FROM GAP" else null
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        if (match == null) {
            Text(
                text = if (matchError != null) {
                    "Match analysis is unavailable, so no next action can be drawn from it."
                } else {
                    "No match analysis has been generated yet, so no next action can be drawn from it."
                },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 12.dp)
            )
            TextButton(onClick = onOpenMatch) {
                Text("Open match analysis")
            }
        } else if (nextGap == null) {
            Text(
                text = "No gaps were flagged in the current analysis. Rehearse the question book before the next session.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 12.dp)
            )
            TextButton(onClick = onOpenQuestions) {
                Text("Open question book")
            }
        } else {
            NotebookCallout(
                label = "SKILL · ${nextGap.skill.uppercase()}",
                tone = if (importanceRank(nextGap.importance) >= 3) StatusTone.Failed else StatusTone.Processing
            ) {
                Text(
                    text = nextGap.recommendedFocus,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface
                )
                if (nextGap.requirementQuote.isNotBlank()) {
                    NotebookLabel(
                        text = "ROLE REQUIREMENT · ${nextGap.importance.uppercase()}",
                        color = if (importanceRank(nextGap.importance) >= 3) {
                            notebookRust()
                        } else {
                            notebookAmber()
                        }
                    )
                    Text(
                        text = "“${nextGap.requirementQuote}”",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            TextButton(onClick = onOpenMatch) {
                Text("Open evidence in match analysis")
            }
        }
    }
}

private fun importanceRank(importance: String): Int = when (importance.lowercase()) {
    "critical", "high" -> 3
    "medium", "moderate" -> 2
    "low" -> 1
    else -> 0
}
