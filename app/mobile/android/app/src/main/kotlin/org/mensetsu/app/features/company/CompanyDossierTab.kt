package org.mensetsu.app.features.company

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.mensetsu.app.core.network.WorkspaceRolePayload
import org.mensetsu.app.core.theme.NotebookCallout
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.NotebookStamp
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.StudioCard
import org.mensetsu.app.core.theme.StudioPill
import org.mensetsu.app.core.theme.StudioSectionHeader
import org.mensetsu.app.core.theme.notebookRust
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.contracts.models.ClaimResponseDto
import org.mensetsu.contracts.models.CompanyDossierResponseDto
import org.mensetsu.contracts.models.DossierChapterResponseDto
import org.mensetsu.contracts.models.SourceCitationResponseDto
import kotlin.math.roundToInt

@Composable
fun CompanyDossierTab(
    company: CompanyDossierResponseDto?,
    sources: List<SourceCitationResponseDto>,
    sourceCount: Long,
    hasMoreSources: Boolean,
    isLoadingMoreSources: Boolean,
    onLoadMoreSources: () -> Unit,
    errorMessage: String? = null,
    sourcesError: String? = null,
    onRetry: () -> Unit = {},
    role: WorkspaceRolePayload? = null,
    claims: List<ClaimResponseDto> = emptyList(),
    isImportingJd: Boolean = false,
    onImportJdUrl: (String) -> Unit = {}
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 18.dp)
    ) {
        NotebookLabel(
            text = "EVIDENCE REGISTER / COMPANY RESEARCH",
            color = notebookTeal()
        )
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = company?.companyName ?: "Company dossier",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = "Claims, dossier chapters, and their numbered sources.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            NotebookStamp(
                text = "$sourceCount sources",
                tone = StatusTone.Neutral
            )
        }
        Spacer(modifier = Modifier.height(14.dp))
        NotebookRule()

        if (errorMessage != null) {
            SectionErrorCallout(
                label = "DOSSIER ERROR",
                message = errorMessage,
                onRetry = onRetry
            )
        }
        if (sourcesError != null && sourcesError != errorMessage) {
            SectionErrorCallout(
                label = "SOURCES ERROR",
                message = sourcesError,
                onRetry = onRetry
            )
        }

        if (company == null) {
            Text(
                text = if (errorMessage == null) {
                    "No company dossier has been generated yet. Numbered sources appear below when research is available."
                } else {
                    "Company research is temporarily unavailable. Any sources already recorded remain readable below."
                },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 16.dp)
            )
        }

        RoleAndClaimsSection(
            role = role,
            claims = claims,
            isImportingJd = isImportingJd,
            onImportJdUrl = onImportJdUrl
        )
        Spacer(modifier = Modifier.height(16.dp))

        BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
            val wide = maxWidth >= 720.dp
            if (wide) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(32.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    Column(modifier = Modifier.weight(1.15f)) {
                        if (company != null) {
                            DossierRegister(company = company, sources = sources)
                        }
                    }
                    Column(modifier = Modifier.weight(0.85f)) {
                        SourcesRegister(
                            sources = sources,
                            sourceCount = sourceCount,
                            hasMoreSources = hasMoreSources,
                            isLoadingMoreSources = isLoadingMoreSources,
                            sourcesError = sourcesError,
                            onLoadMoreSources = onLoadMoreSources
                        )
                    }
                }
            } else {
                if (company != null) {
                    DossierRegister(company = company, sources = sources)
                    Spacer(modifier = Modifier.height(28.dp))
                }
                SourcesRegister(
                    sources = sources,
                    sourceCount = sourceCount,
                    hasMoreSources = hasMoreSources,
                    isLoadingMoreSources = isLoadingMoreSources,
                    sourcesError = sourcesError,
                    onLoadMoreSources = onLoadMoreSources
                )
            }
        }
    }
}

@Composable
private fun SectionErrorCallout(
    label: String,
    message: String,
    onRetry: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 8.dp)
            .semantics { liveRegion = LiveRegionMode.Polite }
    ) {
        NotebookCallout(label = label, tone = StatusTone.Failed) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
            TextButton(onClick = onRetry) {
                Text("Retry loading evidence")
            }
        }
    }
}

