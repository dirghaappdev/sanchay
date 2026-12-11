package com.vendor.billing.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

enum class AppPalette(val id: String, val label: String, val primaryColor: Color) {
    ROSE("rose", "Rose Plum", Color(0xFFDB2777)),
    EMERALD("emerald", "Emerald Mint", Color(0xFF059669)),
    INDIGO("indigo", "Royal Indigo", Color(0xFF4F46E5)),
    AMBER("amber", "Sunset Amber", Color(0xFFEA580C)),
    OCEAN("ocean", "Ocean Teal", Color(0xFF0891B2));

    companion object {
        fun fromId(id: String?): AppPalette =
            entries.firstOrNull { it.id.equals(id, ignoreCase = true) } ?: ROSE
    }
}

data class VendorExtendedColors(
    val cardBg: Color,
    val mutedText: Color,
    val success: Color,
    val successSoft: Color,
    val danger: Color,
    val dangerSoft: Color,
    val warning: Color,
    val warningSoft: Color,
    val accentBlue: Color,
    val accentBlueSoft: Color,
    val heroStart: Color,
    val heroEnd: Color
)

private val DefaultLightExtended = VendorExtendedColors(
    cardBg = Color(0xFFFFFFFF),
    mutedText = Color(0xFF64748B),
    success = Color(0xFF059669),
    successSoft = Color(0xFFD1FAE5),
    danger = Color(0xFFE11D48),
    dangerSoft = Color(0xFFFFE4E6),
    warning = Color(0xFFD97706),
    warningSoft = Color(0xFFFEF3C7),
    accentBlue = Color(0xFF0284C7),
    accentBlueSoft = Color(0xFFE0F2FE),
    heroStart = Color(0xFFDB2777),
    heroEnd = Color(0xFF7C3AED)
)

val LocalVendorColors = staticCompositionLocalOf { DefaultLightExtended }

private fun paletteColors(palette: AppPalette, dark: Boolean) = when (palette) {
    AppPalette.ROSE -> if (!dark) Triple(Color(0xFFDB2777), Color(0xFF7C3AED), Color(0xFFFDF2F8))
    else Triple(Color(0xFFF472B6), Color(0xFFA78BFA), Color(0xFF110B1C))

    AppPalette.EMERALD -> if (!dark) Triple(Color(0xFF059669), Color(0xFF0D9488), Color(0xFFECFDF5))
    else Triple(Color(0xFF34D399), Color(0xFF2DD4BF), Color(0xFF071914))

    AppPalette.INDIGO -> if (!dark) Triple(Color(0xFF4F46E5), Color(0xFFEC4899), Color(0xFFEEF2FF))
    else Triple(Color(0xFF818CF8), Color(0xFFF472B6), Color(0xFF0B1120))

    AppPalette.AMBER -> if (!dark) Triple(Color(0xFFEA580C), Color(0xFFDB2777), Color(0xFFFFF7ED))
    else Triple(Color(0xFFFB923C), Color(0xFFF472B6), Color(0xFF1A0F08))

    AppPalette.OCEAN -> if (!dark) Triple(Color(0xFF0891B2), Color(0xFF2563EB), Color(0xFFECFEFF))
    else Triple(Color(0xFF22D3EE), Color(0xFF60A5FA), Color(0xFF071622))
}

private val VendorTypography = Typography(
    headlineSmall = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Bold),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold),
    bodyMedium = TextStyle(fontSize = 14.sp),
    bodySmall = TextStyle(fontSize = 12.sp)
)

@Composable
fun VendorBillingTheme(
    darkTheme: Boolean = false,
    palette: AppPalette = AppPalette.ROSE,
    content: @Composable () -> Unit
) {
    val (primary, secondary, bg) = paletteColors(palette, darkTheme)

    val colorScheme = if (darkTheme) {
        darkColorScheme(
            primary = primary,
            onPrimary = Color(0xFF0F172A),
            secondary = secondary,
            onSecondary = Color(0xFF0F172A),
            background = bg,
            onBackground = Color(0xFFF8FAFC),
            surface = Color(0xFF181F30),
            onSurface = Color(0xFFF8FAFC),
            surfaceVariant = Color(0xFF242D42),
            onSurfaceVariant = Color(0xFFA3B1C6),
            error = Color(0xFFFB7185),
            errorContainer = Color(0xFF4C0519)
        )
    } else {
        lightColorScheme(
            primary = primary,
            onPrimary = Color.White,
            secondary = secondary,
            onSecondary = Color.White,
            background = bg,
            onBackground = Color(0xFF0F172A),
            surface = Color.White,
            onSurface = Color(0xFF0F172A),
            surfaceVariant = Color(0xFFF1F5F9),
            onSurfaceVariant = Color(0xFF475569),
            error = Color(0xFFE11D48),
            errorContainer = Color(0xFFFFE4E6)
        )
    }

    val extended = if (darkTheme) {
        VendorExtendedColors(
            cardBg = Color(0xFF181F30),
            mutedText = Color(0xFFA3B1C6),
            success = Color(0xFF34D399),
            successSoft = Color(0xFF064E3B),
            danger = Color(0xFFFB7185),
            dangerSoft = Color(0xFF4C0519),
            warning = Color(0xFFFBBF24),
            warningSoft = Color(0xFF451A03),
            accentBlue = Color(0xFF38BDF8),
            accentBlueSoft = Color(0xFF0C4A6E),
            heroStart = primary,
            heroEnd = secondary
        )
    } else {
        DefaultLightExtended.copy(heroStart = primary, heroEnd = secondary)
    }

    CompositionLocalProvider(LocalVendorColors provides extended) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = VendorTypography,
            content = content
        )
    }
}
