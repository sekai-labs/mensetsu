package org.mensetsu.app.core.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/*
 * Engineering Field Notebook
 *
 * Warm indexed-paper ground, dark green-charcoal ink, restrained teal for
 * supported or verified information, rust for gaps and errors, and amber for
 * in-progress or caution states. The scale is deliberately quiet: content
 * carries the hierarchy, colour only reinforces it.
 */

val Paper = Color(0xFFF7F2E7)
val PaperRaised = Color(0xFFFCF8F0)
val PaperRecessed = Color(0xFFEFE8DA)
val Rule = Color(0xFFD5CBB8)

val Ink = Color(0xFF1D2923)
val InkMuted = Color(0xFF4B5A51)

val FieldTeal = Color(0xFF0E5E55)
val FieldTealDeep = Color(0xFF083B35)
val FieldTealSoft = Color(0xFFD8E9E2)

val FieldRust = Color(0xFF9A3828)
val FieldRustDeep = Color(0xFF5A1F14)
val FieldRustSoft = Color(0xFFF3D9D3)

val FieldAmber = Color(0xFF7A4E0A)
val FieldAmberDeep = Color(0xFF4C3005)
val FieldAmberSoft = Color(0xFFF4E5C7)

val NightPaper = Color(0xFF141A17)
val NightPaperRaised = Color(0xFF1C241F)
val NightPaperRecessed = Color(0xFF26302A)
val NightRule = Color(0xFF3B4740)

val NightInk = Color(0xFFEEE8DB)
val NightInkMuted = Color(0xFFBCC6BD)

val NightTeal = Color(0xFF7BC7B4)
val NightTealSoft = Color(0xFF17443C)

val NightRust = Color(0xFFE8A090)
val NightRustSoft = Color(0xFF55251D)

val NightAmber = Color(0xFFE5BD72)
val NightAmberSoft = Color(0xFF46330E)

// Kept as aliases so existing screens inherit the notebook palette without a
// second colour vocabulary.
val PrimaryIndigo = FieldTeal
val PrimaryLightIndigo = FieldTealSoft
val PrimaryDarkIndigo = FieldTealDeep

val Slate900 = Ink
val Slate700 = InkMuted
val Slate600 = InkMuted
val Slate500 = Color(0xFF66736A)
val Slate400 = Color(0xFF8B968E)
val Slate200 = Rule
val Slate100 = PaperRecessed

val EmeraldGreen = FieldTeal
val RoseRed = FieldRust

val LightColorScheme = lightColorScheme(
    primary = FieldTeal,
    onPrimary = Color.White,
    primaryContainer = FieldTealSoft,
    onPrimaryContainer = FieldTealDeep,
    secondary = Ink,
    onSecondary = PaperRaised,
    secondaryContainer = PaperRecessed,
    onSecondaryContainer = Ink,
    tertiary = FieldAmber,
    onTertiary = Color.White,
    tertiaryContainer = FieldAmberSoft,
    onTertiaryContainer = FieldAmberDeep,
    background = Paper,
    onBackground = Ink,
    surface = PaperRaised,
    onSurface = Ink,
    surfaceVariant = PaperRecessed,
    onSurfaceVariant = InkMuted,
    surfaceContainer = Paper,
    surfaceContainerHigh = PaperRaised,
    surfaceContainerHighest = PaperRecessed,
    outline = Rule,
    outlineVariant = Color(0xFFE3DAC9),
    error = FieldRust,
    onError = Color.White,
    errorContainer = FieldRustSoft,
    onErrorContainer = FieldRustDeep,
    scrim = Color(0xFF101713)
)

