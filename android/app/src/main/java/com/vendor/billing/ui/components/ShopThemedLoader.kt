package com.vendor.billing.ui.components

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Bookmark
import androidx.compose.material.icons.rounded.Brush
import androidx.compose.material.icons.rounded.CardGiftcard
import androidx.compose.material.icons.rounded.Checkroom
import androidx.compose.material.icons.rounded.Diamond
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.Headphones
import androidx.compose.material.icons.rounded.Healing
import androidx.compose.material.icons.rounded.Inventory2
import androidx.compose.material.icons.rounded.LocalCafe
import androidx.compose.material.icons.rounded.MedicalServices
import androidx.compose.material.icons.rounded.Medication
import androidx.compose.material.icons.rounded.MenuBook
import androidx.compose.material.icons.rounded.PhoneAndroid
import androidx.compose.material.icons.rounded.ShoppingBag
import androidx.compose.material.icons.rounded.ShoppingBasket
import androidx.compose.material.icons.rounded.Spa
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material.icons.rounded.Watch
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.vendor.billing.ui.theme.LocalVendorColors

private data class ShopTileSpec(
    val label: String,
    val icon: ImageVector,
    val tint: Color,
    val bgStart: Color,
    val bgEnd: Color
)

private fun shopTilesFor(shopType: String?): List<ShopTileSpec> {
    val st = (shopType ?: "").lowercase()
    return when {
        st.contains("kirana") || st.contains("grocery") || st.contains("provision") -> listOf(
            ShopTileSpec("Grains", Icons.Rounded.Inventory2, Color(0xFFB45309), Color(0xFFFEF3C7), Color(0xFFFDE68A)),
            ShopTileSpec("Grocery", Icons.Rounded.ShoppingBasket, Color(0xFF047857), Color(0xFFD1FAE5), Color(0xFFA7F3D0)),
            ShopTileSpec("Dairy", Icons.Rounded.LocalCafe, Color(0xFF0369A1), Color(0xFFE0F2FE), Color(0xFFBAE6FD)),
            ShopTileSpec("Dukaan", Icons.Rounded.Storefront, Color(0xFF15803D), Color(0xFFDCFCE7), Color(0xFFBBF7D0))
        )
        st.contains("pharma") || st.contains("medical") || st.contains("chemist") -> listOf(
            ShopTileSpec("Tablets", Icons.Rounded.Medication, Color(0xFF0F766E), Color(0xFFCCFBF1), Color(0xFF99F6E4)),
            ShopTileSpec("First Aid", Icons.Rounded.MedicalServices, Color(0xFFBE123C), Color(0xFFFFE4E6), Color(0xFFFECDD3)),
            ShopTileSpec("Care", Icons.Rounded.Healing, Color(0xFF0369A1), Color(0xFFE0F2FE), Color(0xFFBAE6FD)),
            ShopTileSpec("Wellness", Icons.Rounded.Favorite, Color(0xFF047857), Color(0xFFD1FAE5), Color(0xFFA7F3D0))
        )
        st.contains("electronic") || st.contains("mobile") || st.contains("gadget") -> listOf(
            ShopTileSpec("Mobiles", Icons.Rounded.PhoneAndroid, Color(0xFF4338CA), Color(0xFFE0E7FF), Color(0xFFC7D2FE)),
            ShopTileSpec("Audio", Icons.Rounded.Headphones, Color(0xFF0E7490), Color(0xFFCFFAFE), Color(0xFFA5F3FC)),
            ShopTileSpec("Chargers", Icons.Rounded.Bolt, Color(0xFFB45309), Color(0xFFFEF3C7), Color(0xFFFDE68A)),
            ShopTileSpec("Watches", Icons.Rounded.Watch, Color(0xFF6D28D9), Color(0xFFEDE9FE), Color(0xFFDDD6FE))
        )
        st.contains("cloth") || st.contains("fashion") || st.contains("boutique") || st.contains("garment") -> listOf(
            ShopTileSpec("Apparel", Icons.Rounded.Checkroom, Color(0xFFBE185D), Color(0xFFFCE7F3), Color(0xFFFBCFE8)),
            ShopTileSpec("Boutique", Icons.Rounded.ShoppingBag, Color(0xFF6D28D9), Color(0xFFEDE9FE), Color(0xFFDDD6FE)),
            ShopTileSpec("Jewels", Icons.Rounded.Diamond, Color(0xFFB45309), Color(0xFFFEF3C7), Color(0xFFFDE68A)),
            ShopTileSpec("Gifts", Icons.Rounded.CardGiftcard, Color(0xFFE11D48), Color(0xFFFFE4E6), Color(0xFFFECDD3))
        )
        st.contains("stationery") || st.contains("book") -> listOf(
            ShopTileSpec("Books", Icons.Rounded.MenuBook, Color(0xFF0F766E), Color(0xFFCCFBF1), Color(0xFF99F6E4)),
            ShopTileSpec("Pens", Icons.Rounded.Edit, Color(0xFF4338CA), Color(0xFFE0E7FF), Color(0xFFC7D2FE)),
            ShopTileSpec("Art", Icons.Rounded.Brush, Color(0xFFBE185D), Color(0xFFFCE7F3), Color(0xFFFBCFE8)),
            ShopTileSpec("Office", Icons.Rounded.Bookmark, Color(0xFFB45309), Color(0xFFFEF3C7), Color(0xFFFDE68A))
        )
        else -> listOf(
            ShopTileSpec("Beauty", Icons.Rounded.Spa, Color(0xFFBE185D), Color(0xFFFCE7F3), Color(0xFFFBCFE8)),
            ShopTileSpec("Gifts", Icons.Rounded.CardGiftcard, Color(0xFFB45309), Color(0xFFFEF3C7), Color(0xFFFDE68A)),
            ShopTileSpec("Glow", Icons.Rounded.AutoAwesome, Color(0xFF6D28D9), Color(0xFFEDE9FE), Color(0xFFDDD6FE)),
            ShopTileSpec("Shopping", Icons.Rounded.ShoppingBag, Color(0xFFE11D48), Color(0xFFFFE4E6), Color(0xFFFECDD3))
        )
    }
}

