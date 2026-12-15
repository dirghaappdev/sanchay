package com.vendor.billing.ui.screens

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import com.vendor.billing.R
import java.io.ByteArrayOutputStream
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Badge
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.Palette
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.data.model.ShopUpsertRequest
import com.vendor.billing.ui.model.ShopCategoryCatalog
import com.vendor.billing.ui.theme.AppPalette
import com.vendor.billing.ui.theme.LocalVendorColors

private fun normalizeShopPhone(raw: String): String? {
    val trimmed = raw.trim()
    if (trimmed.isEmpty()) return ""
    var digits = trimmed.replace(Regex("[\\s\\-()]+"), "")
    if (digits.startsWith("+91") && digits.length == 13) digits = digits.drop(3)
    return if (Regex("^\\d{10}$").matches(digits)) digits else null
}

private fun encodeLogoUriToDataUrl(context: Context, uri: Uri): String? {
    return try {
        val rawBitmap = context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) } ?: return null
        val maxDim = 256
        val ratio = minOf(maxDim.toFloat() / rawBitmap.width.coerceAtLeast(1), maxDim.toFloat() / rawBitmap.height.coerceAtLeast(1), 1f)
        val scaled = if (ratio < 1f) {
            Bitmap.createScaledBitmap(rawBitmap, (rawBitmap.width * ratio).toInt().coerceAtLeast(1), (rawBitmap.height * ratio).toInt().coerceAtLeast(1), true)
        } else rawBitmap
        val out = ByteArrayOutputStream()
        scaled.compress(Bitmap.CompressFormat.JPEG, 85, out)
        "data:image/jpeg;base64,${Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)}"
    } catch (_: Exception) {
        null
    }
}

