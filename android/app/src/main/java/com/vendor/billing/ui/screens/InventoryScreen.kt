package com.vendor.billing.ui.screens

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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ProductCreateRequest
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ReorderItemInput
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.model.ShopCategoryConfig
import com.vendor.billing.ui.theme.LocalVendorColors
import com.vendor.billing.ui.util.formatReorderText
import com.vendor.billing.ui.util.openWhatsAppShare

@Composable
fun InventoryScreen(
    products: List<Product>,
    reorderItems: List<ReorderItem>,
    searchQuery: String,
    shopProfile: ShopProfile,
    categoryConfig: ShopCategoryConfig,
    strings: AppStrings,
    onSearchChange: (String) -> Unit,
    onAddProduct: (ProductCreateRequest) -> Unit,
    onUpdatePrice: (productId: String, newPrice: Double) -> Unit,
    onAdjustStock: (productId: String, delta: Int, type: String, note: String) -> Unit,
    onSaveReorderList: (List<ReorderItemInput>) -> Unit
) {
    val vc = LocalVendorColors.current
    val context = LocalContext.current
    var showAddDialog by remember { mutableStateOf(false) }
    var showReorderView by remember { mutableStateOf(false) }
    var lowStockOnly by remember { mutableStateOf(false) }
    var selectedCategory by remember { mutableStateOf("All") }
    var priceEditTarget by remember { mutableStateOf<Product?>(null) }
    var stockEditTarget by remember { mutableStateOf<Product?>(null) }
    var reorderQtys by remember(reorderItems) {
        mutableStateOf(reorderItems.associate { it.productId to it.orderQty.toString() })
    }
    var reorderNotes by remember(reorderItems) {
        mutableStateOf(reorderItems.associate { it.productId to it.note })
    }

    val categories = categoryConfig.productCategories
    val displayed = remember(products, lowStockOnly, selectedCategory) {
        products.filter { p ->
            (!lowStockOnly || p.isLowStock) &&
                (selectedCategory == "All" || p.category.equals(selectedCategory, ignoreCase = true))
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
                Text(strings.productsAndStock, style = MaterialTheme.typography.headlineSmall)
                Text("${displayed.size} items", style = MaterialTheme.typography.bodySmall, color = vc.mutedText)
            }
            Button(
                onClick = { showAddDialog = true },
                shape = RoundedCornerShape(12.dp)
            ) {
                Text(strings.addItem)
            }
        }

        Spacer(modifier = Modifier.height(10.dp))
        OutlinedTextField(
            value = searchQuery,
            onValueChange = onSearchChange,
            placeholder = { Text(strings.searchProducts) },
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(modifier = Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(
                selected = !showReorderView,
                onClick = { showReorderView = false },
                label = { Text(strings.tabStock) }
            )
            FilterChip(
                selected = showReorderView,
                onClick = { showReorderView = true },
                label = { Text("Order List (${reorderItems.size})") }
            )
        }

        if (showReorderView) {
            Spacer(modifier = Modifier.height(8.dp))
            val currentReorderModels = reorderItems.map { item ->
                val qty = (reorderQtys[item.productId]?.toIntOrNull() ?: item.orderQty).coerceAtLeast(1)
                val note = reorderNotes[item.productId] ?: item.note
                item.copy(orderQty = qty, note = note)
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Button(
                    onClick = {
                        onSaveReorderList(
                            currentReorderModels.map {
                                ReorderItemInput(
                                    productId = it.productId,
                                    sku = it.sku,
                                    productName = it.productName,
                                    currentStock = it.currentStock,
                                    orderQty = it.orderQty,
                                    unit = it.unit,
                                    note = it.note
                                )
                            }
                        )
                    },
                    enabled = currentReorderModels.isNotEmpty(),
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(10.dp)
                ) { Text("Save List") }
                OutlinedButton(
                    onClick = {
                        openWhatsAppShare(context, "", formatReorderText(shopProfile, currentReorderModels))
                    },
                    enabled = currentReorderModels.isNotEmpty(),
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(10.dp)
                ) { Text("Share WhatsApp") }
            }
            Spacer(modifier = Modifier.height(8.dp))
            if (currentReorderModels.isEmpty()) {
                Text(
                    "All stock levels are healthy. Low-stock items will appear here automatically.",
                    color = vc.mutedText,
                    style = MaterialTheme.typography.bodyMedium
                )
            } else {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(currentReorderModels, key = { it.productId }) { item ->
                        Card(
                            modifier = Modifier.fillMaxWidth(),
                            colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(item.productName, fontWeight = FontWeight.Bold)
                                        Text(
                                            "Stock: ${item.currentStock} ${item.unit} • Min: ${item.lowStockThreshold}",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = vc.danger
                                        )
                                    }
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    OutlinedTextField(
                                        value = reorderQtys[item.productId] ?: item.orderQty.toString(),
                                        onValueChange = { v -> reorderQtys = reorderQtys + (item.productId to v) },
                                        label = { Text("Order Qty (${item.unit})") },
                                        singleLine = true,
                                        modifier = Modifier.weight(0.9f)
                                    )
                                    OutlinedTextField(
                                        value = reorderNotes[item.productId] ?: item.note,
                                        onValueChange = { v -> reorderNotes = reorderNotes + (item.productId to v) },
                                        label = { Text("Supplier / Note") },
                                        singleLine = true,
                                        modifier = Modifier.weight(1.3f)
                                    )
                                }
                            }
                        }
                    }
                }
            }
        } else {
        Spacer(modifier = Modifier.height(8.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(categories) { cat ->
                FilterChip(
                    selected = selectedCategory == cat && !lowStockOnly,
                    onClick = {
                        selectedCategory = cat
                        lowStockOnly = false
                    },
                    label = { Text(if (cat == "All") "${strings.allLabel} (${products.size})" else cat) }
                )
            }
            item {
                FilterChip(
                    selected = lowStockOnly,
                    onClick = { lowStockOnly = !lowStockOnly },
                    label = { Text("${strings.lowStockLabel} (${products.count { it.isLowStock }})") }
                )
            }
        }

        Spacer(modifier = Modifier.height(8.dp))
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(displayed, key = { it.id }) { product ->
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.Top
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(product.name, style = MaterialTheme.typography.titleMedium)
                                val metaParts = listOfNotNull(
                                    product.brand.takeIf { it.isNotBlank() },
                                    product.variant.takeIf { it.isNotBlank() },
                                    product.category,
                                    if (categoryConfig.showExpiry) {
                                        product.expiryDate?.takeIf { it.isNotBlank() }?.let { "${categoryConfig.expiryTag}: $it" }
                                    } else null
                                )
                                Text(
                                    text = metaParts.joinToString(" • "),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = vc.mutedText
                                )
                            }
                            Column(horizontalAlignment = Alignment.End) {
                                Text(
                                    text = "${product.sellingPrice} / ${product.unit}",
                                    fontWeight = FontWeight.Bold
                                )
                                TextButton(onClick = { priceEditTarget = product }) {
                                    Text(strings.editPrice, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }

                        Spacer(modifier = Modifier.height(6.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            val badgeBg = if (product.isLowStock) vc.dangerSoft else vc.successSoft
                            val badgeText = if (product.isLowStock) vc.danger else vc.success
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(8.dp))
                                    .background(badgeBg)
                                    .padding(horizontal = 10.dp, vertical = 4.dp)
                            ) {
                                Text(
                                    text = "${strings.inStockLabel}: ${product.stockQty} ${product.unit}",
                                    color = badgeText,
                                    style = MaterialTheme.typography.bodySmall,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }

                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                OutlinedButton(
                                    onClick = { onAdjustStock(product.id, -1, "DAMAGE", "Quick -1") },
                                    enabled = product.stockQty > 0,
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text("-1") }
                                OutlinedButton(
                                    onClick = { stockEditTarget = product },
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text(strings.adjustLabel) }
                                Button(
                                    onClick = { onAdjustStock(product.id, 10, "RESTOCK", "Quick +10") },
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text("+10") }
                            }
                        }
                    }
                }
            }
        }
        }
    }

    if (showAddDialog) {
        AddProductDialog(
            categoryConfig = categoryConfig,
            strings = strings,
            onDismiss = { showAddDialog = false },
            onSave = { req ->
                onAddProduct(req)
                showAddDialog = false
            }
        )
    }

    priceEditTarget?.let { target ->
        EditPriceDialog(
            product = target,
            strings = strings,
            onDismiss = { priceEditTarget = null },
            onSave = { newPrice ->
                onUpdatePrice(target.id, newPrice)
                priceEditTarget = null
            }
        )
    }

    stockEditTarget?.let { target ->
        AdjustStockDialog(
            product = target,
            strings = strings,
            onDismiss = { stockEditTarget = null },
            onSave = { delta, type, note ->
                onAdjustStock(target.id, delta, type, note)
                stockEditTarget = null
            }
        )
    }
}

