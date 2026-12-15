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
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.data.model.StockMovement
import com.vendor.billing.ui.components.ShopThemedLoader
import com.vendor.billing.ui.i18n.AppStrings
import com.vendor.billing.ui.theme.LocalVendorColors
import java.util.Locale

@Composable
fun AnalyticsScreen(
    dashboard: AnalyticsDashboard?,
    stockMovements: List<StockMovement>,
    strings: AppStrings,
    shopType: String? = null,
    shopName: String? = null
) {
    val vc = LocalVendorColors.current

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Text(strings.reportsAndDemand, style = MaterialTheme.typography.headlineSmall)
        }

        if (dashboard == null) {
            item {
                ShopThemedLoader(
                    shopType = shopType,
                    headline = "Preparing ${shopName ?: "shop"} insights",
                    subtitle = "Ranking top-selling items & 7-day demand"
                )
            }
            return@LazyColumn
        }

        val maxSold = (dashboard.topDemandingProducts.maxOfOrNull { it.unitsSold } ?: 1).coerceAtLeast(1)

        item {
            Text(strings.mostDemanding, style = MaterialTheme.typography.titleMedium)
        }

        items(dashboard.topDemandingProducts, key = { it.productId }) { item ->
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
                        Text(item.productName, fontWeight = FontWeight.SemiBold)
                        Text(
                            text = String.format(Locale.US, "%.0f", item.revenueGenerated),
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary
                        )
                    }
                    Text(
                        text = "${item.unitsSold} sold (${item.ordersCount} bills) • ${strings.inStockLabel}: ${item.currentStock}",
                        style = MaterialTheme.typography.bodySmall,
                        color = vc.mutedText
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    LinearProgressIndicator(
                        progress = { item.unitsSold.toFloat() / maxSold.toFloat() },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(8.dp)
                            .clip(RoundedCornerShape(6.dp))
                    )
                }
            }
        }

        item {
            Spacer(modifier = Modifier.height(4.dp))
            Text(strings.sevenDaySales, style = MaterialTheme.typography.titleMedium)
        }

        val maxRev = (dashboard.revenueTrend.maxOfOrNull { it.revenue } ?: 1.0).coerceAtLeast(1.0)
        items(dashboard.revenueTrend, key = { it.date }) { point ->
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                shape = RoundedCornerShape(14.dp)
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text("${point.date} (${point.ordersCount})", style = MaterialTheme.typography.bodyMedium)
                        Text(
                            text = String.format(Locale.US, "%.0f", point.revenue),
                            fontWeight = FontWeight.Bold,
                            color = vc.accentBlue
                        )
                    }
                    Spacer(modifier = Modifier.height(6.dp))
                    LinearProgressIndicator(
                        progress = { (point.revenue / maxRev).toFloat() },
                        color = vc.accentBlue,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(6.dp)
                            .clip(RoundedCornerShape(6.dp))
                    )
                }
            }
        }

        item {
            Spacer(modifier = Modifier.height(4.dp))
            Text(strings.recentStockHistory, style = MaterialTheme.typography.titleMedium)
        }

        items(stockMovements.take(20), key = { it.id }) { m ->
            val sign = if (m.changeQty > 0) "+" else ""
            val qtyColor = if (m.changeQty > 0) vc.success else vc.danger
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                shape = RoundedCornerShape(14.dp)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(12.dp),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("${m.productName} (${m.movementType})", fontWeight = FontWeight.SemiBold)
                        Text(m.note.ifBlank { m.sku }, style = MaterialTheme.typography.bodySmall, color = vc.mutedText)
                    }
                    Text(
                        text = "$sign${m.changeQty} (${m.previousStock}->${m.newStock})",
                        color = qtyColor,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }
    }
}