@Composable
fun ShopThemedLoader(
    shopType: String?,
    headline: String,
    subtitle: String,
    modifier: Modifier = Modifier
) {
    val vc = LocalVendorColors.current
    val tiles = shopTilesFor(shopType)
    val transition = rememberInfiniteTransition(label = "shopLoader")
    val slideShift by transition.animateFloat(
        initialValue = -14f,
        targetValue = 14f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1500, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse
        ),
        label = "slideShift"
    )

    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = vc.cardBg),
        shape = RoundedCornerShape(22.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(18.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .offset(x = slideShift.dp),
                horizontalArrangement = Arrangement.SpaceEvenly
            ) {
                tiles.forEachIndexed { idx, tile ->
                    val bobY by transition.animateFloat(
                        initialValue = 0f,
                        targetValue = -6f,
                        animationSpec = infiniteRepeatable(
                            animation = tween(
                                durationMillis = 700,
                                delayMillis = idx * 140,
                                easing = FastOutSlowInEasing
                            ),
                            repeatMode = RepeatMode.Reverse
                        ),
                        label = "tileBob$idx"
                    )
                    Column(
                        modifier = Modifier
                            .offset(y = bobY.dp)
                            .width(68.dp)
                            .clip(RoundedCornerShape(16.dp))
                            .background(Brush.linearGradient(listOf(tile.bgStart, tile.bgEnd)))
                            .padding(vertical = 10.dp, horizontal = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Icon(
                            imageVector = tile.icon,
                            contentDescription = tile.label,
                            tint = tile.tint,
                            modifier = Modifier.size(24.dp)
                        )
                        Text(
                            text = tile.label,
                            color = tile.tint,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                repeat(3) { dotIdx ->
                    val dotOffset by transition.animateFloat(
                        initialValue = 0f,
                        targetValue = -5f,
                        animationSpec = infiniteRepeatable(
                            animation = tween(
                                durationMillis = 480,
                                delayMillis = dotIdx * 130,
                                easing = FastOutSlowInEasing
                            ),
                            repeatMode = RepeatMode.Reverse
                        ),
                        label = "dot$dotIdx"
                    )
                    Box(
                        modifier = Modifier
                            .offset(y = dotOffset.dp)
                            .size(8.dp)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.primary)
                    )
                }
            }

            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    text = headline,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    textAlign = TextAlign.Center
                )
                Spacer(modifier = Modifier.height(2.dp))
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = vc.mutedText,
                    textAlign = TextAlign.Center
                )
            }
        }
    }
}
