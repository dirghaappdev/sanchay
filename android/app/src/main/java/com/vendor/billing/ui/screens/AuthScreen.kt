package com.vendor.billing.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.PhoneAndroid
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import com.vendor.billing.R
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.vendor.billing.ui.theme.LocalVendorColors

@Composable
fun AuthScreen(
    isLoading: Boolean,
    errorMessage: String?,
    onLogin: (identifier: String, password: String) -> Unit,
    onSignup: (fullName: String, identifier: String, password: String) -> Unit
) {
    val vc = LocalVendorColors.current
    var isSignupMode by remember { mutableStateOf(false) }
    var fullName by remember { mutableStateOf("") }
    var identifier by remember { mutableStateOf("") }
    val pinDigits = remember { mutableStateListOf("", "", "", "", "", "") }
    val pinFocusRequesters = remember { List(6) { FocusRequester() } }
    var showPin by remember { mutableStateOf(false) }
    var fullNameError by remember { mutableStateOf<String?>(null) }
    var identifierError by remember { mutableStateOf<String?>(null) }
    var pinError by remember { mutableStateOf<String?>(null) }

    fun combinedPin(): String = pinDigits.joinToString("")

    fun validateAuthFields(): Boolean {
        var valid = true
        if (isSignupMode && fullName.trim().length < 2) {
            fullNameError = "Full name must be at least 2 characters."
            valid = false
        } else {
            fullNameError = null
        }

        if (!Regex("^\\d{10}$").matches(identifier.trim())) {
            identifierError = "Mobile number must be exactly 10 digits."
            valid = false
        } else {
            identifierError = null
        }

        if (!Regex("^\\d{6}$").matches(combinedPin())) {
            pinError = "PIN must be a compulsory 6-digit number (0-9)."
            valid = false
        } else {
            pinError = null
        }
        return valid
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(22.dp))
                .background(Brush.horizontalGradient(listOf(vc.heroStart, vc.heroEnd)))
                .padding(22.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Box(
                    modifier = Modifier
                        .size(62.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(Color.White)
                        .padding(4.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Image(
                        painter = painterResource(id = R.drawable.sanchay_logo),
                        contentDescription = "Sanchay Logo",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize()
                    )
                }
                Column {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(50))
                            .background(Color.White.copy(alpha = 0.22f))
                            .padding(horizontal = 8.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "Made for Smart Shops",
                            color = Color.White,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold
                        )
                    }
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Sanchay",
                        color = Color.White,
                        style = MaterialTheme.typography.headlineSmall,
                        fontWeight = FontWeight.ExtraBold
                    )
                    Text(
                        text = if (isSignupMode) "Start your free digital shop counter today" else "Fast Billing • Live Stock • Digital Khata",
                        color = Color.White.copy(alpha = 0.92f),
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = vc.cardBg),
            elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
            shape = RoundedCornerShape(22.dp)
        ) {
            Column(
                modifier = Modifier.padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    FilterChip(
                        selected = !isSignupMode,
                        onClick = {
                            isSignupMode = false
                            fullNameError = null
                            identifierError = null
                            pinError = null
                        },
                        label = { Text("Login") },
                        modifier = Modifier.weight(1f)
                    )
                    FilterChip(
                        selected = isSignupMode,
                        onClick = {
                            isSignupMode = true
                            fullNameError = null
                            identifierError = null
                            pinError = null
                        },
                        label = { Text("Create Account") },
                        modifier = Modifier.weight(1f)
                    )
                }

                if (isSignupMode) {
                    OutlinedTextField(
                        value = fullName,
                        onValueChange = { fullName = it; fullNameError = null },
                        label = { Text("Your Full Name *") },
                        leadingIcon = { Icon(Icons.Rounded.Person, contentDescription = null) },
                        isError = fullNameError != null,
                        supportingText = fullNameError?.let { err -> { Text(err) } },
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth()
                    )
                }

                OutlinedTextField(
                    value = identifier,
                    onValueChange = { next ->
                        identifier = next.filter(Char::isDigit).take(10)
                        identifierError = null
                    },
                    label = { Text("10-Digit Mobile Number *") },
                    leadingIcon = { Icon(Icons.Rounded.PhoneAndroid, contentDescription = null) },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                    isError = identifierError != null,
                    supportingText = {
                        Text(identifierError ?: "Enter 10-digit contact number only")
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                )

                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Lock,
                            contentDescription = null,
                            tint = if (pinError != null) vc.danger else vc.mutedText,
                            modifier = Modifier.size(16.dp)
                        )
                        Text(
                            text = "6-Digit PIN *",
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.SemiBold,
                            color = if (pinError != null) vc.danger else MaterialTheme.colorScheme.onSurface
                        )
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        pinDigits.forEachIndexed { idx, digit ->
                            val boxBorderColor = when {
                                pinError != null -> vc.danger
                                digit.isNotEmpty() -> MaterialTheme.colorScheme.primary
                                else -> vc.mutedText.copy(alpha = 0.45f)
                            }
                            BasicTextField(
                                value = digit,
                                onValueChange = { raw ->
                                    pinError = null
                                    val digits = raw.filter(Char::isDigit)
                                    if (digits.length > 1) {
                                        var pos = idx
                                        for (ch in digits) {
                                            if (pos >= 6) break
                                            pinDigits[pos] = ch.toString()
                                            pos++
                                        }
                                        val nextTarget = pos.coerceAtMost(5)
                                        pinFocusRequesters[nextTarget].requestFocus()
                                    } else {
                                        pinDigits[idx] = digits.take(1)
                                        if (digits.isNotEmpty() && idx < 5) {
                                            pinFocusRequesters[idx + 1].requestFocus()
                                        }
                                    }
                                },
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                                visualTransformation = if (showPin) VisualTransformation.None else PasswordVisualTransformation(),
                                textStyle = TextStyle(
                                    color = MaterialTheme.colorScheme.onSurface,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = MaterialTheme.typography.bodyMedium.fontSize,
                                    textAlign = TextAlign.Center
                                ),
                                cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                                decorationBox = { innerTextField ->
                                    Box(
                                        modifier = Modifier
                                            .width(36.dp)
                                            .height(40.dp)
                                            .clip(RoundedCornerShape(8.dp))
                                            .border(1.5.dp, boxBorderColor, RoundedCornerShape(8.dp))
                                            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)),
                                        contentAlignment = Alignment.Center
                                    ) {
                                        innerTextField()
                                    }
                                },
                                modifier = Modifier
                                    .width(36.dp)
                                    .focusRequester(pinFocusRequesters[idx])
                                    .onPreviewKeyEvent { event ->
                                        if (
                                            event.type == KeyEventType.KeyDown &&
                                            event.key == Key.Backspace &&
                                            pinDigits[idx].isEmpty() &&
                                            idx > 0
                                        ) {
                                            pinDigits[idx - 1] = ""
                                            pinFocusRequesters[idx - 1].requestFocus()
                                            true
                                        } else {
                                            false
                                        }
                                    }
                            )
                        }

                        TextButton(
                            onClick = { showPin = !showPin },
                            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                            modifier = Modifier.height(40.dp)
                        ) {
                            Icon(
                                imageVector = if (showPin) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility,
                                contentDescription = "Toggle PIN visibility",
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.size(4.dp))
                            Text(
                                text = if (showPin) "Hide" else "Show PIN",
                                style = MaterialTheme.typography.labelMedium
                            )
                        }
                    }

                    Text(
                        text = pinError ?: "Compulsory 6-digit numeric PIN (0-9)",
                        style = MaterialTheme.typography.bodySmall,
                        color = if (pinError != null) vc.danger else vc.mutedText
                    )
                }

                if (!errorMessage.isNullOrBlank()) {
                    Text(
                        text = errorMessage,
                        color = vc.danger,
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium
                    )
                }

                Button(
                    onClick = {
                        if (!validateAuthFields()) return@Button
                        if (isSignupMode) {
                            onSignup(fullName.trim(), identifier.trim(), combinedPin())
                        } else {
                            onLogin(identifier.trim(), combinedPin())
                        }
                    },
                    enabled = !isLoading,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(50.dp)
                ) {
                    if (isLoading) {
                        CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp, color = Color.White)
                    } else {
                        Text(
                            text = if (isSignupMode) "Create Shop Account →" else "Login to My Shop →",
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            listOf("Instant Bills" to "PDF & WhatsApp", "Auto Reorder" to "Khata & Alerts", "Cloud Synced" to "100% Safe").forEach { (sub, title) ->
                Card(
                    modifier = Modifier.weight(1f),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                    elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 10.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(
                            text = title,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary
                        )
                        Text(sub, style = MaterialTheme.typography.labelSmall, color = vc.mutedText)
                    }
                }
            }
        }
    }
}
