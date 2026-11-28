package br.yoofree.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import br.yoofree.app.R

/** Modo de tema escolhido nas configuracoes. */
enum class ThemeMode(val id: String, val labelRes: Int) {
    System("system", R.string.theme_system),
    Light("light", R.string.theme_light),
    Dark("dark", R.string.theme_dark);

    companion object {
        fun fromId(id: String?): ThemeMode = entries.firstOrNull { it.id == id } ?: System
    }
}

/** Paleta nomeada do app; a UI referencia pelos getters top-level abaixo. */
data class YooFreePalette(
    val bg: Color,
    val panel: Color,
    val panelHi: Color,
    val hairline: Color,
    val textHigh: Color,
    val textLow: Color,
    val accent: Color,
    val onAccent: Color,
    val good: Color,
    val bad: Color,
)

// Paleta escura: neutros M3 com tinta violeta (semente do icone do app).
private val DarkPalette = YooFreePalette(
    bg = Color(0xFF0F0D15),
    panel = Color(0xFF17141F),
    panelHi = Color(0xFF221E2C),
    hairline = Color(0xFF39343F),
    textHigh = Color(0xFFE8E2F2),
    textLow = Color(0xFFA9A2B8),
    accent = Color(0xFFC6B8FF),
    onAccent = Color(0xFF2A1E5C),
    good = Color(0xFF6FDCB0),
    bad = Color(0xFFFFB4AB),
)

// Paleta clara: mesmos neutros M3 em versao dia, com violeta mais fundo
// pra manter contraste.
private val LightPalette = YooFreePalette(
    bg = Color(0xFFFDF7FF),
    panel = Color(0xFFF8F1FA),
    panelHi = Color(0xFFECE3F2),
    hairline = Color(0xFFCAC4D0),
    textHigh = Color(0xFF1C1B1F),
    textLow = Color(0xFF5C5965),
    accent = Color(0xFF5A4FBF),
    onAccent = Color(0xFFFFFFFF),
    good = Color(0xFF1F8A5F),
    bad = Color(0xFFC0392B),
)

private val LocalYooFreePalette = staticCompositionLocalOf { DarkPalette }

// Getters top-level: a UI toda continua usando `Bg`, `Accent`, etc. e segue o
// tema ativo sem tocar em cada chamada.
val Bg: Color @Composable get() = LocalYooFreePalette.current.bg
val Panel: Color @Composable get() = LocalYooFreePalette.current.panel
val PanelHi: Color @Composable get() = LocalYooFreePalette.current.panelHi
val Hairline: Color @Composable get() = LocalYooFreePalette.current.hairline
val TextHigh: Color @Composable get() = LocalYooFreePalette.current.textHigh
val TextLow: Color @Composable get() = LocalYooFreePalette.current.textLow
val Accent: Color @Composable get() = LocalYooFreePalette.current.accent
val OnAccent: Color @Composable get() = LocalYooFreePalette.current.onAccent
val Good: Color @Composable get() = LocalYooFreePalette.current.good
val Bad: Color @Composable get() = LocalYooFreePalette.current.bad

private val YooFreeDarkColors = darkColorScheme(
    primary = DarkPalette.accent,
    onPrimary = DarkPalette.onAccent,
    primaryContainer = Color(0xFF453A78),
    onPrimaryContainer = Color(0xFFE6DFFF),
    secondary = Color(0xFFCAC1DC),
    onSecondary = Color(0xFF322D42),
    secondaryContainer = Color(0xFF453A5A),
    onSecondaryContainer = Color(0xFFE6DFF7),
    tertiary = Color(0xFFE8B9D5),
    onTertiary = Color(0xFF46243A),
    background = DarkPalette.bg,
    onBackground = DarkPalette.textHigh,
    surface = DarkPalette.bg,
    onSurface = DarkPalette.textHigh,
    surfaceVariant = DarkPalette.panelHi,
    onSurfaceVariant = DarkPalette.textLow,
    surfaceDim = Color(0xFF0F0D15),
    surfaceBright = Color(0xFF35313E),
    surfaceContainerLowest = Color(0xFF0A0810),
    surfaceContainerLow = DarkPalette.panel,
    surfaceContainer = Color(0xFF1D1A25),
    surfaceContainerHigh = DarkPalette.panelHi,
    surfaceContainerHighest = Color(0xFF2D2835),
    outline = Color(0xFF948E9F),
    outlineVariant = DarkPalette.hairline,
    error = DarkPalette.bad,
    onError = Color(0xFF690005),
    errorContainer = Color(0xFF93000A),
    onErrorContainer = Color(0xFFFFDAD6),
)

private val YooFreeLightColors = lightColorScheme(
    primary = LightPalette.accent,
    onPrimary = LightPalette.onAccent,
    primaryContainer = Color(0xFFE5DEFF),
    onPrimaryContainer = Color(0xFF241A57),
    secondary = Color(0xFF605A71),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFE6DFF7),
    onSecondaryContainer = Color(0xFF1C192B),
    tertiary = Color(0xFF7A5368),
    onTertiary = Color(0xFFFFFFFF),
    background = LightPalette.bg,
    onBackground = LightPalette.textHigh,
    surface = LightPalette.bg,
    onSurface = LightPalette.textHigh,
    surfaceVariant = LightPalette.panelHi,
    onSurfaceVariant = LightPalette.textLow,
    surfaceDim = Color(0xFFDED8E1),
    surfaceBright = Color(0xFFFDF7FF),
    surfaceContainerLowest = Color(0xFFFFFFFF),
    surfaceContainerLow = LightPalette.panel,
    surfaceContainer = Color(0xFFF2EBF4),
    surfaceContainerHigh = LightPalette.panelHi,
    surfaceContainerHighest = Color(0xFFE6DFE9),
    outline = Color(0xFF79747E),
    outlineVariant = LightPalette.hairline,
    error = LightPalette.bad,
    onError = Color(0xFFFFFFFF),
    errorContainer = Color(0xFFFFDAD6),
    onErrorContainer = Color(0xFF410002),
)

private val YooFreeType = Typography(
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 20.sp,
        letterSpacing = 0.2.sp,
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 16.sp,
        letterSpacing = 0.1.sp,
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Normal,
        fontSize = 13.sp,
        lineHeight = 18.sp,
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 12.sp,
        letterSpacing = 0.3.sp,
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.SansSerif,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        letterSpacing = 0.3.sp,
    ),
)

private val YooFreeShapes = Shapes(
    extraSmall = RoundedCornerShape(10.dp),
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(18.dp),
    large = RoundedCornerShape(24.dp),
    extraLarge = RoundedCornerShape(28.dp),
)

@Composable
fun YooFreeTheme(mode: ThemeMode = ThemeMode.System, content: @Composable () -> Unit) {
    val dark = when (mode) {
        ThemeMode.System -> isSystemInDarkTheme()
        ThemeMode.Light -> false
        ThemeMode.Dark -> true
    }
    val palette = if (dark) DarkPalette else LightPalette
    MaterialTheme(
        colorScheme = if (dark) YooFreeDarkColors else YooFreeLightColors,
        typography = YooFreeType,
        shapes = YooFreeShapes,
        content = {
            androidx.compose.runtime.CompositionLocalProvider(
                LocalYooFreePalette provides palette,
                content = content,
            )
        },
    )
}
