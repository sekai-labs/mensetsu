package org.mensetsu.app.features.learning

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.NotebookStamp
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.contracts.models.LearningUnit

@Composable
fun LearningPathTab(
    lessons: List<LearningUnit>,
    onToggleCompleted: (lessonId: String) -> Unit
) {
    if (lessons.isEmpty()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(20.dp)
        ) {
            NotebookLabel(text = "LEARNING REGISTER", color = notebookTeal())
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "No learning units have been generated yet.",
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onBackground
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "Units appear here with their skill, reading time, and completion record.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        return
    }

    val lessonIds = remember(lessons) { lessons.map { it.id } }
    var selectedLessonId by remember(lessonIds) {
        mutableStateOf(lessons.firstOrNull()?.id)
    }
    val completedCount = lessons.count { it.completed == true }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 18.dp)
    ) {
        item {
            NotebookLabel(text = "LEARNING REGISTER", color = notebookTeal())
            Spacer(modifier = Modifier.height(8.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.Bottom
            ) {
                Text(
                    text = "Learning path",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = "$completedCount / ${lessons.size} complete",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Spacer(modifier = Modifier.height(8.dp))
            LinearProgressIndicator(
                progress = { completedCount.toFloat() / lessons.size.coerceAtLeast(1) },
                modifier = Modifier.fillMaxWidth(),
                color = notebookTeal(),
                trackColor = MaterialTheme.colorScheme.surfaceVariant
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "Select a unit to read its notes; mark it complete when you have finished.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(modifier = Modifier.height(12.dp))
            NotebookRule()
        }

        items(lessons, key = { it.id }) { lesson ->
            LessonRegisterRow(
                index = lessons.indexOf(lesson) + 1,
                lesson = lesson,
                selected = lesson.id == selectedLessonId,
                onSelect = {
                    selectedLessonId = if (selectedLessonId == lesson.id) null else lesson.id
                },
                onToggleCompleted = { onToggleCompleted(lesson.id) }
            )
        }
    }
}

@Composable
private fun LessonRegisterRow(
    index: Int,
    lesson: LearningUnit,
    selected: Boolean,
    onSelect: () -> Unit,
    onToggleCompleted: () -> Unit
) {
    val completed = lesson.completed == true
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("${AppTestTags.LEARNING_UNIT_PREFIX}${lesson.id}")
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable(
                    onClickLabel = if (selected) "Hide learning notes" else "Show learning notes",
                    onClick = onSelect
                )
                .padding(vertical = 10.dp),
            verticalAlignment = Alignment.Top
        ) {
            NotebookLabel(
                text = "L${index.toString().padStart(2, '0')}",
                modifier = Modifier.width(40.dp).padding(top = 12.dp),
                color = notebookTeal()
            )
            Checkbox(
                checked = completed,
                onCheckedChange = { onToggleCompleted() },
                modifier = Modifier
                    .size(48.dp)
                    .testTag("${AppTestTags.LEARNING_TOGGLE_PREFIX}${lesson.id}")
            )
            Spacer(modifier = Modifier.width(8.dp))
            Column(modifier = Modifier.weight(1f)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    Text(
                        text = lesson.title,
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 3,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    NotebookStamp(
                        text = if (completed) "Complete" else "Open",
                        tone = if (completed) StatusTone.Ready else StatusTone.Neutral
                    )
                }
                if (lesson.summary.isNotBlank()) {
                    Spacer(modifier = Modifier.height(3.dp))
                    Text(
                        text = lesson.summary,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Spacer(modifier = Modifier.height(4.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = lesson.skill,
                        style = MaterialTheme.typography.labelSmall,
                        color = notebookTeal()
                    )
                    Text(
                        text = "~${lesson.estimatedMinutes} MIN",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }

        if (selected) {
            LessonNotes(lesson)
        }

        NotebookRule()
    }
}

@Composable
private fun LessonNotes(lesson: LearningUnit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 48.dp, end = 0.dp, bottom = 14.dp)
    ) {
        if (lesson.prerequisites.isNotEmpty()) {
            NotebookSectionHeader(
                index = "P",
                title = "Prerequisites",
                meta = "${lesson.prerequisites.size}"
            )
            lesson.prerequisites.forEach { prerequisite ->
                Text(
                    text = "— $prerequisite",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 2.dp)
                )
            }
            Spacer(modifier = Modifier.height(10.dp))
        }

        if (lesson.contentMarkdown.isNotBlank()) {
            NotebookSectionHeader(index = "N", title = "Notes")
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = lesson.contentMarkdown,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
        }

        val chapters = lesson.chapters
        if (!chapters.isNullOrEmpty()) {
            Spacer(modifier = Modifier.height(12.dp))
            NotebookSectionHeader(
                index = "C",
                title = "Chapters",
                meta = "${chapters.size}"
            )
            chapters.forEachIndexed { chapterIndex, chapter ->
                Column(modifier = Modifier.padding(top = 8.dp)) {
                    Row(verticalAlignment = Alignment.Top) {
                        NotebookLabel(
                            text = "C${(chapterIndex + 1).toString().padStart(2, '0')}",
                            modifier = Modifier.width(40.dp),
                            color = notebookTeal()
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = chapter.title,
                                style = MaterialTheme.typography.titleSmall,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                            if (chapter.timestamp.isNotBlank()) {
                                NotebookLabel(text = chapter.timestamp)
                            }
                            chapter.focusArea?.takeIf { it.isNotBlank() }?.let { focus ->
                                Text(
                                    text = "Focus: $focus",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = notebookTeal()
                                )
                            }
                            chapter.summary?.takeIf { it.isNotBlank() }?.let { summary ->
                                Text(
                                    text = summary,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            chapter.content?.takeIf { it.isNotBlank() }?.let { content ->
                                Spacer(modifier = Modifier.height(3.dp))
                                Text(
                                    text = content,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurface
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
