package com.vendor.billing.data.model

import com.google.gson.annotations.SerializedName

data class SignupRequest(
    @SerializedName("full_name") val fullName: String,
    val identifier: String,
    val password: String
)

data class LoginRequest(
    val identifier: String,
    val password: String
)

data class UserProfile(
    val id: String,
    @SerializedName("full_name") val fullName: String,
    val identifier: String
)

data class ShopProfile(
    val id: String,
    @SerializedName("owner_id") val ownerId: String,
    @SerializedName("shop_name") val shopName: String,
    @SerializedName("owner_name") val ownerName: String,
    @SerializedName("shop_type") val shopType: String,
    val phone: String,
    val email: String,
    val address: String,
    val city: String,
    val pincode: String,
    @SerializedName("gst_number") val gstNumber: String,
    @SerializedName("upi_id") val upiId: String,
    @SerializedName("currency_symbol") val currencySymbol: String,
    @SerializedName("default_tax_percent") val defaultTaxPercent: Double,
    @SerializedName("gift_wrap_fee") val giftWrapFee: Double,
    @SerializedName("invoice_prefix") val invoicePrefix: String,
    @SerializedName("theme_palette") val themePalette: String = "rose",
    @SerializedName("shop_logo") val shopLogo: String = ""
)

data class ShopUpsertRequest(
    @SerializedName("shop_name") val shopName: String,
    @SerializedName("owner_name") val ownerName: String = "",
    @SerializedName("shop_type") val shopType: String = "General, Cosmetic & Gift Shoppee",
    val phone: String = "",
    val email: String = "",
    val address: String = "",
    val city: String = "",
    val pincode: String = "",
    @SerializedName("gst_number") val gstNumber: String = "",
    @SerializedName("upi_id") val upiId: String = "",
    @SerializedName("currency_symbol") val currencySymbol: String = "₹",
    @SerializedName("default_tax_percent") val defaultTaxPercent: Double = 0.0,
    @SerializedName("gift_wrap_fee") val giftWrapFee: Double = 20.0,
    @SerializedName("invoice_prefix") val invoicePrefix: String = "SNC",
    @SerializedName("theme_palette") val themePalette: String = "rose",
    @SerializedName("shop_logo") val shopLogo: String = ""
)

data class AuthResponse(
    @SerializedName("access_token") val accessToken: String,
    val user: UserProfile,
    val shop: ShopProfile? = null
)

data class Product(
    val id: String,
    @SerializedName("shop_id") val shopId: String = "",
    val sku: String,
    val name: String,
    val brand: String = "",
    val variant: String = "",
    val category: String,
    val unit: String,
    @SerializedName("expiry_date") val expiryDate: String? = null,
    @SerializedName("hsn_code") val hsnCode: String = "",
    @SerializedName("gst_percent") val gstPercent: Double = 0.0,
    @SerializedName("cost_price") val costPrice: Double,
    @SerializedName("selling_price") val sellingPrice: Double,
    @SerializedName("stock_qty") val stockQty: Int,
    @SerializedName("low_stock_threshold") val lowStockThreshold: Int,
    @SerializedName("is_low_stock") val isLowStock: Boolean,
    @SerializedName("is_active") val isActive: Boolean
)

data class ProductCreateRequest(
    val sku: String,
    val name: String,
    val brand: String = "",
    val variant: String = "",
    val category: String = "Cosmetics",
    val unit: String = "pcs",
    @SerializedName("expiry_date") val expiryDate: String? = null,
    @SerializedName("hsn_code") val hsnCode: String = "",
    @SerializedName("gst_percent") val gstPercent: Double = 0.0,
    @SerializedName("cost_price") val costPrice: Double,
    @SerializedName("selling_price") val sellingPrice: Double,
    @SerializedName("stock_qty") val stockQty: Int,
    @SerializedName("low_stock_threshold") val lowStockThreshold: Int = 5
)

data class ProductUpdateRequest(
    val name: String? = null,
    val category: String? = null,
    @SerializedName("cost_price") val costPrice: Double? = null,
    @SerializedName("selling_price") val sellingPrice: Double? = null,
    @SerializedName("low_stock_threshold") val lowStockThreshold: Int? = null
)

data class StockAdjustmentRequest(
    @SerializedName("change_qty") val changeQty: Int,
    @SerializedName("movement_type") val movementType: String,
    val note: String = ""
)

data class StockMovement(
    val id: String,
    @SerializedName("product_id") val productId: String,
    @SerializedName("product_name") val productName: String,
    val sku: String,
    @SerializedName("change_qty") val changeQty: Int,
    @SerializedName("previous_stock") val previousStock: Int,
    @SerializedName("new_stock") val newStock: Int,
    @SerializedName("movement_type") val movementType: String,
    val note: String,
    @SerializedName("created_at") val createdAt: String
)

data class OrderItemRequest(
    @SerializedName("product_id") val productId: String,
    val quantity: Int
)

