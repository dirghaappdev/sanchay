package com.vendor.billing.ui.screens

import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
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
import com.vendor.billing.data.model.Campaign
import com.vendor.billing.data.model.CustomerInsights
import com.vendor.billing.data.model.CustomerSummary
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.theme.LocalVendorColors
import com.vendor.billing.ui.util.openSmsApp
import com.vendor.billing.ui.util.openWhatsAppShare
import java.util.Locale

@Composable
fun CustomersScreen(
    customers: List<CustomerSummary>,
    selectedInsights: CustomerInsights?,
    campaigns: List<Campaign>,
    shopProfile: ShopProfile,
    strings: AppStrings,
    onAddCustomer: (name: String, phone: String, notes: String) -> Unit,
    onOpenInsights: (customerId: String) -> Unit,
    onCloseInsights: () -> Unit,
    onRecordKhata: (customerId: String, amount: Double, entryType: String, paymentMode: String, note: String) -> Unit,
    onCreateOffer: (title: String, message: String, promoCode: String) -> Unit
) {
    val vc = LocalVendorColors.current
    val context = LocalContext.current
    val cur = shopProfile.currencySymbol.ifBlank { "₹" }
    var showOffersTab by remember { mutableStateOf(false) }
    var khataOnly by remember { mutableStateOf(false) }
    var search by remember { mutableStateOf("") }
    var showAddDialog by remember { mutableStateOf(false) }

    var offerTitle by remember { mutableStateOf("") }
    var offerMessage by remember { mutableStateOf("") }
    var offerPromo by remember { mutableStateOf("") }

    val filtered = remember(customers, search, khataOnly) {
        val q = search.trim()
        customers.filter {
            (!khataOnly || it.khataBalance > 0) &&
                (q.isEmpty() || it.name.contains(q, ignoreCase = true) || it.phone.contains(q, ignoreCase = true))
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text(strings.tabCustomers, style = MaterialTheme.typography.headlineSmall)
                Text("${customers.size} customers saved", style = MaterialTheme.typography.bodySmall, color = vc.mutedText)
            }
            if (!showOffersTab) {
                Button(onClick = { showAddDialog = true }, shape = RoundedCornerShape(12.dp)) {
                    Text("+ Customer")
                }
            }
        }

        Spacer(modifier = Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(
                selected = !showOffersTab,
                onClick = { showOffersTab = false },
                label = { Text("Customers (${customers.size})") }
            )
            FilterChip(
                selected = showOffersTab,
                onClick = { showOffersTab = true },
                label = { Text("Offers & Notify (${campaigns.size})") }
            )
        }

        Spacer(modifier = Modifier.height(10.dp))
        if (!showOffersTab) {
            val totalKhata = customers.sumOf { it.khataBalance.coerceAtLeast(0.0) }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Total Khata Due: $cur${String.format(Locale.US, "%.0f", totalKhata)}",
                    fontWeight = FontWeight.Bold,
                    color = if (totalKhata > 0) vc.danger else vc.success
                )
                FilterChip(
                    selected = khataOnly,
                    onClick = { khataOnly = !khataOnly },
                    label = { Text("Khata Due Only") }
                )
            }
            Spacer(modifier = Modifier.height(6.dp))
            OutlinedTextField(
                value = search,
                onValueChange = { search = it },
                placeholder = { Text("Search name or phone...") },
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth()
            )
            Spacer(modifier = Modifier.height(10.dp))
            LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(filtered, key = { it.id }) { cust ->
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenInsights(cust.id) },
                        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text(cust.name, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                                if (cust.khataBalance > 0) {
                                    Text(
                                        text = "Due: $cur${String.format(Locale.US, "%.0f", cust.khataBalance)}",
                                        fontWeight = FontWeight.Bold,
                                        color = vc.danger
                                    )
                                } else {
                                    Text(
                                        text = "$cur${String.format(Locale.US, "%.0f", cust.thisMonthSpent)} this mo",
                                        fontWeight = FontWeight.Bold,
                                        color = vc.success
                                    )
                                }
                            }
                            Text(
                                text = "${cust.phone.ifBlank { "No phone" }} • ${cust.totalOrders} orders • Total $cur${String.format(Locale.US, "%.0f", cust.totalSpent)}",
                                style = MaterialTheme.typography.bodySmall,
                                color = vc.mutedText
                            )
                            Text(
                                text = "Tap for Khata ledger, regular items & monthly spend",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.padding(top = 4.dp)
                            )
                        }
                    }
                }
            }
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                item {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text("Create Sale / Offer Notification", fontWeight = FontWeight.Bold)
                            OutlinedTextField(
                                value = offerTitle,
                                onValueChange = { offerTitle = it },
                                label = { Text("Offer Title") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = offerMessage,
                                onValueChange = { offerMessage = it },
                                label = { Text("Offer Message") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = offerPromo,
                                onValueChange = { offerPromo = it },
                                label = { Text("Promo Code (Optional)") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Button(
                                onClick = {
                                    if (offerTitle.isNotBlank() && offerMessage.isNotBlank()) {
                                        onCreateOffer(offerTitle.trim(), offerMessage.trim(), offerPromo.trim())
                                        offerTitle = ""
                                        offerMessage = ""
                                        offerPromo = ""
                                    }
                                },
                                enabled = offerTitle.isNotBlank() && offerMessage.isNotBlank(),
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(10.dp)
                            ) { Text("Save Campaign & Prepare Recipients") }
                        }
                    }
                }
                items(campaigns, key = { it.id }) { camp ->
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                        shape = RoundedCornerShape(14.dp)
                    ) {
                        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(camp.title, fontWeight = FontWeight.Bold)
                            Text(camp.message, style = MaterialTheme.typography.bodySmall)
                            if (camp.promoCode.isNotBlank()) {
                                Text("Code: ${camp.promoCode}", fontWeight = FontWeight.SemiBold, color = vc.success)
                            }
                            Text(
                                "${camp.recipientsCount} reachable customer(s) with phone",
                                style = MaterialTheme.typography.bodySmall,
                                color = vc.mutedText
                            )
                            if (camp.recipients.isNotEmpty()) {
                                Button(
                                    onClick = {
                                        val promoLine = if (camp.promoCode.isNotBlank()) " | Code: ${camp.promoCode}" else ""
                                        val smsText = "${camp.title} - ${shopProfile.shopName}: ${camp.message}$promoLine"
                                        openSmsApp(context, camp.recipients.map { it.phone }, smsText)
                                    },
                                    modifier = Modifier.fillMaxWidth(),
                                    shape = RoundedCornerShape(10.dp)
                                ) {
                                    Text("Open Bulk SMS (${camp.recipientsCount} Customers)")
                                }
                            }
                            camp.recipients.forEach { rec ->
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text("${rec.name} (${rec.phone})", style = MaterialTheme.typography.bodySmall)
                                    OutlinedButton(
                                        onClick = {
                                            val promoLine = if (camp.promoCode.isNotBlank()) "\nUse code: *${camp.promoCode}*" else ""
                                            val msg = "Hi ${rec.name},\n*${camp.title}* at *${shopProfile.shopName}*!\n${camp.message}$promoLine"
                                            openWhatsAppShare(context, rec.phone, msg)
                                        },
                                        shape = RoundedCornerShape(8.dp)
                                    ) { Text("WhatsApp") }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showAddDialog) {
        var name by remember { mutableStateOf("") }
        var phone by remember { mutableStateOf("") }
        var notes by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showAddDialog = false },
            title = { Text("Save Customer") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Customer Name") }, singleLine = true)
                    OutlinedTextField(
                        value = phone,
                        onValueChange = { next -> phone = next.filter(Char::isDigit).take(10) },
                        label = { Text("10-Digit Phone") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                        singleLine = true
                    )
                    OutlinedTextField(value = notes, onValueChange = { notes = it }, label = { Text("Notes (Optional)") }, singleLine = true)
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (name.isNotBlank()) {
                            onAddCustomer(name.trim(), phone.trim(), notes.trim())
                            showAddDialog = false
                        }
                    },
                    enabled = name.isNotBlank()
                ) { Text("Save") }
            },
            dismissButton = {
                TextButton(onClick = { showAddDialog = false }) { Text("Cancel") }
            }
        )
    }

    selectedInsights?.let { insights ->
        var khataAmount by remember(insights.customer.id) { mutableStateOf("") }
        var khataMode by remember(insights.customer.id) { mutableStateOf("PAYMENT") }
        var khataPayMode by remember(insights.customer.id) { mutableStateOf("CASH") }
        var khataNote by remember(insights.customer.id) { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = onCloseInsights,
            title = { Text(insights.customer.name) },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text(
                        text = if (insights.khataBalance > 0) {
                            "Khata Due: $cur${String.format(Locale.US, "%.0f", insights.khataBalance)}"
                        } else {
                            "Khata Settled ($cur 0)"
                        },
                        fontWeight = FontWeight.Bold,
                        color = if (insights.khataBalance > 0) vc.danger else vc.success
                    )
                    if (insights.khataBalance > 0 && insights.customer.phone.isNotBlank()) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            val remMsg = "Hi ${insights.customer.name}, gentle reminder from ${shopProfile.shopName}: pending Khata balance is $cur${String.format(Locale.US, "%.2f", insights.khataBalance)}. Thank you!"
                            OutlinedButton(onClick = { openWhatsAppShare(context, insights.customer.phone, remMsg) }) {
                                Text("WhatsApp Remind")
                            }
                            OutlinedButton(onClick = { openSmsApp(context, listOf(insights.customer.phone), remMsg) }) {
                                Text("SMS Remind")
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        FilterChip(selected = khataMode == "PAYMENT", onClick = { khataMode = "PAYMENT" }, label = { Text("Got Payment") })
                        FilterChip(selected = khataMode == "MANUAL_UDHAR", onClick = { khataMode = "MANUAL_UDHAR" }, label = { Text("Add Udhar") })
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            value = khataAmount,
                            onValueChange = { khataAmount = it },
                            label = { Text("Amount") },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = khataNote,
                            onValueChange = { khataNote = it },
                            label = { Text("Note") },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                    }
                    Button(
                        onClick = {
                            val amt = khataAmount.toDoubleOrNull() ?: 0.0
                            if (amt > 0) {
                                onRecordKhata(insights.customer.id, amt, khataMode, khataPayMode, khataNote)
                                khataAmount = ""
                                khataNote = ""
                            }
                        },
                        enabled = (khataAmount.toDoubleOrNull() ?: 0.0) > 0,
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("Save Khata Entry") }

                    if (insights.khataHistory.isNotEmpty()) {
                        Text("Recent Khata Entries", fontWeight = FontWeight.Bold)
                        insights.khataHistory.take(5).forEach { tx ->
                            val invTag = if (tx.invoiceNumber.isNotBlank()) "[${tx.invoiceNumber}] " else ""
                            Text(
                                "• $invTag${tx.note.ifBlank { tx.entryType }}: ${if (tx.signedDelta > 0) "+" else "-"}$cur${String.format(Locale.US, "%.0f", tx.amount)}",
                                style = MaterialTheme.typography.bodySmall,
                                color = if (tx.signedDelta > 0) vc.danger else vc.success
                            )
                        }
                    }

                    Text(
                        "Total Spend: $cur${String.format(Locale.US, "%.0f", insights.customer.totalSpent)} (${insights.customer.totalOrders} orders)",
                        fontWeight = FontWeight.SemiBold
                    )
                    Text("Recurring Products", fontWeight = FontWeight.Bold)
                    if (insights.recurringProducts.isEmpty()) {
                        Text("No orders yet.", color = vc.mutedText, style = MaterialTheme.typography.bodySmall)
                    } else {
                        insights.recurringProducts.take(5).forEach { rp ->
                            Text(
                                "• ${rp.productName}: ${rp.totalUnits} units (${rp.timesOrdered}x)",
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                    }
                    Text("Monthly Buying", fontWeight = FontWeight.Bold)
                    if (insights.monthlyBuying.isEmpty()) {
                        Text("No monthly data yet.", color = vc.mutedText, style = MaterialTheme.typography.bodySmall)
                    } else {
                        insights.monthlyBuying.take(6).forEach { m ->
                            Text(
                                "• ${m.month}: $cur${String.format(Locale.US, "%.0f", m.totalSpent)} (${m.ordersCount} orders)",
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = onCloseInsights) { Text("Close") }
            }
        )
    }
}
