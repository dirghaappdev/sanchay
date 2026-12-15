package com.vendor.billing.data.repository

import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.data.model.AuthResponse
import com.vendor.billing.data.model.Campaign
import com.vendor.billing.data.model.CampaignCreateRequest
import com.vendor.billing.data.model.CustomerCreateRequest
import com.vendor.billing.data.model.CustomerInsights
import com.vendor.billing.data.model.CustomerSummary
import com.vendor.billing.data.model.LoginRequest
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.OrderCreateRequest
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ProductCreateRequest
import com.vendor.billing.data.model.ProductUpdateRequest
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ReorderItemInput
import com.vendor.billing.data.model.ReorderListSaveRequest
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.data.model.ShopUpsertRequest
import com.vendor.billing.data.model.SignupRequest
import com.vendor.billing.data.model.StockAdjustmentRequest
import com.vendor.billing.data.model.StockMovement
import com.vendor.billing.data.remote.ApiClient
import com.vendor.billing.data.remote.VendorApiService

class VendorRepository(
    private val api: VendorApiService = ApiClient.service
) {
    suspend fun signup(fullName: String, identifier: String, password: String): AuthResponse =
        api.signup(SignupRequest(fullName, identifier, password))

    suspend fun login(identifier: String, password: String): AuthResponse =
        api.login(LoginRequest(identifier, password))

    suspend fun restoreSession(): AuthResponse = api.me()

    suspend fun logout() {
        runCatching { api.logout() }
    }

    suspend fun saveShop(request: ShopUpsertRequest): ShopProfile = api.upsertShop(request)

    suspend fun loadProducts(search: String? = null): List<Product> =
        api.getProducts(search = search?.takeIf { it.isNotBlank() })

    suspend fun addProduct(request: ProductCreateRequest): Product =
        api.createProduct(request)

    suspend fun updateProductPrice(productId: String, sellingPrice: Double): Product =
        api.updateProduct(productId, ProductUpdateRequest(sellingPrice = sellingPrice))

    suspend fun adjustStock(
        productId: String,
        changeQty: Int,
        movementType: String,
        note: String
    ): StockMovement = api.adjustStock(productId, StockAdjustmentRequest(changeQty, movementType, note))

    suspend fun loadOrders(): List<Order> = api.getOrders()

    suspend fun createOrder(request: OrderCreateRequest): Order = api.createOrder(request)

    suspend fun cancelOrder(orderId: String): Order = api.cancelOrder(orderId)

    suspend fun loadDashboard(): AnalyticsDashboard = api.getDashboard()

    suspend fun loadStockMovements(): List<StockMovement> = api.getStockMovements()

    suspend fun loadReorderList(): List<ReorderItem> = api.getReorderList()

    suspend fun saveReorderList(items: List<ReorderItemInput>): List<ReorderItem> =
        api.saveReorderList(ReorderListSaveRequest(items))

    suspend fun loadCustomers(search: String? = null): List<CustomerSummary> =
        api.getCustomers(search = search?.takeIf { it.isNotBlank() })

    suspend fun addCustomer(name: String, phone: String, notes: String): CustomerSummary =
        api.saveCustomer(CustomerCreateRequest(name, phone, notes))

    suspend fun loadCustomerInsights(customerId: String): CustomerInsights =
        api.getCustomerInsights(customerId)

    suspend fun recordKhataEntry(
        customerId: String,
        amount: Double,
        entryType: String,
        paymentMode: String,
        note: String
    ): CustomerInsights = api.recordKhataEntry(customerId, KhataEntryRequest(amount, entryType, paymentMode, note))

    suspend fun loadNotifications(): List<Campaign> = api.getNotifications()

    suspend fun createNotification(title: String, message: String, promoCode: String): Campaign =
        api.createNotification(CampaignCreateRequest(title, message, promoCode))

    suspend fun sendAssistantCommand(
        command: String,
        language: String = "en"
    ): com.vendor.billing.data.model.AssistantCommandResponse =
        api.executeAssistantCommand(com.vendor.billing.data.model.AssistantCommandRequest(command, language))
}
