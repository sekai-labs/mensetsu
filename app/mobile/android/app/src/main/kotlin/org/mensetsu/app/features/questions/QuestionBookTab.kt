@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)

package org.mensetsu.app.features.questions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.NotebookCallout
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.NotebookStamp
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.contracts.models.InterviewQuestion
import org.mensetsu.contracts.models.QuestionDifficulty

private val difficultyFilters = listOf(
    "all" to "All",
    "easy" to "Easy",
    "medium" to "Medium",
    "hard" to "Hard"
)

@Composable
fun QuestionBookTab(
    questions: List<InterviewQuestion>,
    isLoading: Boolean = false
) {
    var selectedDifficulty by rememberSaveable { mutableStateOf("all") }
    var expandedQuestionId by rememberSaveable { mutableStateOf<String?>(null) }

    if (questions.isEmpty()) {
        QuestionBookEmptyState(isLoading = isLoading)
        return
    }

    val filtered = remember(questions, selectedDifficulty) {
        if (selectedDifficulty == "all") {
            questions
        } else {
            questions.filter { it.difficulty.value.equals(selectedDifficulty, ignoreCase = true) }
        }
    }
    val indexById = remember(questions) {
        questions.mapIndexed { index, question -> question.id to index + 1 }.toMap()
    }
    val selectedLabel = difficultyFilters.firstOrNull { it.first == selectedDifficulty }?.second ?: "All"

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 18.dp)
    ) {
        item {
            QuestionBookHeader(
                total = questions.size,
                selectedDifficulty = selectedDifficulty,
                onSelectDifficulty = { selectedDifficulty = it }
            )
        }

        if (filtered.isEmpty()) {
            item {
                FilteredEmptyState(
                    difficultyLabel = selectedLabel,
                    total = questions.size,
                    onShowAll = { selectedDifficulty = "all" }
                )
            }
        } else {
            items(filtered, key = { it.id }) { question ->
                QuestionRegisterRow(
                    index = indexById[question.id] ?: 0,
                    question = question,
                    expanded = question.id == expandedQuestionId,
                    onToggle = {
                        expandedQuestionId =
                            if (expandedQuestionId == question.id) null else question.id
                    }
                )
                NotebookRule()
            }
        }
    }
}

@Composable
private fun QuestionBookHeader(
    total: Int,
    selectedDifficulty: String,
    onSelectDifficulty: (String) -> Unit
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        NotebookLabel(text = "QUESTION BOOK / INDEX", color = notebookTeal())
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Bottom
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Question book",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.semantics { heading() }
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "Curated questions with interviewer intent, strong-answer rubrics, and common traps.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                text = "$total ${if (total == 1) "entry" else "entries"}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        Spacer(modifier = Modifier.height(12.dp))
        FlowRow(
            modifier = Modifier
                .fillMaxWidth()
                .selectableGroup()
                .testTag(AppTestTags.QUESTIONS_FILTER_DIFFICULTY),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            difficultyFilters.forEach { (key, label) ->
                FilterChip(
                    selected = selectedDifficulty == key,
                    onClick = { onSelectDifficulty(key) },
                    label = { Text(label) }
                )
            }
        }
        Spacer(modifier = Modifier.height(14.dp))
        NotebookRule()
    }
}

@Composable
private fun QuestionRegisterRow(
    index: Int,
    question: InterviewQuestion,
    expanded: Boolean,
    onToggle: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("${AppTestTags.QUESTION_CARD_PREFIX}${question.id}")
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .defaultMinSize(minHeight = 56.dp)
                .semantics { stateDescription = if (expanded) "Expanded" else "Collapsed" }
                .clickable(
                    onClickLabel = if (expanded) {
                        "Collapse question details"
                    } else {
                        "Expand question details"
                    },
                    onClick = onToggle
                )
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.Top
        ) {
            NotebookLabel(
                text = "Q${index.toString().padStart(2, '0')}",
                modifier = Modifier
                    .width(40.dp)
                    .padding(top = 2.dp),
                color = notebookTeal()
            )
            Column(modifier = Modifier.weight(1f)) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    NotebookStamp(
                        text = question.difficulty.value,
                        tone = difficultyTone(question.difficulty)
                    )
                    NotebookLabel(text = categoryLabel(question.category.value))
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = question.question,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = if (expanded) Int.MAX_VALUE else 3,
                    overflow = TextOverflow.Ellipsis
                )
                if (!expanded) {
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Interviewer intent, rubric, and traps inside",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            Icon(
                imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier
                    .padding(start = 8.dp, top = 2.dp)
                    .size(20.dp)
            )
        }

        if (expanded) {
            QuestionDetails(question)
        }
    }
}

