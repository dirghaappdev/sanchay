package com.vendor.billing.data.repository

import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.data.model.AuthResponse
import com.vendor.billing.data.model.LoginRequest
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.OrderCreateRequest
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ProductCreateRequest
import com.vendor.billing.data.model.ProductUpdateRequest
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
}
