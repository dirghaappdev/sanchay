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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddShoppingCart
import androidx.compose.material.icons.filled.Inventory
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.theme.LocalVendorColors
import java.util.Locale

@Composable
fun DashboardScreen(
    dashboard: AnalyticsDashboard?,
    strings: AppStrings,
    onQuickNewBill: () -> Unit,
    onQuickManageStock: () -> Unit,
    onQuickRestock: (productId: String) -> Unit
) {
    val vc = LocalVendorColors.current

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Button(
                    onClick = onQuickNewBill,
                    modifier = Modifier
                        .weight(1f)
                        .height(50.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Icon(Icons.Default.AddShoppingCart, contentDescription = null)
                    Spacer(modifier = Modifier.padding(horizontal = 4.dp))
                    Text(strings.newBill, fontWeight = FontWeight.SemiBold)
                }
                OutlinedButton(
                    onClick = onQuickManageStock,
                    modifier = Modifier
                        .weight(1f)
                        .height(50.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Icon(Icons.Default.Inventory, contentDescription = null)
                    Spacer(modifier = Modifier.padding(horizontal = 4.dp))
                    Text(strings.manageStock, fontWeight = FontWeight.SemiBold)
                }
            }
        }

        if (dashboard == null) {
            item {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg)
                ) {
                    Text(
                        text = strings.loadingText,
                        modifier = Modifier.padding(20.dp),
                        color = vc.mutedText
                    )
                }
            }
            return@LazyColumn
        }

        val s = dashboard.dailySummary
        item {
            // Vibrant gradient hero card for Today's Sales & Profit
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(18.dp))
                    .background(Brush.horizontalGradient(listOf(vc.heroStart, vc.heroEnd)))
                    .padding(18.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column {
                        Text(
                            text = strings.todaySales,
                            color = Color.White.copy(alpha = 0.85f),
                            style = MaterialTheme.typography.bodySmall
                        )
                        Text(
                            text = String.format(Locale.US, "%.0f", s.totalRevenue),
                            color = Color.White,
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold
                        )
                        Text(
                            text = "${s.totalOrders} bills • ${s.totalUnitsSold} items",
                            color = Color.White.copy(alpha = 0.85f),
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            text = strings.todayProfit,
                            color = Color.White.copy(alpha = 0.85f),
                            style = MaterialTheme.typography.bodySmall
                        )
                        Text(
                            text = String.format(Locale.US, "+%.0f", s.estimatedProfit),
                            color = Color(0xFF6EE7B7),
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
        }

        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                StatCard(
                    title = strings.stockAddedToday,
                    value = "+${s.stockIncreasedUnits}",
                    accentBg = vc.successSoft,
                    valueColor = vc.success,
                    cardBg = vc.cardBg,
                    modifier = Modifier.weight(1f)
                )
                StatCard(
                    title = strings.stockReducedToday,
                    value = "-${s.stockReducedUnits}",
                    accentBg = vc.dangerSoft,
                    valueColor = vc.danger,
                    cardBg = vc.cardBg,
                    modifier = Modifier.weight(1f)
                )
            }
        }

        item {
            Text(
                text = "${strings.needsRestock} (${dashboard.lowStockProducts.size})",
                style = MaterialTheme.typography.titleMedium
            )
        }

        if (dashboard.lowStockProducts.isEmpty()) {
            item {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Text(
                        text = strings.allStockHealthy,
                        modifier = Modifier.padding(16.dp),
                        color = vc.success,
                        fontWeight = FontWeight.Medium
                    )
                }
            }
        } else {
            items(dashboard.lowStockProducts, key = { it.id }) { product ->
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(product.name, fontWeight = FontWeight.SemiBold)
                            Spacer(modifier = Modifier.height(3.dp))
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .background(vc.dangerSoft)
                                    .padding(horizontal = 8.dp, vertical = 2.dp)
                            ) {
                                Text(
                                    text = "${product.stockQty} ${product.unit}",
                                    color = vc.danger,
                                    style = MaterialTheme.typography.bodySmall,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                        Button(
                            onClick = { onQuickRestock(product.id) },
                            colors = ButtonDefaults.buttonColors(containerColor = vc.success),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            Text(strings.restockTen, color = Color.White)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun StatCard(
    title: String,
    value: String,
    accentBg: Color,
    valueColor: Color,
    cardBg: Color,
    modifier: Modifier = Modifier
) {
    Card(
        modifier = modifier,
        colors = CardDefaults.cardColors(containerColor = cardBg),
        shape = RoundedCornerShape(16.dp)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .background(accentBg)
                    .padding(horizontal = 8.dp, vertical = 3.dp)
            ) {
                Text(
                    text = title,
                    color = valueColor,
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = FontWeight.SemiBold
                )
            }
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = value,
                style = MaterialTheme.typography.headlineSmall,
                color = valueColor,
                fontWeight = FontWeight.Bold
            )
        }
    }
}