@Composable
private fun QuestionDetails(question: InterviewQuestion) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 40.dp, bottom = 14.dp)
    ) {
        if (question.interviewerIntent.isNotBlank()) {
            NotebookCallout(label = "INTERVIEWER INTENT") {
                Text(
                    text = question.interviewerIntent,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface
                )
            }
        }

        if (question.skillsTested.isNotEmpty()) {
            NotebookSectionHeader(
                index = "S",
                title = "Skills tested",
                meta = "${question.skillsTested.size}"
            )
            Spacer(modifier = Modifier.height(6.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                question.skillsTested.forEach { skill ->
                    Surface(
                        color = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                        shape = MaterialTheme.shapes.extraSmall
                    ) {
                        Text(
                            text = skill,
                            style = MaterialTheme.typography.labelSmall,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                }
            }
            Spacer(modifier = Modifier.height(12.dp))
        }

        if (question.strongAnswerRubric.isNotEmpty()) {
            NotebookSectionHeader(
                index = "R",
                title = "Strong answer rubric",
                meta = "${question.strongAnswerRubric.size}"
            )
            Spacer(modifier = Modifier.height(4.dp))
            question.strongAnswerRubric.forEach { rubric ->
                Text(
                    text = "— $rubric",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.padding(vertical = 2.dp)
                )
            }
            Spacer(modifier = Modifier.height(12.dp))
        }

        if (question.commonWeaknesses.isNotEmpty()) {
            NotebookSectionHeader(
                index = "T",
                title = "Common traps",
                meta = "${question.commonWeaknesses.size}"
            )
            Spacer(modifier = Modifier.height(4.dp))
            question.commonWeaknesses.forEach { weakness ->
                Text(
                    text = "— $weakness",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 2.dp)
                )
            }
            Spacer(modifier = Modifier.height(12.dp))
        }

        if (question.followUpQuestions.isNotEmpty()) {
            NotebookSectionHeader(
                index = "F",
                title = "Likely follow-ups",
                meta = "${question.followUpQuestions.size}"
            )
            Spacer(modifier = Modifier.height(4.dp))
            question.followUpQuestions.forEach { followUp ->
                Text(
                    text = "— $followUp",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.padding(vertical = 2.dp)
                )
            }
        }
    }
}

@Composable
private fun QuestionBookEmptyState(isLoading: Boolean) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(20.dp)
    ) {
        NotebookLabel(text = "QUESTION BOOK / INDEX", color = notebookTeal())
        Spacer(modifier = Modifier.height(10.dp))
        if (isLoading) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics { liveRegion = LiveRegionMode.Polite }
            ) {
                Text(
                    text = "Loading question book…",
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onBackground
                )
                Spacer(modifier = Modifier.height(10.dp))
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = "Questions appear here once this workspace's question book has been generated.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        } else {
            Text(
                text = "No questions in the question book yet.",
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onBackground,
                modifier = Modifier.semantics { heading() }
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "Questions appear here with interviewer intent, strong-answer rubrics, and common traps once the book has been generated for this workspace.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun FilteredEmptyState(
    difficultyLabel: String,
    total: Int,
    onShowAll: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 24.dp)
    ) {
        Text(
            text = "No ${difficultyLabel.lowercase()} questions in this book.",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface
        )
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = if (total == 1) {
                "The single question is filed under another difficulty."
            } else {
                "All $total questions are filed under other difficulty levels."
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Spacer(modifier = Modifier.height(8.dp))
        TextButton(onClick = onShowAll) {
            Text("Show all questions")
        }
    }
}

private fun difficultyTone(difficulty: QuestionDifficulty): StatusTone = when (difficulty) {
    QuestionDifficulty.easy -> StatusTone.Ready
    QuestionDifficulty.medium -> StatusTone.Processing
    QuestionDifficulty.hard -> StatusTone.Failed
}

private fun categoryLabel(value: String): String =
    value.replace('_', ' ').uppercase()
