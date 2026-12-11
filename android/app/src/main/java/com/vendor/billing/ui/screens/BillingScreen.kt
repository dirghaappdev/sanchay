package com.vendor.billing.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.model.ShopCategoryConfig
import com.vendor.billing.ui.theme.LocalVendorColors
import com.vendor.billing.ui.util.formatBillReceipt
import com.vendor.billing.ui.util.openWhatsAppShare
import java.util.Locale

@Composable
fun BillingScreen(
    products: List<Product>,
    orders: List<Order>,
    cartQuantities: Map<String, Int>,
    giftWrapFeeDefault: Double,
    shopProfile: ShopProfile,
    categoryConfig: ShopCategoryConfig,
    strings: AppStrings,
    onQuantityChange: (productId: String, qty: Int) -> Unit,
    onSubmitBill: (customerName: String, customerPhone: String, discount: Double, paymentMode: String, giftWrapCharge: Double) -> Unit,
    onCancelOrder: (orderId: String) -> Unit
) {
    val vc = LocalVendorColors.current
    val context = LocalContext.current
    var showHistory by remember { mutableStateOf(false) }
    var search by remember { mutableStateOf("") }
    var customerName by remember { mutableStateOf("") }
    var customerPhone by remember { mutableStateOf("") }
    var discountInput by remember { mutableStateOf("0") }
    var giftWrapEnabled by remember { mutableStateOf(false) }
    var paymentMode by remember { mutableStateOf("CASH") }

    val totalItemsInCart = cartQuantities.values.sum()
    val cartSubtotal = products.sumOf { p -> (cartQuantities[p.id] ?: 0) * p.sellingPrice }
    val giftWrapFee = if (categoryConfig.showGiftWrap && giftWrapEnabled && totalItemsInCart > 0) giftWrapFeeDefault else 0.0
    val discount = (discountInput.toDoubleOrNull() ?: 0.0).coerceIn(0.0, cartSubtotal + giftWrapFee)
    val finalTotal = (cartSubtotal + giftWrapFee - discount).coerceAtLeast(0.0)

    val filteredProducts = remember(products, search) {
        val q = search.trim()
        if (q.isEmpty()) products
        else products.filter { it.name.contains(q, ignoreCase = true) || it.sku.contains(q, ignoreCase = true) }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            FilterChip(
                selected = !showHistory,
                onClick = { showHistory = false },
                label = { Text(strings.createBill) },
                modifier = Modifier.weight(1f)
            )
            FilterChip(
                selected = showHistory,
                onClick = { showHistory = true },
                label = { Text("${strings.billsLabel} (${orders.size})") },
                modifier = Modifier.weight(1f)
            )
        }

        if (!showHistory) {
            OutlinedTextField(
                value = search,
                onValueChange = { search = it },
                placeholder = { Text(strings.tapToAdd) },
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
            )
            Spacer(modifier = Modifier.height(8.dp))

            LazyColumn(
                modifier = Modifier
                    .weight(1f)
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                items(filteredProducts, key = { it.id }) { product ->
                    val qty = cartQuantities[product.id] ?: 0
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(12.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(product.name, fontWeight = FontWeight.SemiBold)
                                Text(
                                    text = "${product.sellingPrice} / ${product.unit} • ${product.stockQty}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = vc.mutedText
                                )
                            }
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                OutlinedButton(
                                    onClick = { onQuantityChange(product.id, (qty - 1).coerceAtLeast(0)) },
                                    enabled = qty > 0,
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text("-") }
                                Text(
                                    text = qty.toString(),
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.padding(horizontal = 4.dp)
                                )
                                Button(
                                    onClick = {
                                        if (qty < product.stockQty) onQuantityChange(product.id, qty + 1)
                                    },
                                    enabled = qty < product.stockQty,
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text("+") }
                            }
                        }
                    }
                }
            }

            Surface(
                tonalElevation = 4.dp,
                shadowElevation = 6.dp,
                color = vc.cardBg,
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(
                            value = customerName,
                            onValueChange = { customerName = it },
                            placeholder = { Text(strings.customerOptional) },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = customerPhone,
                            onValueChange = { customerPhone = it },
                            placeholder = { Text("Phone (10-digit)") },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = discountInput,
                            onValueChange = { discountInput = it },
                            label = { Text(strings.discountLabel) },
                            singleLine = true,
                            modifier = Modifier.weight(0.75f)
                        )
                    }
                    if (categoryConfig.showGiftWrap) {
                        FilterChip(
                            selected = giftWrapEnabled,
                            onClick = { giftWrapEnabled = !giftWrapEnabled },
                            label = { Text(strings.giftWrapLabel) }
                        )
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        listOf("CASH", "UPI", "CARD").forEach { mode ->
                            FilterChip(
                                selected = paymentMode == mode,
                                onClick = { paymentMode = mode },
                                label = { Text(mode) }
                            )
                        }
                        Spacer(modifier = Modifier.weight(1f))
                        Button(
                            onClick = {
                                onSubmitBill(customerName, customerPhone, discount, paymentMode, giftWrapFee)
                                customerName = ""
                                customerPhone = ""
                                discountInput = "0"
                                giftWrapEnabled = false
                            },
                            enabled = totalItemsInCart > 0,
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            Text(
                                text = String.format(Locale.US, "%d • %.0f", totalItemsInCart, finalTotal),
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(orders, key = { it.id }) { order ->
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text(order.invoiceNumber, fontWeight = FontWeight.Bold)
                                Text(
                                    text = String.format(Locale.US, "%.2f", order.totalAmount),
                                    fontWeight = FontWeight.Bold,
                                    color = if (order.status == "COMPLETED") vc.success else vc.danger
                                )
                            }
                            val phonePart = if (order.customerPhone.isNotBlank()) " (${order.customerPhone})" else ""
                            Text(
                                text = "${order.customerName}$phonePart • ${order.paymentMode} • ${order.status}",
                                style = MaterialTheme.typography.bodySmall,
                                color = vc.mutedText
                            )
                            Text(
                                text = order.items.joinToString(", ") { "${it.productName} × ${it.quantity}" },
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.padding(top = 4.dp)
                            )
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(top = 6.dp),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                OutlinedButton(
                                    onClick = {
                                        openWhatsAppShare(
                                            context,
                                            order.customerPhone,
                                            formatBillReceipt(shopProfile, order)
                                        )
                                    },
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text("Share WhatsApp")
                                }
                                if (order.status == "COMPLETED") {
                                    TextButton(onClick = { onCancelOrder(order.id) }) {
                                        Text(strings.cancelAndRestore, color = vc.danger)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