@Composable
private fun EditPriceDialog(
    product: Product,
    strings: AppStrings,
    onDismiss: () -> Unit,
    onSave: (Double) -> Unit
) {
    var price by remember { mutableStateOf(product.sellingPrice.toString()) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("${strings.editPrice}: ${product.name}") },
        text = {
            OutlinedTextField(
                value = price,
                onValueChange = { price = it },
                singleLine = true
            )
        },
        confirmButton = {
            Button(onClick = { price.toDoubleOrNull()?.takeIf { it >= 0 }?.let(onSave) }) {
                Text(strings.updateLabel)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(strings.cancelLabel) }
        }
    )
}

@Composable
private fun AdjustStockDialog(
    product: Product,
    strings: AppStrings,
    onDismiss: () -> Unit,
    onSave: (delta: Int, type: String, note: String) -> Unit
) {
    val vc = LocalVendorColors.current
    var qtyText by remember { mutableStateOf("10") }
    var isAdd by remember { mutableStateOf(true) }
    var note by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("${strings.adjustLabel}: ${product.name}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("${strings.inStockLabel}: ${product.stockQty} ${product.unit}", color = vc.mutedText)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = isAdd, onClick = { isAdd = true }, label = { Text("+ Add") })
                    FilterChip(selected = !isAdd, onClick = { isAdd = false }, label = { Text("- Reduce") })
                }
                OutlinedTextField(value = qtyText, onValueChange = { qtyText = it }, label = { Text("Qty") }, singleLine = true)
                OutlinedTextField(value = note, onValueChange = { note = it }, label = { Text("Note") }, singleLine = true)
            }
        },
        confirmButton = {
            Button(onClick = {
                val qty = qtyText.toIntOrNull()?.takeIf { it > 0 } ?: return@Button
                onSave(if (isAdd) qty else -qty, if (isAdd) "RESTOCK" else "DAMAGE", note)
            }) { Text(strings.saveLabel) }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(strings.cancelLabel) }
        }
    )
}

