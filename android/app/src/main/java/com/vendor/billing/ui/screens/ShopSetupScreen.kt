package com.vendor.billing.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Badge
import androidx.compose.material.icons.rounded.CardGiftcard
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import com.vendor.billing.ui.theme.LocalVendorColors

@Composable
fun ShopSetupScreen(
    existingShop: ShopProfile?,
    ownerDefaultName: String,
    isLoading: Boolean,
    canCancel: Boolean,
    onCancel: () -> Unit,
    onSaveShop: (ShopUpsertRequest) -> Unit
) {
    val vc = LocalVendorColors.current
    var shopName by remember(existingShop) { mutableStateOf(existingShop?.shopName ?: "") }
    var ownerName by remember(existingShop) { mutableStateOf(existingShop?.ownerName ?: ownerDefaultName) }
    var shopType by remember(existingShop) { mutableStateOf(existingShop?.shopType ?: "General, Cosmetic & Gift Shoppee") }
    var phone by remember(existingShop) { mutableStateOf(existingShop?.phone ?: "") }
    var email by remember(existingShop) { mutableStateOf(existingShop?.email ?: "") }
    var address by remember(existingShop) { mutableStateOf(existingShop?.address ?: "") }
    var city by remember(existingShop) { mutableStateOf(existingShop?.city ?: "") }
    var pincode by remember(existingShop) { mutableStateOf(existingShop?.pincode ?: "") }
    var gstNumber by remember(existingShop) { mutableStateOf(existingShop?.gstNumber ?: "") }
    var upiId by remember(existingShop) { mutableStateOf(existingShop?.upiId ?: "") }
    var currencySymbol by remember(existingShop) { mutableStateOf(existingShop?.currencySymbol ?: "₹") }
    var giftWrapFee by remember(existingShop) { mutableStateOf((existingShop?.giftWrapFee ?: 20.0).toString()) }
    var taxPercent by remember(existingShop) { mutableStateOf((existingShop?.defaultTaxPercent ?: 0.0).toString()) }
    var invoicePrefix by remember(existingShop) { mutableStateOf(existingShop?.invoicePrefix ?: "SNC") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            text = if (existingShop == null) "Setup Your Shop Profile" else "Shop Settings",
            style = MaterialTheme.typography.headlineSmall
        )
        Text(
            text = "All bills, inventory, and analytics will be saved under your shop.",
            style = MaterialTheme.typography.bodySmall,
            color = vc.mutedText
        )

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = vc.cardBg),
            shape = RoundedCornerShape(18.dp)
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                OutlinedTextField(
                    value = shopName,
                    onValueChange = { shopName = it },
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
                    value = shopType,
                    onValueChange = { shopType = it },
                    label = { Text("Shop Category") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = phone,
                        onValueChange = { phone = it },
                        label = { Text("Shop Phone") },
                        leadingIcon = { Icon(Icons.Rounded.Phone, contentDescription = null) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = email,
                        onValueChange = { email = it },
                        label = { Text("Email (optional)") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                }
                OutlinedTextField(
                    value = address,
                    onValueChange = { address = it },
                    label = { Text("Shop Address") },
                    leadingIcon = { Icon(Icons.Rounded.LocationOn, contentDescription = null) },
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = city,
                        onValueChange = { city = it },
                        label = { Text("City") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = pincode,
                        onValueChange = { pincode = it },
                        label = { Text("Pincode") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = upiId,
                        onValueChange = { upiId = it },
                        label = { Text("UPI ID") },
                        leadingIcon = { Icon(Icons.Rounded.Payments, contentDescription = null) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = gstNumber,
                        onValueChange = { gstNumber = it },
                        label = { Text("GSTIN (optional)") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = giftWrapFee,
                        onValueChange = { giftWrapFee = it },
                        label = { Text("Gift Wrap Fee") },
                        leadingIcon = { Icon(Icons.Rounded.CardGiftcard, contentDescription = null) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = taxPercent,
                        onValueChange = { taxPercent = it },
                        label = { Text("Default Tax %") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = currencySymbol,
                        onValueChange = { currencySymbol = it },
                        label = { Text("Currency") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = invoicePrefix,
                        onValueChange = { invoicePrefix = it },
                        label = { Text("Bill Prefix") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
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
                    onSaveShop(
                        ShopUpsertRequest(
                            shopName = shopName.trim(),
                            ownerName = ownerName.trim(),
                            shopType = shopType.trim(),
                            phone = phone.trim(),
                            email = email.trim(),
                            address = address.trim(),
                            city = city.trim(),
                            pincode = pincode.trim(),
                            gstNumber = gstNumber.trim(),
                            upiId = upiId.trim(),
                            currencySymbol = currencySymbol.trim().ifBlank { "₹" },
                            defaultTaxPercent = taxPercent.toDoubleOrNull() ?: 0.0,
                            giftWrapFee = giftWrapFee.toDoubleOrNull() ?: 20.0,
                            invoicePrefix = invoicePrefix.trim().ifBlank { "SNC" }
                        )
                    )
                },
                enabled = !isLoading && shopName.trim().length >= 2,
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
