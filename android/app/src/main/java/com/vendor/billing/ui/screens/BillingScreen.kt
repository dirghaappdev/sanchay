package com.vendor.billing.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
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
import com.vendor.billing.data.model.CustomerSummary
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.model.ShopCategoryConfig
import com.vendor.billing.ui.theme.LocalVendorColors
import com.vendor.billing.ui.util.formatBillReceipt
import com.vendor.billing.ui.util.openWhatsAppShare
import com.vendor.billing.ui.util.printOrderInvoice
import java.util.Locale

@Composable
fun BillingScreen(
    products: List<Product>,
    orders: List<Order>,
    customers: List<CustomerSummary>,
    cartQuantities: Map<String, Int>,
    giftWrapFeeDefault: Double,
    shopProfile: ShopProfile,
    categoryConfig: ShopCategoryConfig,
    strings: AppStrings,
    isSaving: Boolean = false,
    onQuantityChange: (productId: String, qty: Int) -> Unit,
    onSubmitBill: (customerId: String?, customerName: String, customerPhone: String, discount: Double, paymentMode: String, giftWrapCharge: Double, paidAmount: Double?) -> Unit,
    onCancelOrder: (orderId: String) -> Unit
) {
    val vc = LocalVendorColors.current
    val context = LocalContext.current
    var showHistory by remember { mutableStateOf(false) }
    var search by remember { mutableStateOf("") }
    var selectedCustomerId by remember { mutableStateOf<String?>(null) }
    var showCustomerPicker by remember { mutableStateOf(false) }
    var customerName by remember { mutableStateOf("") }
    var customerPhone by remember { mutableStateOf("") }
    var discountInput by remember { mutableStateOf("0") }
    var paidInput by remember { mutableStateOf("") }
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
                    val cur = shopProfile.currencySymbol.ifBlank { "₹" }
                    val selectedCustomer = customers.firstOrNull { it.id == selectedCustomerId }
                    val custQuery = customerName.trim()
                    val matchingCustomers = remember(customers, custQuery) {
                        if (custQuery.isEmpty()) customers
                        else customers.filter {
                            it.name.contains(custQuery, ignoreCase = true) || it.phone.contains(custQuery)
                        }
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = selectedCustomer?.let { "${it.name} (Khata: $cur${String.format(Locale.US, "%.0f", it.khataBalance)})" }
                                ?: "Customer",
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.Bold,
                            color = if ((selectedCustomer?.khataBalance ?: 0.0) > 0) vc.danger else vc.mutedText
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (selectedCustomerId != null) {
                                TextButton(onClick = {
                                    selectedCustomerId = null
                                    customerName = ""
                                    customerPhone = ""
                                    showCustomerPicker = false
                                }) { Text("Clear", color = vc.danger) }
                            }
                            TextButton(onClick = { showCustomerPicker = !showCustomerPicker }) {
                                Text(if (showCustomerPicker) "Hide List" else "Pick (${customers.size})")
                            }
                        }
                    }
                    if (showCustomerPicker || (selectedCustomerId == null && custQuery.isNotEmpty() && matchingCustomers.isNotEmpty())) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(max = 140.dp)
                                .verticalScroll(rememberScrollState()),
                            verticalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            matchingCustomers.forEach { cust ->
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable {
                                            selectedCustomerId = cust.id
                                            customerName = cust.name
                                            customerPhone = cust.phone
                                            showCustomerPicker = false
                                        }
                                        .padding(vertical = 6.dp, horizontal = 8.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text("${cust.name}${if (cust.phone.isNotBlank()) " (${cust.phone})" else ""}", style = MaterialTheme.typography.bodySmall)
                                    Text(
                                        text = if (cust.khataBalance > 0) "Due $cur${String.format(Locale.US, "%.0f", cust.khataBalance)}" else "${cust.totalOrders} bills",
                                        style = MaterialTheme.typography.bodySmall,
                                        fontWeight = FontWeight.Bold,
                                        color = if (cust.khataBalance > 0) vc.danger else vc.success
                                    )
                                }
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(
                            value = customerName,
                            onValueChange = {
                                selectedCustomerId = null
                                customerName = it
                            },
                            placeholder = { Text(strings.customerOptional) },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = customerPhone,
                            onValueChange = { next ->
                                customerPhone = next.filter(Char::isDigit).take(10)
                            },
                            placeholder = { Text("Phone (10 digits)") },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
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
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        FilterChip(
                            selected = paymentMode != "CREDIT",
                            onClick = {
                                if (paymentMode == "CREDIT") paymentMode = "CASH"
                                if (paidInput == "0") paidInput = ""
                            },
                            label = { Text("Receive Payment") },
                            modifier = Modifier.weight(1f)
                        )
                        FilterChip(
                            selected = paymentMode == "CREDIT",
                            onClick = {
                                paymentMode = "CREDIT"
                                if (paidInput.isBlank()) paidInput = "0"
                                if (selectedCustomerId == null && customers.isNotEmpty()) showCustomerPicker = true
                            },
                            label = { Text("Add to Khata") },
                            modifier = Modifier.weight(1f)
                        )
                    }
                    if (paymentMode != "CREDIT") {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            listOf("CASH" to "CASH", "UPI" to "UPI", "CARD" to "CARD").forEach { (mode, label) ->
                                FilterChip(
                                    selected = paymentMode == mode,
                                    onClick = { paymentMode = mode },
                                    label = { Text(label) }
                                )
                            }
                        }
                    } else {
                        Text(
                            "Bill No. & Due amount will be added to this customer's Khata",
                            style = MaterialTheme.typography.bodySmall,
                            color = vc.danger,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                    val paidVal = paidInput.toDoubleOrNull()?.coerceIn(0.0, finalTotal)
                        ?: if (paymentMode == "CREDIT") 0.0 else finalTotal
                    val dueVal = (finalTotal - paidVal).coerceAtLeast(0.0)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedTextField(
                            value = paidInput,
                            onValueChange = { next ->
                                val filtered = next.filter { it.isDigit() || it == '.' }
                                val parts = filtered.split(".")
                                paidInput = if (parts.size > 1) "${parts[0]}.${parts.drop(1).joinToString("")}" else filtered
                            },
                            label = { Text("Paid Now") },
                            placeholder = { Text(String.format(Locale.US, "%.0f", paidVal)) },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        Column(modifier = Modifier.weight(0.9f)) {
                            Text(
                                text = if (dueVal > 0) String.format(Locale.US, "Khata Due: %.0f", dueVal) else "Fully Paid",
                                style = MaterialTheme.typography.bodySmall,
                                fontWeight = FontWeight.Bold,
                                color = if (dueVal > 0) vc.danger else vc.success
                            )
                        }
                        Button(
                            onClick = {
                                val parsedPaid = paidInput.toDoubleOrNull()?.coerceIn(0.0, finalTotal)
                                    ?: if (paymentMode == "CREDIT") 0.0 else null
                                onSubmitBill(selectedCustomerId, customerName, customerPhone, discount, paymentMode, giftWrapFee, parsedPaid)
                                selectedCustomerId = null
                                showCustomerPicker = false
                                customerName = ""
                                customerPhone = ""
                                discountInput = "0"
                                paidInput = ""
                                giftWrapEnabled = false
                            },
                            enabled = totalItemsInCart > 0 && !isSaving,
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            if (isSaving) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp,
                                    color = MaterialTheme.colorScheme.onPrimary
                                )
                            } else {
                                Text(
                                    text = String.format(Locale.US, "%d • %.0f", totalItemsInCart, finalTotal),
                                    fontWeight = FontWeight.Bold
                                )
                            }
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
                            if (order.dueAmount > 0) {
                                Text(
                                    text = String.format(Locale.US, "Paid: %.0f • Khata Due: %.0f", order.paidAmount, order.dueAmount),
                                    style = MaterialTheme.typography.bodySmall,
                                    fontWeight = FontWeight.Bold,
                                    color = vc.danger
                                )
                            }
                            Text(
                                text = order.items.joinToString(", ") { "${it.productName} × ${it.quantity}" },
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.padding(top = 4.dp)
                            )
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState())
                                    .padding(top = 6.dp),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                OutlinedButton(
                                    onClick = { printOrderInvoice(context, shopProfile, order, thermal = false) },
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text("A4 PDF")
                                }
                                OutlinedButton(
                                    onClick = { printOrderInvoice(context, shopProfile, order, thermal = true) },
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text("80mm")
                                }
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
                                    Text("WhatsApp")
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
