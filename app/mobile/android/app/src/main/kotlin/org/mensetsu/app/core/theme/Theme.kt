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

val Paper = Color(0xFFF7F6F2)
val PaperRaised = Color(0xFFFFFFFF)
val PaperRecessed = Color(0xFFEFEDE7)
val StudioActive = Color(0xFFE8EEFD)
val Rule = Color(0xFFE2E0D8)
val RuleStrong = Color(0xFFCECCC2)

val Ink = Color(0xFF111318)
val InkSecondary = Color(0xFF3F4451)
val InkMuted = Color(0xFF646A78)

val FieldTeal = Color(0xFF1D4ED8)
val FieldTealDeep = Color(0xFF1E40AF)
val FieldTealSoft = Color(0xFFE8EEFD)

val StudioGreen = Color(0xFF15803D)
val StudioGreenDeep = Color(0xFF14532D)
val StudioGreenSoft = Color(0xFFDCFCE7)

val FieldRust = Color(0xFFC70018)
val FieldRustDeep = Color(0xFF991B1B)
val FieldRustSoft = Color(0xFFFEF2F2)

val FieldAmber = Color(0xFFB45309)
val FieldAmberDeep = Color(0xFF78350F)
val FieldAmberSoft = Color(0xFFFFFBEB)

val NightPaper = Color(0xFF0F141E)
val NightPaperRaised = Color(0xFF161D2B)
val NightPaperRecessed = Color(0xFF1E2738)
val NightStudioActive = Color(0xFF1B2B4B)
val NightRule = Color(0xFF253045)
val NightRuleStrong = Color(0xFF32415E)

val NightInk = Color(0xFFF1F5F9)
val NightInkSecondary = Color(0xFFCBD5E1)
val NightInkMuted = Color(0xFF94A3B8)

val NightTeal = Color(0xFF3B82F6)
val NightTealSoft = Color(0xFF1B2B4B)

val NightGreen = Color(0xFF3FC07A)
val NightGreenDeep = Color(0xFF8CE5B2)
val NightGreenSoft = Color(0xFF172A1D)

val NightRust = Color(0xFFFF6568)
val NightRustSoft = Color(0xFF3D181C)

val NightAmber = Color(0xFFFBBF24)
val NightAmberSoft = Color(0xFF38280B)

val PrimaryIndigo = FieldTeal
val PrimaryLightIndigo = FieldTealSoft
val PrimaryDarkIndigo = FieldTealDeep

val Slate900 = Ink
val Slate700 = InkMuted
val Slate600 = InkMuted
val Slate500 = Color(0xFF64748B)
val Slate400 = Color(0xFF94A3B8)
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