@Composable
private fun AddProductDialog(
    categoryConfig: ShopCategoryConfig,
    strings: AppStrings,
    onDismiss: () -> Unit,
    onSave: (ProductCreateRequest) -> Unit
) {
    val defaultCats = categoryConfig.productCategories.filter { it != "All" }
    var sku by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    var brand by remember { mutableStateOf("") }
    var variant by remember { mutableStateOf("") }
    var category by remember { mutableStateOf(defaultCats.firstOrNull() ?: "General") }
    var unit by remember { mutableStateOf(categoryConfig.defaultUnit) }
    var expiryDate by remember { mutableStateOf("") }
    var costPrice by remember { mutableStateOf("") }
    var sellingPrice by remember { mutableStateOf("") }
    var stockQty by remember { mutableStateOf("10") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(strings.addItem) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Product Name") })
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = brand, onValueChange = { brand = it }, label = { Text(categoryConfig.brandLabel) }, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = variant, onValueChange = { variant = it }, label = { Text(categoryConfig.variantLabel) }, modifier = Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = sku, onValueChange = { sku = it }, label = { Text("SKU") }, modifier = Modifier.weight(1f))
                    if (categoryConfig.showExpiry) {
                        OutlinedTextField(value = expiryDate, onValueChange = { expiryDate = it }, label = { Text(categoryConfig.expiryLabel) }, modifier = Modifier.weight(1f))
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = category, onValueChange = { category = it }, label = { Text("Category") }, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = unit, onValueChange = { unit = it }, label = { Text("Unit") }, modifier = Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = costPrice, onValueChange = { costPrice = it }, label = { Text("Cost") }, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = sellingPrice, onValueChange = { sellingPrice = it }, label = { Text("Price") }, modifier = Modifier.weight(1f))
                }
                OutlinedTextField(value = stockQty, onValueChange = { stockQty = it }, label = { Text("Opening Stock") })
            }
        },
        confirmButton = {
            Button(onClick = {
                if (sku.isNotBlank() && name.isNotBlank()) {
                    onSave(
                        ProductCreateRequest(
                            sku = sku.trim(),
                            name = name.trim(),
                            brand = brand.trim(),
                            variant = variant.trim(),
                            category = category.trim().ifBlank { defaultCats.firstOrNull() ?: "General" },
                            unit = unit.trim().ifBlank { categoryConfig.defaultUnit },
                            expiryDate = if (categoryConfig.showExpiry) expiryDate.trim().ifBlank { null } else null,
                            costPrice = costPrice.toDoubleOrNull() ?: 0.0,
                            sellingPrice = sellingPrice.toDoubleOrNull() ?: 0.0,
                            stockQty = stockQty.toIntOrNull() ?: 0
                        )
                    )
                }
            }) { Text(strings.saveLabel) }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(strings.cancelLabel) }
        }
    )
}
