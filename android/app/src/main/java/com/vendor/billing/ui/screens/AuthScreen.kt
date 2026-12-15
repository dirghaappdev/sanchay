package com.vendor.billing.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.PhoneAndroid
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import com.vendor.billing.R
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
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
    var pin by remember { mutableStateOf("") }
    var showPin by remember { mutableStateOf(false) }
    var fullNameError by remember { mutableStateOf<String?>(null) }
    var identifierError by remember { mutableStateOf<String?>(null) }
    var pinError by remember { mutableStateOf<String?>(null) }

    fun validateAuthFields(): Boolean {
        var valid = true
        if (isSignupMode && fullName.trim().length < 2) {
            fullNameError = "Full name must be at least 2 characters."
            valid = false
        } else {
            fullNameError = null
        }

        val rawId = identifier.trim()
        val idValid = if (rawId.contains("@")) {
            Regex("^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$").matches(rawId)
        } else {
            var d = rawId.replace(Regex("[\\s\\-()]+"), "")
            if (d.startsWith("+91") && d.length == 13) d = d.drop(3)
            Regex("^\\d{10}$").matches(d)
        }
        if (!idValid) {
            identifierError = "Enter a valid 10-digit phone number or email."
            valid = false
        } else {
            identifierError = null
        }

        if (!Regex("^\\d{6}$").matches(pin.trim())) {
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
                    Text(
                        text = "Sanchay",
                        color = Color.White,
                        style = MaterialTheme.typography.headlineSmall,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        text = "Smart Billing, Stock & Daily Insights",
                        color = Color.White.copy(alpha = 0.9f),
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(18.dp))

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = vc.cardBg),
            shape = RoundedCornerShape(20.dp)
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
                    onValueChange = { identifier = it; identifierError = null },
                    label = { Text("10-Digit Phone Number or Email *") },
                    leadingIcon = { Icon(Icons.Rounded.PhoneAndroid, contentDescription = null) },
                    isError = identifierError != null,
                    supportingText = identifierError?.let { err -> { Text(err) } },
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                )

                OutlinedTextField(
                    value = pin,
                    onValueChange = { next ->
                        if (next.length <= 6) {
                            pin = next
                            pinError = null
                        }
                    },
                    label = { Text("6-Digit PIN *") },
                    leadingIcon = { Icon(Icons.Rounded.Lock, contentDescription = null) },
                    trailingIcon = {
                        IconButton(onClick = { showPin = !showPin }) {
                            Icon(
                                imageVector = if (showPin) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility,
                                contentDescription = "Toggle PIN visibility"
                            )
                        }
                    },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                    visualTransformation = if (showPin) VisualTransformation.None else PasswordVisualTransformation(),
                    isError = pinError != null,
                    supportingText = {
                        Text(pinError ?: "Compulsory 6-digit numeric PIN (0-9)")
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                )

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
                            onSignup(fullName.trim(), identifier.trim(), pin.trim())
                        } else {
                            onLogin(identifier.trim(), pin.trim())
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
                            text = if (isSignupMode) "Sign Up & Setup Shop" else "Login to Shop",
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
            listOf("WhatsApp Bills" to "Fast Billing", "Low Stock" to "Auto Reorder", "Customers" to "Offers & Insights").forEach { (sub, title) ->
                Card(
                    modifier = Modifier.weight(1f),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 10.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(title, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold)
                        Text(sub, style = MaterialTheme.typography.labelSmall, color = vc.mutedText)
                    }
                }
            }
        }
    }
}