@Composable
private fun DossierRegister(
    company: CompanyDossierResponseDto,
    sources: List<SourceCitationResponseDto>
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Spacer(modifier = Modifier.height(16.dp))
        NotebookSectionHeader(
            index = "D",
            title = "Dossier",
            meta = company.chapters?.size?.let { "$it chapters" }
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        company.chapters?.takeIf { it.isNotEmpty() }?.let { chapters ->
            chapters.forEachIndexed { index, chapter ->
                ChapterRegister(
                    index = index + 1,
                    chapter = chapter,
                    sources = sources
                )
                NotebookRule()
            }
        }

        company.overview?.takeIf { it.isNotBlank() }?.let {
            DossierTextBlock(index = "01", title = "Overview", text = it)
        }
        company.businessModel?.takeIf { it.isNotBlank() }?.let {
            DossierTextBlock(index = "02", title = "Business model", text = it)
        }
        company.architectureNotes?.takeIf { it.isNotEmpty() }?.let {
            DossierListBlock(index = "03", title = "Architecture notes", items = it)
        }
        company.operationalRealities?.takeIf { it.isNotEmpty() }?.let {
            DossierListBlock(index = "04", title = "Operational realities", items = it)
        }
        company.interviewProcessNotes?.takeIf { it.isNotEmpty() }?.let {
            DossierListBlock(index = "05", title = "Interview process", items = it)
        }
        company.engineeringCulture?.takeIf { it.isNotEmpty() }?.let {
            DossierListBlock(index = "06", title = "Engineering culture", items = it)
        }
        company.techStack?.takeIf { it.isNotEmpty() }?.let { stack ->
            TechStackRegister(stack = stack, sources = sources)
        }

        val hasNarrative = company.overview?.isNotBlank() == true ||
            company.businessModel?.isNotBlank() == true ||
            company.architectureNotes?.isNotEmpty() == true ||
            company.operationalRealities?.isNotEmpty() == true ||
            company.interviewProcessNotes?.isNotEmpty() == true ||
            company.engineeringCulture?.isNotEmpty() == true ||
            company.techStack?.isNotEmpty() == true ||
            company.chapters?.isNotEmpty() == true
        if (!hasNarrative) {
            Text(
                text = "This dossier has no narrative sections yet.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 16.dp)
            )
        }
    }
}

@Composable
private fun ChapterRegister(
    index: Int,
    chapter: DossierChapterResponseDto,
    sources: List<SourceCitationResponseDto>
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp)
    ) {
        Row(verticalAlignment = Alignment.Top) {
            NotebookLabel(
                text = "C${index.toString().padStart(2, '0')}",
                modifier = Modifier.width(40.dp),
                color = notebookTeal()
            )
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = chapter.title,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface
                )
                if (chapter.summary.isNotBlank()) {
                    Text(
                        text = chapter.summary,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (chapter.contentMarkdown.isNotBlank()) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = chapter.contentMarkdown,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
                EvidenceReferences(ids = chapter.evidenceIds, sources = sources)
            }
        }
    }
}

@Composable
private fun DossierTextBlock(index: String, title: String, text: String) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp)
    ) {
        Row(verticalAlignment = Alignment.Top) {
            NotebookLabel(text = index, modifier = Modifier.width(40.dp), color = notebookTeal())
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = text,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface
                )
            }
        }
    }
    NotebookRule()
}

