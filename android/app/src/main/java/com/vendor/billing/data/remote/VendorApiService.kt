package com.vendor.billing.data.remote

import com.vendor.billing.BuildConfig
import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.data.model.AssistantCommandRequest
import com.vendor.billing.data.model.AssistantCommandResponse
import com.vendor.billing.data.model.AuthResponse
import com.vendor.billing.data.model.Campaign
import com.vendor.billing.data.model.CampaignCreateRequest
import com.vendor.billing.data.model.CashRegisterSummary
import com.vendor.billing.data.model.CustomerCreateRequest
import com.vendor.billing.data.model.CustomerInsights
import com.vendor.billing.data.model.CustomerSummary
import com.vendor.billing.data.model.ExpenseCreateRequest
import com.vendor.billing.data.model.ExpenseItem
import com.vendor.billing.data.model.InventoryHealth
import com.vendor.billing.data.model.LoginRequest
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.OrderCreateRequest
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ProductCreateRequest
import com.vendor.billing.data.model.ProductUpdateRequest
import com.vendor.billing.data.model.PurchaseCreateRequest
import com.vendor.billing.data.model.PurchaseItem
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ReorderListSaveRequest
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.data.model.ShopUpsertRequest
import com.vendor.billing.data.model.SignupRequest
import com.vendor.billing.data.model.StockAdjustmentRequest
import com.vendor.billing.data.model.StockMovement
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface VendorApiService {
    @POST("api/auth/signup")
    suspend fun signup(@Body request: SignupRequest): AuthResponse

    @POST("api/auth/login")
    suspend fun login(@Body request: LoginRequest): AuthResponse

    @GET("api/auth/me")
    suspend fun me(): AuthResponse

    @POST("api/auth/logout")
    suspend fun logout(): Map<String, String>

    @GET("api/shop")
    suspend fun getShop(): ShopProfile

    @PUT("api/shop")
    suspend fun upsertShop(@Body request: ShopUpsertRequest): ShopProfile

    @GET("api/products")
    suspend fun getProducts(
        @Query("search") search: String? = null,
        @Query("low_stock_only") lowStockOnly: Boolean = false
    ): List<Product>

    @POST("api/products")
    suspend fun createProduct(@Body request: ProductCreateRequest): Product

    @PATCH("api/products/{id}")
    suspend fun updateProduct(
        @Path("id") productId: String,
        @Body request: ProductUpdateRequest
    ): Product

    @POST("api/products/{id}/stock")
    suspend fun adjustStock(
        @Path("id") productId: String,
        @Body request: StockAdjustmentRequest
    ): StockMovement

    @GET("api/orders")
    suspend fun getOrders(@Query("date") date: String? = null): List<Order>

    @POST("api/orders")
    suspend fun createOrder(@Body request: OrderCreateRequest): Order

    @POST("api/orders/{id}/cancel")
    suspend fun cancelOrder(@Path("id") orderId: String): Order

    @GET("api/analytics/dashboard")
    suspend fun getDashboard(
        @Query("date") date: String? = null,
        @Query("demand_days") demandDays: Int = 30,
        @Query("trend_days") trendDays: Int = 7
    ): AnalyticsDashboard

    @GET("api/analytics/stock-movements")
    suspend fun getStockMovements(@Query("date") date: String? = null): List<StockMovement>

    @GET("api/products/reorder-list")
    suspend fun getReorderList(): List<ReorderItem>

    @PUT("api/products/reorder-list")
    suspend fun saveReorderList(@Body request: ReorderListSaveRequest): List<ReorderItem>

    @GET("api/customers")
    suspend fun getCustomers(@Query("search") search: String? = null): List<CustomerSummary>

    @POST("api/customers")
    suspend fun saveCustomer(@Body request: CustomerCreateRequest): CustomerSummary

    @GET("api/customers/{id}/insights")
    suspend fun getCustomerInsights(@Path("id") customerId: String): CustomerInsights

    @POST("api/customers/{id}/khata")
    suspend fun recordKhataEntry(
        @Path("id") customerId: String,
        @Body request: KhataEntryRequest
    ): CustomerInsights

    @GET("api/notifications")
    suspend fun getNotifications(): List<Campaign>

    @POST("api/notifications")
    suspend fun createNotification(@Body request: CampaignCreateRequest): Campaign

    @POST("api/assistant/command")
    suspend fun executeAssistantCommand(@Body request: AssistantCommandRequest): AssistantCommandResponse

    @GET("api/analytics/inventory-health")
    suspend fun getInventoryHealth(): InventoryHealth

    @GET("api/finance/expenses")
    suspend fun getExpenses(): List<ExpenseItem>

    @POST("api/finance/expenses")
    suspend fun createExpense(@Body request: ExpenseCreateRequest): ExpenseItem

    @GET("api/finance/register")
    suspend fun getCashRegister(): CashRegisterSummary

    @GET("api/finance/purchases")
    suspend fun getPurchases(): List<PurchaseItem>

    @POST("api/finance/purchases")
    suspend fun createPurchase(@Body request: PurchaseCreateRequest): PurchaseItem
}

object ApiClient {
    val service: VendorApiService by lazy {
        val logger = HttpLoggingInterceptor().apply {
            level = HttpLoggingInterceptor.Level.BASIC
        }
        val client = OkHttpClient.Builder()
            .addInterceptor { chain ->
                val builder = chain.request().newBuilder()
                val token = TokenStore.getToken()
                if (!token.isNullOrBlank()) {
                    builder.addHeader("Authorization", "Bearer $token")
                }
                chain.proceed(builder.build())
            }
            .addInterceptor(logger)
            .build()

        Retrofit.Builder()
            .baseUrl(BuildConfig.API_BASE_URL)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(VendorApiService::class.java)
    }
}
