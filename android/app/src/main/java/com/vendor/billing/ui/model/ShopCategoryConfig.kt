package com.vendor.billing.ui.model

data class ShopCategoryConfig(
    val id: String,
    val label: String,
    val productCategories: List<String>,
    val brandLabel: String,
    val variantLabel: String,
    val showExpiry: Boolean,
    val expiryLabel: String,
    val expiryTag: String,
    val defaultUnit: String,
    val showGiftWrap: Boolean
)

object ShopCategoryCatalog {
    val profiles = listOf(
        ShopCategoryConfig(
            id = "cosmetic",
            label = "General, Cosmetic & Gift Shoppee",
            productCategories = listOf("All", "Cosmetics", "Gift Sets", "Skincare", "Fragrances", "Jewellery & Hair", "General"),
            brandLabel = "Brand",
            variantLabel = "Shade / Size",
            showExpiry = true,
            expiryLabel = "Expiry (YYYY-MM)",
            expiryTag = "Exp",
            defaultUnit = "pcs",
            showGiftWrap = true
        ),
        ShopCategoryConfig(
            id = "kirana",
            label = "General / Kirana & Grocery Store",
            productCategories = listOf("All", "Grains & Pulses", "Oil & Ghee", "Snacks & Drinks", "Dairy", "Personal Care", "Household"),
            brandLabel = "Brand",
            variantLabel = "Pack Weight / Size",
            showExpiry = true,
            expiryLabel = "Best Before (YYYY-MM)",
            expiryTag = "Best Before",
            defaultUnit = "pack",
            showGiftWrap = false
        ),
        ShopCategoryConfig(
            id = "pharmacy",
            label = "Pharmacy / Medical Store",
            productCategories = listOf("All", "Tablets & Capsules", "Syrups", "Ointments", "Baby Care", "Supplements", "Surgicals"),
            brandLabel = "Company / Brand",
            variantLabel = "Dosage / Composition",
            showExpiry = true,
            expiryLabel = "Expiry Date (YYYY-MM)",
            expiryTag = "Exp",
            defaultUnit = "strip",
            showGiftWrap = false
        ),
        ShopCategoryConfig(
            id = "electronics",
            label = "Electronics & Mobile Shop",
            productCategories = listOf("All", "Mobiles", "Chargers & Cables", "Audio & Earbuds", "Covers & Guards", "Smart Gadgets", "Accessories"),
            brandLabel = "Brand",
            variantLabel = "Model / Color / Spec",
            showExpiry = true,
            expiryLabel = "Warranty (e.g. 1 Yr)",
            expiryTag = "Warranty",
            defaultUnit = "pcs",
            showGiftWrap = false
        ),
        ShopCategoryConfig(
            id = "clothing",
            label = "Clothing & Fashion Boutique",
            productCategories = listOf("All", "Men's Wear", "Women's Wear", "Kids Wear", "Ethnic & Sarees", "Footwear", "Accessories"),
            brandLabel = "Brand",
            variantLabel = "Size & Color",
            showExpiry = false,
            expiryLabel = "",
            expiryTag = "",
            defaultUnit = "pcs",
            showGiftWrap = true
        ),
        ShopCategoryConfig(
            id = "stationery",
            label = "Stationery & Book Store",
            productCategories = listOf("All", "Notebooks", "Pens & Markers", "Art & Craft", "Office Supplies", "School Bags", "Books"),
            brandLabel = "Brand / Publisher",
            variantLabel = "Type / Size",
            showExpiry = false,
            expiryLabel = "",
            expiryTag = "",
            defaultUnit = "pcs",
            showGiftWrap = false
        )
    )

    fun forShopType(shopType: String?): ShopCategoryConfig {
        val st = (shopType ?: "").lowercase()
        return when {
            st.contains("kirana") || st.contains("grocery") || st.contains("provision") -> profiles[1]
            st.contains("pharma") || st.contains("medical") || st.contains("chemist") -> profiles[2]
            st.contains("electronic") || st.contains("mobile") || st.contains("gadget") -> profiles[3]
            st.contains("cloth") || st.contains("fashion") || st.contains("boutique") || st.contains("garment") -> profiles[4]
            st.contains("stationery") || st.contains("book") -> profiles[5]
            else -> profiles[0]
        }
    }
}