data class OrderCreateRequest(
    @SerializedName("customer_id") val customerId: String? = null,
    @SerializedName("customer_name") val customerName: String = "Walk-in Customer",
    @SerializedName("customer_phone") val customerPhone: String = "",
    val items: List<OrderItemRequest>,
    @SerializedName("gift_wrap_charge") val giftWrapCharge: Double = 0.0,
    @SerializedName("discount_amount") val discountAmount: Double = 0.0,
    @SerializedName("tax_percent") val taxPercent: Double? = null,
    @SerializedName("payment_mode") val paymentMode: String = "CASH",
    @SerializedName("paid_amount") val paidAmount: Double? = null
)

data class OrderItem(
    @SerializedName("product_id") val productId: String,
    val sku: String,
    @SerializedName("product_name") val productName: String,
    val quantity: Int,
    @SerializedName("unit_price") val unitPrice: Double,
    @SerializedName("line_total") val lineTotal: Double
)

data class Order(
    val id: String,
    @SerializedName("invoice_number") val invoiceNumber: String,
    @SerializedName("customer_name") val customerName: String,
    @SerializedName("customer_phone") val customerPhone: String = "",
    val items: List<OrderItem>,
    val subtotal: Double,
    @SerializedName("gift_wrap_charge") val giftWrapCharge: Double = 0.0,
    @SerializedName("discount_amount") val discountAmount: Double,
    @SerializedName("tax_amount") val taxAmount: Double,
    @SerializedName("cgst_amount") val cgstAmount: Double = 0.0,
    @SerializedName("sgst_amount") val sgstAmount: Double = 0.0,
    @SerializedName("total_amount") val totalAmount: Double,
    @SerializedName("paid_amount") val paidAmount: Double = 0.0,
    @SerializedName("due_amount") val dueAmount: Double = 0.0,
    @SerializedName("estimated_profit") val estimatedProfit: Double,
    @SerializedName("payment_mode") val paymentMode: String,
    val status: String,
    @SerializedName("created_at") val createdAt: String
)

data class DailySummary(
    val date: String,
    @SerializedName("total_orders") val totalOrders: Int,
    @SerializedName("total_revenue") val totalRevenue: Double,
    @SerializedName("estimated_profit") val estimatedProfit: Double,
    @SerializedName("total_units_sold") val totalUnitsSold: Int,
    @SerializedName("stock_increased_units") val stockIncreasedUnits: Int,
    @SerializedName("stock_reduced_units") val stockReducedUnits: Int,
    @SerializedName("low_stock_products_count") val lowStockProductsCount: Int
)

data class ProductDemand(
    @SerializedName("product_id") val productId: String,
    val sku: String,
    @SerializedName("product_name") val productName: String,
    val category: String,
    @SerializedName("units_sold") val unitsSold: Int,
    @SerializedName("revenue_generated") val revenueGenerated: Double,
    @SerializedName("orders_count") val ordersCount: Int,
    @SerializedName("current_stock") val currentStock: Int
)

data class RevenueTrendPoint(
    val date: String,
    @SerializedName("orders_count") val ordersCount: Int,
    val revenue: Double
)

data class AnalyticsDashboard(
    @SerializedName("daily_summary") val dailySummary: DailySummary,
    @SerializedName("top_demanding_products") val topDemandingProducts: List<ProductDemand>,
    @SerializedName("low_stock_products") val lowStockProducts: List<Product>,
    @SerializedName("revenue_trend") val revenueTrend: List<RevenueTrendPoint>
)

data class ReorderItem(
    @SerializedName("product_id") val productId: String,
    val sku: String,
    @SerializedName("product_name") val productName: String,
    val brand: String = "",
    @SerializedName("current_stock") val currentStock: Int,
    @SerializedName("low_stock_threshold") val lowStockThreshold: Int,
    @SerializedName("order_qty") val orderQty: Int,
    val unit: String = "pcs",
    @SerializedName("estimated_cost") val estimatedCost: Double = 0.0,
    val note: String = ""
)

data class ReorderItemInput(
    @SerializedName("product_id") val productId: String,
    val sku: String = "",
    @SerializedName("product_name") val productName: String,
    @SerializedName("current_stock") val currentStock: Int = 0,
    @SerializedName("order_qty") val orderQty: Int,
    val unit: String = "pcs",
    val note: String = ""
)

data class ReorderListSaveRequest(
    val items: List<ReorderItemInput>
)

data class CustomerCreateRequest(
    val name: String,
    val phone: String = "",
    val notes: String = ""
)

data class CustomerSummary(
    val id: String,
    val name: String,
    val phone: String,
    val notes: String,
    @SerializedName("total_orders") val totalOrders: Int,
    @SerializedName("total_spent") val totalSpent: Double,
    @SerializedName("this_month_spent") val thisMonthSpent: Double,
    @SerializedName("khata_balance") val khataBalance: Double = 0.0,
    @SerializedName("last_order_at") val lastOrderAt: String? = null
)

data class KhataEntryRequest(
    val amount: Double,
    @SerializedName("entry_type") val entryType: String = "PAYMENT",
    @SerializedName("payment_mode") val paymentMode: String = "CASH",
    val note: String = ""
)