@Composable
private fun DossierListBlock(index: String, title: String, items: List<String>) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp)
    ) {
        Row(verticalAlignment = Alignment.Top) {
            NotebookLabel(text = index, modifier = Modifier.width(40.dp), color = notebookTeal())
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface
                )
                items.forEach { item ->
                    Row(modifier = Modifier.padding(top = 4.dp)) {
                        Text(
                            text = "—",
                            style = MaterialTheme.typography.bodySmall,
                            color = notebookTeal(),
                            modifier = Modifier.width(16.dp)
                        )
                        Text(
                            text = item,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
        }
    }
    NotebookRule()
}

@Composable
private fun TechStackRegister(
    stack: List<org.mensetsu.contracts.models.CompanyTechStackItemDto>,
    sources: List<SourceCitationResponseDto>
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Spacer(modifier = Modifier.height(16.dp))
        NotebookSectionHeader(
            index = "T",
            title = "Technology stack",
            meta = "${stack.size} entries"
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()
        stack.forEachIndexed { index, tech ->
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 10.dp),
                verticalAlignment = Alignment.Top
            ) {
                NotebookLabel(
                    text = "T${(index + 1).toString().padStart(2, '0')}",
                    modifier = Modifier.width(40.dp),
                    color = notebookTeal()
                )
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = tech.name,
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Text(
                        text = tech.category,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    tech.notes?.takeIf { it.isNotBlank() }?.let { notes ->
                        Text(
                            text = notes,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    EvidenceReferences(ids = tech.evidenceIds, sources = sources)
                }
                Spacer(modifier = Modifier.width(8.dp))
                val verified = tech.verified
                NotebookStamp(
                    text = when (verified) {
                        true -> "Verified"
                        false -> "Unverified"
                        null -> "Unmarked"
                    },
                    tone = when (verified) {
                        true -> StatusTone.Ready
                        false -> StatusTone.Failed
                        null -> StatusTone.Neutral
                    }
                )
            }
            NotebookRule()
        }
    }
}

@Composable
private fun EvidenceReferences(
    ids: List<String>?,
    sources: List<SourceCitationResponseDto>
) {
    if (ids.isNullOrEmpty()) return
    val refs = ids.joinToString(" · ") { id ->
        val sourceIndex = sources.indexOfFirst { it.id == id }
        if (sourceIndex >= 0) {
            "S${(sourceIndex + 1).toString().padStart(2, '0')}"
        } else {
            "REF $id"
        }
    }
    Spacer(modifier = Modifier.height(4.dp))
    NotebookLabel(text = "CITATIONS · $refs", color = notebookTeal())
}

@Composable
private fun SourcesRegister(
    sources: List<SourceCitationResponseDto>,
    sourceCount: Long,
    hasMoreSources: Boolean,
    isLoadingMoreSources: Boolean,
    sourcesError: String?,
    onLoadMoreSources: () -> Unit
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Spacer(modifier = Modifier.height(16.dp))
        NotebookSectionHeader(
            index = "S",
            title = "Sources",
            meta = "$sourceCount cited"
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        if (sources.isEmpty()) {
            Text(
                text = when {
                    sourcesError != null -> "No sources can be shown while this section is unavailable."
                    else -> "No source citations have been recorded for this workspace."
                },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 16.dp)
            )
        } else {
            sources.forEachIndexed { index, source ->
                SourceCitationRow(index = index + 1, source = source)
                NotebookRule()
            }
        }

        if (hasMoreSources) {
            if (isLoadingMoreSources) {
                Row(
                    modifier = Modifier.padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    Spacer(modifier = Modifier.width(10.dp))
                    Text(
                        text = "Loading more sources…",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            } else {
                TextButton(onClick = onLoadMoreSources) {
                    Text("Load more sources")
                }
            }
        }
    }
}

@Composable
private fun SourceCitationRow(
    index: Int,
    source: SourceCitationResponseDto
) {
    val uriHandler = LocalUriHandler.current
    val canOpen = source.sourceUrl.startsWith("http://") || source.sourceUrl.startsWith("https://")
    val clickModifier = if (canOpen) {
        Modifier.clickable(onClickLabel = "Open source in browser") {
            runCatching { uriHandler.openUri(source.sourceUrl) }
        }
    } else {
        Modifier
    }
    val confidence = (source.confidence.coerceIn(0f, 1f) * 100).roundToInt()

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .then(clickModifier)
            .padding(vertical = 12.dp),
        verticalAlignment = Alignment.Top
    ) {
        NotebookLabel(
            text = "S${index.toString().padStart(2, '0')}",
            modifier = Modifier.width(40.dp),
            color = notebookTeal()
        )
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = source.title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = "${source.domain} · ${source.sourceType}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            if (source.snippet.isNotBlank()) {
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = source.snippet,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 4,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Spacer(modifier = Modifier.height(4.dp))
            Row {
                Text(
                    text = "CONFIDENCE $confidence%",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (confidence >= 70) notebookTeal() else notebookRust()
                )
                Spacer(modifier = Modifier.width(10.dp))
                Text(
                    text = "RETRIEVED ${source.retrievedAt.take(10)}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (canOpen) {
                Spacer(modifier = Modifier.height(2.dp))
                Text(
                    text = source.sourceUrl,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}

@Composable
private fun RoleAndClaimsSection(
    role: WorkspaceRolePayload?,
    claims: List<ClaimResponseDto>,
    isImportingJd: Boolean,
    onImportJdUrl: (String) -> Unit
) {
    var jdUrlInput by remember { mutableStateOf("") }

    StudioSectionHeader(title = "Role & Job Description")
    StudioCard {
        role?.roleTitle?.takeIf { it.isNotBlank() }?.let { title ->
            Text(title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            Spacer(modifier = Modifier.height(4.dp))
        }
        val body = role?.summary?.takeIf { it.isNotBlank() } ?: role?.rawText?.takeIf { it.isNotBlank() }
        if (body != null) {
            Text(
                text = body,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 6,
                overflow = TextOverflow.Ellipsis
            )
            Spacer(modifier = Modifier.height(8.dp))
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = jdUrlInput,
                onValueChange = { jdUrlInput = it },
                placeholder = { Text("Import JD from URL…") },
                singleLine = true,
                modifier = Modifier.weight(1f)
            )
            FilledTonalButton(
                onClick = {
                    val trimmed = jdUrlInput.trim()
                    if (trimmed.isNotEmpty()) {
                        onImportJdUrl(trimmed)
                        jdUrlInput = ""
                    }
                },
                enabled = !isImportingJd && jdUrlInput.isNotBlank()
            ) {
                Text(if (isImportingJd) "Importing…" else "Import")
            }
        }
    }

    if (claims.isNotEmpty()) {
        Spacer(modifier = Modifier.height(16.dp))
        StudioSectionHeader(title = "Verified Claims", meta = "${claims.size} claims")
        claims.take(15).forEach { claim ->
            Spacer(modifier = Modifier.height(8.dp))
            StudioCard {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StudioPill(text = claim.claimType, tone = StatusTone.Neutral)
                    Text(
                        text = "${(claim.confidence * 100).roundToInt()}% confidence",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(claim.statement, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}
