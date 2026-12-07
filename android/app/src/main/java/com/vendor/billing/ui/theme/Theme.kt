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

private val LightExtended = VendorExtendedColors(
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
    heroStart = Color(0xFFDB2777),   // Vibrant Rose Pink
    heroEnd = Color(0xFF7C3AED)      // Royal Plum
)

private val DarkExtended = VendorExtendedColors(
    cardBg = Color(0xFF1A1429),
    mutedText = Color(0xFFA79FC2),
    success = Color(0xFF34D399),
    successSoft = Color(0xFF064E3B),
    danger = Color(0xFFFB7185),
    dangerSoft = Color(0xFF4C0519),
    warning = Color(0xFFFBBF24),
    warningSoft = Color(0xFF451A03),
    accentBlue = Color(0xFF38BDF8),
    accentBlueSoft = Color(0xFF0C4A6E),
    heroStart = Color(0xFFBE185D),
    heroEnd = Color(0xFF6D28D9)
)

val LocalVendorColors = staticCompositionLocalOf { LightExtended }

private val VibrantLightColors = lightColorScheme(
    primary = Color(0xFFDB2777),          // Vibrant Rose Magenta
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFFCE7F3),
    onPrimaryContainer = Color(0xFF831843),
    secondary = Color(0xFF7C3AED),        // Royal Plum
    onSecondary = Color(0xFFFFFFFF),
    background = Color(0xFFFDF2F8),
    onBackground = Color(0xFF1E1024),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF1E1024),
    surfaceVariant = Color(0xFFF3E8FF),
    onSurfaceVariant = Color(0xFF5B486B),
    error = Color(0xFFE11D48),
    errorContainer = Color(0xFFFFE4E6)
)

private val VibrantDarkColors = darkColorScheme(
    primary = Color(0xFFF472B6),          // Bright Rose Pink
    onPrimary = Color(0xFF500724),
    primaryContainer = Color(0xFF831843),
    onPrimaryContainer = Color(0xFFFCE7F3),
    secondary = Color(0xFFA78BFA),        // Soft Violet
    onSecondary = Color(0xFF2E1065),
    background = Color(0xFF110B1C),
    onBackground = Color(0xFFFDF4FF),
    surface = Color(0xFF1A1429),
    onSurface = Color(0xFFFDF4FF),
    surfaceVariant = Color(0xFF261D3B),
    onSurfaceVariant = Color(0xFFA79FC2),
    error = Color(0xFFFB7185),
    errorContainer = Color(0xFF4C0519)
)

private val VendorTypography = Typography(
    headlineSmall = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Bold),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold),
    bodyMedium = TextStyle(fontSize = 14.sp),
    bodySmall = TextStyle(fontSize = 12.sp)
)

@Composable
fun VendorBillingTheme(
    darkTheme: Boolean = false,
    content: @Composable () -> Unit
) {
    val colorScheme = if (darkTheme) VibrantDarkColors else VibrantLightColors
    val extended = if (darkTheme) DarkExtended else LightExtended

    CompositionLocalProvider(LocalVendorColors provides extended) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = VendorTypography,
            content = content
        )
    }
}