private fun decodeDataUrlBitmap(dataUrl: String): Bitmap? {
    if (!dataUrl.startsWith("data:image/")) return null
    val idx = dataUrl.indexOf("base64,")
    if (idx < 0) return null
    return try {
        val bytes = Base64.decode(dataUrl.substring(idx + 7), Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
    } catch (_: Exception) {
        null
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ShopSetupScreen(
    existingShop: ShopProfile?,
    ownerDefaultName: String,
    ownerIdentifier: String,
    isLoading: Boolean,
    isDarkTheme: Boolean,
    currentPalette: AppPalette,
    canCancel: Boolean,
    onToggleTheme: () -> Unit,
    onSelectPalette: (AppPalette) -> Unit,
    onCancel: () -> Unit,
    onSaveShop: (ShopUpsertRequest) -> Unit
) {
    val vc = LocalVendorColors.current
    val context = LocalContext.current
    val initialPhone = existingShop?.phone?.takeIf { it.isNotBlank() }
        ?: ownerIdentifier.takeIf { it.isNotBlank() && !it.contains("@") }
        ?: ""

    var shopName by remember(existingShop) { mutableStateOf(existingShop?.shopName ?: "") }
    var ownerName by remember(existingShop) { mutableStateOf(existingShop?.ownerName ?: ownerDefaultName) }
    var shopType by remember(existingShop) { mutableStateOf(existingShop?.shopType ?: "General, Cosmetic & Gift Shoppee") }
    var phone by remember(existingShop) { mutableStateOf(initialPhone) }
    var address by remember(existingShop) { mutableStateOf(existingShop?.address ?: "") }
    var city by remember(existingShop) { mutableStateOf(existingShop?.city ?: "") }
    var upiId by remember(existingShop) { mutableStateOf(existingShop?.upiId ?: "") }
    var gstNumber by remember(existingShop) { mutableStateOf(existingShop?.gstNumber ?: "") }
    var shopLogo by remember(existingShop) { mutableStateOf(existingShop?.shopLogo ?: "") }
    var localError by remember { mutableStateOf<String?>(null) }

    val logoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            val encoded = encodeLogoUriToDataUrl(context, uri)
            if (encoded != null) {
                shopLogo = encoded
                localError = null
            } else {
                localError = "Could not load selected shop logo image."
            }
        }
    }
    val customBitmap = remember(shopLogo) { decodeDataUrlBitmap(shopLogo) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(44.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(Color.White)
                    .padding(4.dp),
                contentAlignment = Alignment.Center
            ) {
                Image(
                    painter = painterResource(id = R.drawable.sanchay_logo),
                    contentDescription = "Sanchay",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize()
                )
            }
            Column {
                Text(
                    text = if (existingShop == null) "Setup Your Shop" else "Shop Settings",
                    style = MaterialTheme.typography.headlineSmall
                )
                Text(
                    text = "Enter your shop details and choose your app theme",
                    style = MaterialTheme.typography.bodySmall,
                    color = vc.mutedText
                )
            }
        }

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = vc.cardBg),
            shape = RoundedCornerShape(18.dp)
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(52.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .background(Color.White)
                                .padding(4.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            if (customBitmap != null) {
                                Image(
                                    bitmap = customBitmap.asImageBitmap(),
                                    contentDescription = "Shop Logo",
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(10.dp))
                                )
                            } else {
                                Image(
                                    painter = painterResource(id = R.drawable.sanchay_logo),
                                    contentDescription = "Default Sanchay Icon",
                                    contentScale = ContentScale.Fit,
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                        }
                        Column {
                            Text("Shop Logo (Optional)", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Bold)
                            Text(
                                if (customBitmap != null) "Custom shop logo active" else "Default Sanchay icon shown",
                                style = MaterialTheme.typography.bodySmall,
                                color = vc.mutedText
                            )
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedButton(onClick = { logoPicker.launch("image/*") }) {
                            Text("Upload")
                        }
                        if (shopLogo.isNotBlank()) {
                            OutlinedButton(onClick = { shopLogo = "" }) {
                                Text("Reset")
                            }
                        }
                    }
                }
                OutlinedTextField(
                    value = shopName,
                    onValueChange = { shopName = it; localError = null },
                    label = { Text("Shop Name *") },
                    leadingIcon = { Icon(Icons.Rounded.Storefront, contentDescription = null) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = ownerName,
                    onValueChange = { ownerName = it },
                    label = { Text("Owner Name") },
                    leadingIcon = { Icon(Icons.Rounded.Badge, contentDescription = null) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = phone,
                    onValueChange = { next ->
                        phone = next.filter(Char::isDigit).take(10)
                        localError = null
                    },
                    label = { Text("Shop Phone Number (10 digits)") },
                    leadingIcon = { Icon(Icons.Rounded.Phone, contentDescription = null) },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Text("Shop Category *", style = MaterialTheme.typography.bodySmall, color = vc.mutedText)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    ShopCategoryCatalog.profiles.forEach { preset ->
                        FilterChip(
                            selected = shopType.equals(preset.label, ignoreCase = true),
                            onClick = { shopType = preset.label },
                            label = { Text(preset.label) }
                        )
                    }
                }
                OutlinedTextField(
                    value = address,
                    onValueChange = { address = it },
                    label = { Text("Shop Address") },
                    leadingIcon = { Icon(Icons.Rounded.LocationOn, contentDescription = null) },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = city,
                    onValueChange = { city = it },
                    label = { Text("City") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = upiId,
                        onValueChange = { upiId = it },
                        label = { Text("UPI ID (Optional)") },
                        leadingIcon = { Icon(Icons.Rounded.Payments, contentDescription = null) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = gstNumber,
                        onValueChange = { gstNumber = it },
                        label = { Text("GSTIN (Optional)") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                }

                Spacer(modifier = Modifier.height(4.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Icon(Icons.Rounded.Palette, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                        Text("App Color Theme", style = MaterialTheme.typography.titleMedium)
                    }
                    FilterChip(
                        selected = isDarkTheme,
                        onClick = onToggleTheme,
                        label = { Text(if (isDarkTheme) "Dark Mode" else "Light Mode") }
                    )
                }

                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    AppPalette.entries.forEach { pal ->
                        FilterChip(
                            selected = currentPalette == pal,
                            onClick = { onSelectPalette(pal) },
                            label = { Text(pal.label) }
                        )
                    }
                }

                if (!localError.isNullOrBlank()) {
                    Text(
                        text = localError!!,
                        color = vc.danger,
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium
                    )
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            if (canCancel) {
                OutlinedButton(
                    onClick = onCancel,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier
                        .weight(1f)
                        .height(50.dp)
                ) {
                    Text("Cancel")
                }
            }
            Button(
                onClick = {
                    val cleanName = shopName.trim()
                    if (cleanName.length < 2) {
                        localError = "Shop name must be at least 2 characters."
                        return@Button
                    }
                    val normalizedPhone = normalizeShopPhone(phone)
                    if (normalizedPhone == null) {
                        localError = "Shop phone must be a valid 10-digit mobile number."
                        return@Button
                    }
                    onSaveShop(
                        ShopUpsertRequest(
                            shopName = cleanName,
                            ownerName = ownerName.trim(),
                            shopType = shopType.trim(),
                            phone = normalizedPhone,
                            address = address.trim(),
                            city = city.trim(),
                            gstNumber = gstNumber.trim(),
                            upiId = upiId.trim(),
                            currencySymbol = existingShop?.currencySymbol ?: "₹",
                            defaultTaxPercent = existingShop?.defaultTaxPercent ?: 0.0,
                            giftWrapFee = existingShop?.giftWrapFee ?: 20.0,
                            invoicePrefix = existingShop?.invoicePrefix ?: "SNC",
                            themePalette = currentPalette.id,
                            shopLogo = shopLogo
                        )
                    )
                },
                enabled = !isLoading,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier
                    .weight(1.4f)
                    .height(50.dp)
            ) {
                Text("Save Shop & Continue", fontWeight = FontWeight.Bold)
            }
        }
        Spacer(modifier = Modifier.height(12.dp))
    }
}