data class KhataTransaction(
    val id: String,
    @SerializedName("customer_id") val customerId: String,
    @SerializedName("invoice_number") val invoiceNumber: String = "",
    @SerializedName("entry_type") val entryType: String,
    val amount: Double,
    @SerializedName("signed_delta") val signedDelta: Double,
    @SerializedName("payment_mode") val paymentMode: String = "CASH",
    val note: String = "",
    @SerializedName("created_at") val createdAt: String
)

data class RecurringProduct(
    @SerializedName("product_id") val productId: String,
    val sku: String,
    @SerializedName("product_name") val productName: String,
    @SerializedName("times_ordered") val timesOrdered: Int,
    @SerializedName("total_units") val totalUnits: Int,
    @SerializedName("total_spent") val totalSpent: Double
)

data class MonthlySpend(
    val month: String,
    @SerializedName("orders_count") val ordersCount: Int,
    @SerializedName("total_spent") val totalSpent: Double
)

data class CustomerInsights(
    val customer: CustomerSummary,
    @SerializedName("recurring_products") val recurringProducts: List<RecurringProduct>,
    @SerializedName("monthly_buying") val monthlyBuying: List<MonthlySpend>,
    @SerializedName("khata_balance") val khataBalance: Double = 0.0,
    @SerializedName("khata_history") val khataHistory: List<KhataTransaction> = emptyList()
)

data class CampaignCreateRequest(
    val title: String,
    val message: String,
    @SerializedName("promo_code") val promoCode: String = ""
)

data class CampaignRecipient(
    @SerializedName("customer_id") val customerId: String,
    val name: String,
    val phone: String
)

data class Campaign(
    val id: String,
    val title: String,
    val message: String,
    @SerializedName("promo_code") val promoCode: String,
    @SerializedName("recipients_count") val recipientsCount: Int,
    val recipients: List<CampaignRecipient>,
    @SerializedName("created_at") val createdAt: String
)

data class AssistantCommandRequest(
    val command: String,
    val language: String = "en"
)

data class AssistantCommandResponse(
    val intent: String,
    val success: Boolean = true,
    val reply: String,
    @SerializedName("spoken_reply") val spokenReply: String = "",
    @SerializedName("navigate_tab") val navigateTab: String? = null,
    val mutated: Boolean = false,
    val order: Order? = null,
    @SerializedName("updated_product") val updatedProduct: Product? = null,
    val analytics: AnalyticsDashboard? = null,
    val suggestions: List<String> = emptyList(),
    @SerializedName("client_action") val clientAction: Map<String, Any>? = null
)

data class ExpenseItem(
    val id: String,
    val title: String,
    val category: String,
    val amount: Double,
    @SerializedName("payment_mode") val paymentMode: String,
    val note: String = "",
    @SerializedName("created_at") val createdAt: String
)

data class ExpenseCreateRequest(
    val title: String,
    val category: String = "Shop Expense",
    val amount: Double,
    @SerializedName("payment_mode") val paymentMode: String = "CASH",
    val note: String = ""
)

data class CashRegisterSummary(
    val date: String,
    @SerializedName("opening_cash") val openingCash: Double,
    @SerializedName("cash_sales") val cashSales: Double,
    @SerializedName("upi_sales") val upiSales: Double,
    @SerializedName("card_sales") val cardSales: Double,
    @SerializedName("credit_sales") val creditSales: Double,
    @SerializedName("total_expenses") val totalExpenses: Double,
    @SerializedName("gross_profit") val grossProfit: Double,
    @SerializedName("net_profit") val netProfit: Double,
    @SerializedName("expected_cash_in_drawer") val expectedCashInDrawer: Double
)

data class PurchaseItem(
    val id: String,
    @SerializedName("supplier_name") val supplierName: String,
    @SerializedName("supplier_phone") val supplierPhone: String = "",
    @SerializedName("invoice_number") val invoiceNumber: String = "",
    @SerializedName("items_summary") val itemsSummary: String = "",
    @SerializedName("total_amount") val totalAmount: Double,
    @SerializedName("paid_amount") val paidAmount: Double,
    @SerializedName("due_amount") val dueAmount: Double,
    @SerializedName("created_at") val createdAt: String
)

data class PurchaseCreateRequest(
    @SerializedName("supplier_name") val supplierName: String,
    @SerializedName("supplier_phone") val supplierPhone: String = "",
    @SerializedName("invoice_number") val invoiceNumber: String = "",
    @SerializedName("product_id") val productId: String? = null,
    @SerializedName("restock_qty") val restockQty: Int = 0,
    @SerializedName("items_summary") val itemsSummary: String = "",
    @SerializedName("total_amount") val totalAmount: Double,
    @SerializedName("paid_amount") val paidAmount: Double = 0.0,
    @SerializedName("payment_mode") val paymentMode: String = "CASH"
)

data class InventoryHealth(
    @SerializedName("total_expiring_count") val totalExpiringCount: Int,
    @SerializedName("total_dead_stock_count") val totalDeadStockCount: Int,
    @SerializedName("total_dead_capital") val totalDeadCapital: Double
)
