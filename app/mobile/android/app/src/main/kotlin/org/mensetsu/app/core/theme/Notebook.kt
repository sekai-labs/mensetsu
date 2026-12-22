package org.mensetsu.app.core.theme

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/**
 * A single ruled line. Notebook registers use one-pixel rules instead of
 * stacked cards so relationships stay visible.
 */
@Composable
fun NotebookRule(
    modifier: Modifier = Modifier,
    color: Color = MaterialTheme.colorScheme.outlineVariant
) {
    Surface(
        modifier = modifier
            .fillMaxWidth()
            .height(1.dp),
        color = color,
        content = {}
    )
}

/** Mono register label, for example "01 / INDEX" or "S03". */
@Composable
fun NotebookLabel(
    text: String,
    modifier: Modifier = Modifier,
    color: Color = MaterialTheme.colorScheme.onSurfaceVariant
) {
    Text(
        text = text,
        modifier = modifier,
        style = MaterialTheme.typography.labelSmall,
        color = color,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis
    )
}

@Composable
fun NotebookSectionHeader(
    index: String,
    title: String,
    modifier: Modifier = Modifier,
    meta: String? = null
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically
    ) {
        NotebookLabel(text = index, color = notebookTeal())
        Spacer(modifier = Modifier.width(8.dp))
        Text(
            text = title.uppercase(),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f)
        )
        if (meta != null) {
            Spacer(modifier = Modifier.width(8.dp))
            NotebookLabel(text = meta)
        }
    }
}

@Composable
fun NotebookStamp(
    text: String,
    tone: StatusTone,
    modifier: Modifier = Modifier
) {
    val colors = statusColors(tone)
    Surface(
        modifier = modifier,
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall
    ) {
        Text(
            text = text.uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
        )
    }
}

/**
 * An open register row. The number is a stable local reference, not a claim of
 * external provenance; source citations use their own "S" references.
 */
@Composable
fun NotebookRegisterRow(
    index: String,
    title: String,
    detail: String,
    modifier: Modifier = Modifier,
    meta: String? = null,
    onClick: (() -> Unit)? = null
) {
    val clickModifier = if (onClick != null) {
        Modifier.clickable(
            onClickLabel = "Open $title",
            onClick = onClick
        )
    } else {
        Modifier
    }
    Row(
        modifier = modifier
            .fillMaxWidth()
            .defaultMinSize(minHeight = 64.dp)
            .then(clickModifier)
            .padding(vertical = 12.dp),
        verticalAlignment = Alignment.Top
    ) {
        NotebookLabel(
            text = index,
            modifier = Modifier.width(40.dp),
            color = notebookTeal()
        )
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
                text = detail,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
        }
        if (meta != null) {
            Spacer(modifier = Modifier.width(12.dp))
            Text(
                text = meta,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.widthIn(max = 96.dp)
            )
        }
    }
}

/** A ruled annotation block for role requirements, evidence, and next actions. */
@Composable
fun NotebookCallout(
    label: String,
    modifier: Modifier = Modifier,
    tone: StatusTone? = null,
    content: @Composable ColumnScope.() -> Unit
) {
    val labelColor = when (tone) {
        StatusTone.Ready -> notebookTeal()
        StatusTone.Processing -> notebookAmber()
        StatusTone.Failed -> notebookRust()
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        NotebookLabel(text = label, color = labelColor)
        content()
    }
}