val DarkColorScheme = darkColorScheme(
    primary = NightTeal,
    onPrimary = Color(0xFF062C27),
    primaryContainer = NightTealSoft,
    onPrimaryContainer = Color(0xFFC8E9DE),
    secondary = Color(0xFFC7D2C9),
    onSecondary = Color(0xFF15201B),
    secondaryContainer = NightPaperRecessed,
    onSecondaryContainer = NightInk,
    tertiary = NightAmber,
    onTertiary = Color(0xFF2C1E04),
    tertiaryContainer = NightAmberSoft,
    onTertiaryContainer = Color(0xFFF6DFB6),
    background = NightPaper,
    onBackground = NightInk,
    surface = NightPaperRaised,
    onSurface = NightInk,
    surfaceVariant = NightPaperRecessed,
    onSurfaceVariant = NightInkMuted,
    surfaceContainer = NightPaper,
    surfaceContainerHigh = NightPaperRaised,
    surfaceContainerHighest = NightPaperRecessed,
    outline = NightRule,
    outlineVariant = Color(0xFF2E3A33),
    error = NightRust,
    onError = Color(0xFF3F1510),
    errorContainer = NightRustSoft,
    onErrorContainer = Color(0xFFF8D5CC),
    scrim = Color(0xFF000000)
)

val AppTypography = Typography(
    headlineLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 24.sp,
        lineHeight = 30.sp,
        letterSpacing = (-0.2).sp
    ),
    headlineMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 20.sp,
        lineHeight = 26.sp
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 24.sp
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 16.sp,
        lineHeight = 22.sp
    ),
    titleSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 14.sp,
        lineHeight = 20.sp
    ),
    bodyLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 16.sp,
        lineHeight = 24.sp
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 21.sp
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 13.sp,
        lineHeight = 19.sp
    ),
    labelLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 14.sp,
        lineHeight = 20.sp
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 12.sp,
        lineHeight = 16.sp,
        letterSpacing = 0.5.sp
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.Monospace,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 15.sp,
        letterSpacing = 0.7.sp
    )
)

/** Tabular figures for percentages, counts, and timestamps. */
val NumericTextStyle = TextStyle(
    fontFamily = FontFamily.SansSerif,
    fontWeight = FontWeight.Medium,
    fontFeatureSettings = "tnum"
)

val AppShapes = Shapes(
    extraSmall = androidx.compose.foundation.shape.RoundedCornerShape(2.dp),
    small = androidx.compose.foundation.shape.RoundedCornerShape(4.dp),
    medium = androidx.compose.foundation.shape.RoundedCornerShape(6.dp),
    large = androidx.compose.foundation.shape.RoundedCornerShape(8.dp),
    extraLarge = androidx.compose.foundation.shape.RoundedCornerShape(12.dp)
)

/** Verified/support accent that keeps >= 4.5:1 contrast on both themes. */
@Composable
fun successColor(): Color = if (isSystemInDarkTheme()) NightTeal else FieldTeal

@Composable
fun notebookTeal(): Color = if (isSystemInDarkTheme()) NightTeal else FieldTeal

@Composable
fun notebookRust(): Color = if (isSystemInDarkTheme()) NightRust else FieldRust

@Composable
fun notebookAmber(): Color = if (isSystemInDarkTheme()) NightAmber else FieldAmber

@Composable
fun notebookRule(): Color = if (isSystemInDarkTheme()) NightRule else Rule

enum class StatusTone { Ready, Processing, Failed, Neutral }

data class StatusColors(val container: Color, val content: Color)

/**
 * Semantic status colours with WCAG AA contrast (>= 4.5:1) for small text in
 * both light and dark themes. Containers are tonal, not saturated fills.
 */
@Composable
fun statusColors(tone: StatusTone): StatusColors {
    return if (isSystemInDarkTheme()) {
        when (tone) {
            StatusTone.Ready -> StatusColors(NightTealSoft, Color(0xFFC8E9DE))
            StatusTone.Processing -> StatusColors(NightAmberSoft, Color(0xFFF6DFB6))
            StatusTone.Failed -> StatusColors(NightRustSoft, Color(0xFFF8D5CC))
            StatusTone.Neutral -> StatusColors(NightPaperRecessed, NightInkMuted)
        }
    } else {
        when (tone) {
            StatusTone.Ready -> StatusColors(FieldTealSoft, FieldTealDeep)
            StatusTone.Processing -> StatusColors(FieldAmberSoft, FieldAmberDeep)
            StatusTone.Failed -> StatusColors(FieldRustSoft, FieldRustDeep)
            StatusTone.Neutral -> StatusColors(PaperRecessed, InkMuted)
        }
    }
}
