package org.mensetsu.app.features.match

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.mensetsu.app.core.theme.NotebookCallout
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.NotebookStamp
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookAmber
import org.mensetsu.app.core.theme.notebookRust
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.contracts.models.GapEvidence
import org.mensetsu.contracts.models.MatchAnalysis
import org.mensetsu.contracts.models.StrengthEvidence
import org.mensetsu.contracts.models.WordingImprovement

@Composable
fun MatchAnalysisTab(match: MatchAnalysis?) {
    if (match == null) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(20.dp)
        ) {
            NotebookLabel(text = "ASSESSMENT / MATCH", color = notebookTeal())
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "No match analysis has been generated yet.",
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onBackground
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "Strengths, requirement gaps, and next focus appear here once the assessment exists.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        return
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 18.dp)
    ) {
        NotebookLabel(text = "ASSESSMENT / MATCH", color = notebookTeal())
        Spacer(modifier = Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(16.dp),
            verticalAlignment = Alignment.Bottom
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Overall fit",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground
                )
                Text(
                    text = "Generated from the résumé and job description. Quotes below are reproduced from those inputs.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                text = "${(match.overallMatchRatio * 100).toInt()}%",
                style = MaterialTheme.typography.headlineLarge.copy(
                    fontSize = 34.sp,
                    fontWeight = FontWeight.SemiBold,
                    fontFeatureSettings = "tnum"
                ),
                color = notebookTeal()
            )
        }
        Spacer(modifier = Modifier.height(10.dp))
        LinearProgressIndicator(
            progress = { match.overallMatchRatio.coerceIn(0f, 1f) },
            modifier = Modifier.fillMaxWidth(),
            color = notebookTeal(),
            trackColor = MaterialTheme.colorScheme.surfaceVariant
        )
        Spacer(modifier = Modifier.height(16.dp))
        NotebookRule()

        BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
            val wide = maxWidth >= 720.dp
            if (wide) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(32.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        StrengthsRegister(match.strengths)
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        GapsRegister(match.gaps)
                    }
                }
            } else {
                StrengthsRegister(match.strengths)
                Spacer(modifier = Modifier.height(24.dp))
                GapsRegister(match.gaps)
            }
        }

        if (match.wordingImprovements.isNotEmpty()) {
            Spacer(modifier = Modifier.height(28.dp))
            NotebookSectionHeader(
                index = "W",
                title = "Wording notes",
                meta = "${match.wordingImprovements.size} notes"
            )
            Spacer(modifier = Modifier.height(4.dp))
            NotebookRule()
            match.wordingImprovements.forEachIndexed { index, improvement ->
                WordingNote(index = index + 1, improvement = improvement)
                NotebookRule()
            }
        }

        if (match.risks.isNotEmpty()) {
            Spacer(modifier = Modifier.height(28.dp))
            NotebookSectionHeader(
                index = "R",
                title = "Interview risks",
                meta = "${match.risks.size} notes"
            )
            Spacer(modifier = Modifier.height(4.dp))
            NotebookRule()
            NotebookCallout(label = "RISK NOTES", tone = StatusTone.Failed) {
                match.risks.forEachIndexed { index, risk ->
                    Row(modifier = Modifier.padding(vertical = 3.dp)) {
                        NotebookLabel(
                            text = "R${(index + 1).toString().padStart(2, '0')}",
                            modifier = Modifier.width(40.dp),
                            color = notebookRust()
                        )
                        Text(
                            text = risk,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun StrengthsRegister(strengths: List<StrengthEvidence>) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Spacer(modifier = Modifier.height(16.dp))
        NotebookSectionHeader(
            index = "E",
            title = "Candidate evidence",
            meta = "${strengths.size} mapped"
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        if (strengths.isEmpty()) {
            Text(
                text = "No candidate evidence was mapped in this assessment.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 16.dp)
            )
            return
        }

        strengths.forEachIndexed { index, strength ->
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.Top
                ) {
                    NotebookLabel(
                        text = "E${(index + 1).toString().padStart(2, '0')}",
                        modifier = Modifier.width(40.dp),
                        color = notebookTeal()
                    )
                    Text(
                        text = strength.skill,
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    NotebookStamp(text = strength.relevance, tone = StatusTone.Ready)
                }
                if (strength.evidenceQuote.isNotBlank()) {
                    Spacer(modifier = Modifier.height(4.dp))
                    NotebookCallout(label = "CANDIDATE QUOTE", tone = StatusTone.Ready) {
                        Text(
                            text = "“${strength.evidenceQuote}”",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
            NotebookRule()
        }
    }
}

@Composable
private fun GapsRegister(gaps: List<GapEvidence>) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Spacer(modifier = Modifier.height(16.dp))
        NotebookSectionHeader(
            index = "G",
            title = "Requirement gaps",
            meta = "${gaps.size} flagged"
        )
        Spacer(modifier = Modifier.height(4.dp))
        NotebookRule()

        if (gaps.isEmpty()) {
            Text(
                text = "No requirement gaps were flagged in this assessment.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 16.dp)
            )
            return
        }

        gaps.forEachIndexed { index, gap ->
            val high = importanceRank(gap.importance) >= 3
            val tone = if (high) StatusTone.Failed else StatusTone.Processing
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.Top
                ) {
                    NotebookLabel(
                        text = "G${(index + 1).toString().padStart(2, '0')}",
                        modifier = Modifier.width(40.dp),
                        color = if (high) notebookRust() else notebookAmber()
                    )
                    Text(
                        text = gap.skill,
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    NotebookStamp(text = gap.importance, tone = tone)
                }
                if (gap.requirementQuote.isNotBlank()) {
                    Spacer(modifier = Modifier.height(4.dp))
                    NotebookCallout(label = "ROLE REQUIREMENT", tone = tone) {
                        Text(
                            text = "“${gap.requirementQuote}”",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
                if (gap.recommendedFocus.isNotBlank()) {
                    NotebookLabel(
                        text = "NEXT FOCUS",
                        color = if (high) notebookRust() else notebookAmber()
                    )
                    Text(
                        text = gap.recommendedFocus,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            NotebookRule()
        }
    }
}

@Composable
private fun WordingNote(index: Int, improvement: WordingImprovement) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp)
    ) {
        Row(verticalAlignment = Alignment.Top) {
            NotebookLabel(
                text = "W${index.toString().padStart(2, '0')}",
                modifier = Modifier.width(40.dp),
                color = notebookTeal()
            )
            Column(modifier = Modifier.weight(1f)) {
                NotebookLabel(text = "ASSESSMENT")
                if (improvement.originalText.isNotBlank()) {
                    Text(
                        text = improvement.originalText,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (improvement.suggestedRevision.isNotBlank()) {
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "→ ${improvement.suggestedRevision}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
                if (improvement.rationale.isNotBlank()) {
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = improvement.rationale,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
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
