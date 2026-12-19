package com.vendor.billing.ui.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.vendor.billing.data.model.AnalyticsDashboard
import com.vendor.billing.data.model.Campaign
import com.vendor.billing.data.model.CustomerInsights
import com.vendor.billing.data.model.CustomerSummary
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.OrderCreateRequest
import com.vendor.billing.data.model.OrderItemRequest
import com.vendor.billing.data.model.Product
import com.vendor.billing.data.model.ProductCreateRequest
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ReorderItemInput
import com.vendor.billing.data.model.ShopProfile
import com.vendor.billing.data.model.ShopUpsertRequest
import com.vendor.billing.data.model.StockMovement
import com.vendor.billing.data.model.UserProfile
import com.vendor.billing.data.remote.TokenStore
import com.vendor.billing.data.repository.VendorRepository
import com.vendor.billing.ui.i18n.AppLanguage
import com.vendor.billing.ui.theme.AppPalette
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import retrofit2.HttpException

data class VendorUiState(
    val isLoading: Boolean = false,
    val isCheckingSession: Boolean = true,
    val currentUser: UserProfile? = null,
    val shopProfile: ShopProfile? = null,
    val editingShopProfile: Boolean = false,
    val errorMessage: String? = null,
    val statusMessage: String? = null,
    val products: List<Product> = emptyList(),
    val orders: List<Order> = emptyList(),
    val dashboard: AnalyticsDashboard? = null,
    val stockMovements: List<StockMovement> = emptyList(),
    val reorderItems: List<ReorderItem> = emptyList(),
    val customers: List<CustomerSummary> = emptyList(),
    val selectedCustomerInsights: CustomerInsights? = null,
    val campaigns: List<Campaign> = emptyList(),
    val cartQuantities: Map<String, Int> = emptyMap(),
    val searchQuery: String = "",
    val isDarkTheme: Boolean = false,
    val palette: AppPalette = AppPalette.ROSE,
    val language: AppLanguage = AppLanguage.ENGLISH,
    val isAiBusy: Boolean = false,
    val aiHistory: List<com.vendor.billing.data.model.AssistantCommandResponse> = emptyList()
)

class VendorViewModel(application: Application) : AndroidViewModel(application) {

    private val repository: VendorRepository = VendorRepository()
    private val _uiState = MutableStateFlow(VendorUiState())
    val uiState: StateFlow<VendorUiState> = _uiState.asStateFlow()

    init {
        TokenStore.init(application)
        restoreSession()
    }

    private fun restoreSession() {
        val token = TokenStore.getToken()
        if (token.isNullOrBlank()) {
            _uiState.update { it.copy(isCheckingSession = false) }
            return
        }
        viewModelScope.launch {
            runCatching { repository.restoreSession() }
                .onSuccess { auth ->
                    _uiState.update {
                        it.copy(
                            isCheckingSession = false,
                            currentUser = auth.user,
                            shopProfile = auth.shop,
                            palette = AppPalette.fromId(auth.shop?.themePalette)
                        )
                    }
                    if (auth.shop != null) refreshAll()
                }
                .onFailure {
                    TokenStore.saveToken(getApplication(), null)
                    _uiState.update { it.copy(isCheckingSession = false, currentUser = null, shopProfile = null) }
                }
        }
    }

    fun signup(fullName: String, identifier: String, password: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.signup(fullName, identifier, password) }
                .onSuccess { auth ->
                    TokenStore.saveToken(getApplication(), auth.accessToken)
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            currentUser = auth.user,
                            shopProfile = auth.shop,
                            statusMessage = "Account created! Set up your shop details."
                        )
                    }
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message ?: "Signup failed") }
                }
        }
    }

    fun login(identifier: String, password: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.login(identifier, password) }
                .onSuccess { auth ->
                    TokenStore.saveToken(getApplication(), auth.accessToken)
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            currentUser = auth.user,
                            shopProfile = auth.shop,
                            palette = AppPalette.fromId(auth.shop?.themePalette),
                            statusMessage = "Welcome back, ${auth.user.fullName}"
                        )
                    }
                    if (auth.shop != null) refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message ?: "Login failed") }
                }
        }
    }

    fun saveShopProfile(request: ShopUpsertRequest) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.saveShop(request) }
                .onSuccess { shop ->
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            shopProfile = shop,
                            palette = AppPalette.fromId(shop.themePalette),
                            editingShopProfile = false,
                            statusMessage = "Shop '${shop.shopName}' saved!"
                        )
                    }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message ?: "Failed to save shop") }
                }
        }
    }

    fun openShopSettings(open: Boolean) {
        _uiState.update { it.copy(editingShopProfile = open) }
    }

    fun logout() {
        viewModelScope.launch { repository.logout() }
        TokenStore.saveToken(getApplication(), null)
        _uiState.update {
            VendorUiState(
                isCheckingSession = false,
                isDarkTheme = it.isDarkTheme,
                language = it.language
            )
        }
    }

    private fun handleSessionOrError(err: Throwable, fallback: String) {
        if (err is HttpException && err.code() == 401) {
            TokenStore.saveToken(getApplication(), null)
            _uiState.update {
                VendorUiState(
                    isCheckingSession = false,
                    isDarkTheme = it.isDarkTheme,
                    palette = it.palette,
                    language = it.language,
                    errorMessage = "Logged out: signed in on another device or session expired."
                )
            }
        } else {
            _uiState.update { it.copy(isLoading = false, errorMessage = err.message ?: fallback) }
        }
    }

    fun refreshAll() {
        if (_uiState.value.shopProfile == null) return
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching {
                val query = _uiState.value.searchQuery
                val products = repository.loadProducts(query)
                val dashboard = repository.loadDashboard()
                val orders = repository.loadOrders()
                val movements = repository.loadStockMovements()
                val reorder = repository.loadReorderList()
                val customers = repository.loadCustomers()
                val campaigns = repository.loadNotifications()
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        products = products,
                        dashboard = dashboard,
                        orders = orders,
                        stockMovements = movements,
                        reorderItems = reorder,
                        customers = customers,
                        campaigns = campaigns
                    )
                }
            }.onFailure { err ->
                handleSessionOrError(err, "Request failed")
            }
        }
    }

    fun updateSearchQuery(query: String) {
        _uiState.update { it.copy(searchQuery = query) }
        viewModelScope.launch {
            runCatching { repository.loadProducts(query) }
                .onSuccess { list -> _uiState.update { it.copy(products = list) } }
        }
    }

    fun addProduct(request: ProductCreateRequest) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.addProduct(request) }
                .onSuccess {
                    _uiState.update { it.copy(statusMessage = "Product added") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun adjustStock(productId: String, delta: Int, type: String, note: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.adjustStock(productId, delta, type, note) }
                .onSuccess {
                    _uiState.update { it.copy(statusMessage = "Stock updated") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun updateSellingPrice(productId: String, newPrice: Double) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.updateProductPrice(productId, newPrice) }
                .onSuccess {
                    _uiState.update { it.copy(statusMessage = "Price updated") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun setCartQuantity(productId: String, qty: Int) {
        _uiState.update { state ->
            val next = state.cartQuantities.toMutableMap()
            if (qty <= 0) next.remove(productId) else next[productId] = qty
            state.copy(cartQuantities = next)
        }
    }

    fun submitBill(
        customerId: String? = null,
        customerName: String,
        customerPhone: String = "",
        discount: Double,
        paymentMode: String,
        giftWrapCharge: Double = 0.0,
        paidAmount: Double? = null
    ) {
        val items = _uiState.value.cartQuantities.map { (pid, qty) ->
            OrderItemRequest(productId = pid, quantity = qty)
        }
        if (items.isEmpty()) {
            _uiState.update { it.copy(errorMessage = "Select at least one product to bill") }
            return
        }

        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching {
                repository.createOrder(
                    OrderCreateRequest(
                        customerId = customerId,
                        customerName = customerName.ifBlank { "Walk-in Customer" },
                        customerPhone = customerPhone.trim(),
                        items = items,
                        giftWrapCharge = giftWrapCharge,
                        discountAmount = discount,
                        paymentMode = paymentMode,
                        paidAmount = paidAmount
                    )
                )
            }.onSuccess { order ->
                _uiState.update {
                    it.copy(
                        cartQuantities = emptyMap(),
                        statusMessage = if (order.dueAmount > 0) {
                            "Bill added successfully! ${order.invoiceNumber} (${order.dueAmount} due on Khata)"
                        } else {
                            "Bill added successfully! (${order.invoiceNumber})"
                        }
                    )
                }
                refreshAll()
            }.onFailure { err ->
                _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
            }
        }
    }

    fun cancelOrder(orderId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.cancelOrder(orderId) }
                .onSuccess {
                    _uiState.update { it.copy(statusMessage = "Order cancelled & stock restored") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun toggleTheme() {
        _uiState.update { it.copy(isDarkTheme = !it.isDarkTheme) }
    }

    fun setPalette(palette: AppPalette) {
        _uiState.update { it.copy(palette = palette) }
    }

    fun setLanguage(language: AppLanguage) {
        _uiState.update { it.copy(language = language) }
    }

    fun saveReorderList(items: List<ReorderItemInput>) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.saveReorderList(items) }
                .onSuccess { list ->
                    _uiState.update { it.copy(isLoading = false, reorderItems = list, statusMessage = "Order list saved") }
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun addCustomer(name: String, phone: String, notes: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.addCustomer(name, phone, notes) }
                .onSuccess {
                    _uiState.update { it.copy(statusMessage = "Customer saved") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun openCustomerInsights(customerId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.loadCustomerInsights(customerId) }
                .onSuccess { ins ->
                    _uiState.update { it.copy(isLoading = false, selectedCustomerInsights = ins) }
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun clearCustomerInsights() {
        _uiState.update { it.copy(selectedCustomerInsights = null) }
    }

    fun recordKhataEntry(customerId: String, amount: Double, entryType: String, paymentMode: String, note: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.recordKhataEntry(customerId, amount, entryType, paymentMode, note) }
                .onSuccess { ins ->
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            selectedCustomerInsights = ins,
                            statusMessage = if (entryType == "PAYMENT") "Payment recorded" else "Udhar recorded"
                        )
                    }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun sendOfferNotification(title: String, message: String, promoCode: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching { repository.createNotification(title, message, promoCode) }
                .onSuccess { c ->
                    _uiState.update { it.copy(statusMessage = "Offer saved for ${c.recipientsCount} customers") }
                    refreshAll()
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isLoading = false, errorMessage = err.message) }
                }
        }
    }

    fun executeAssistantCommand(
        command: String,
        onNavigateTab: (String) -> Unit = {}
    ) {
        val clean = command.trim()
        if (clean.isEmpty()) return
        viewModelScope.launch {
            _uiState.update { it.copy(isAiBusy = true, errorMessage = null) }
            runCatching { repository.sendAssistantCommand(clean, _uiState.value.language.code) }
                .onSuccess { res ->
                    _uiState.update {
                        it.copy(
                            isAiBusy = false,
                            aiHistory = it.aiHistory + res,
                            statusMessage = if (res.success && res.mutated) (res.spokenReply.ifBlank { res.reply }) else it.statusMessage
                        )
                    }
                    if (res.mutated) refreshAll()
                    res.clientAction?.let { act ->
                        when (act["type"]?.toString()) {
                            "set_lang" -> when (act["lang"]?.toString()) {
                                "hi" -> setLanguage(com.vendor.billing.ui.i18n.AppLanguage.HINDI)
                                "mr" -> setLanguage(com.vendor.billing.ui.i18n.AppLanguage.MARATHI)
                                "en" -> setLanguage(com.vendor.billing.ui.i18n.AppLanguage.ENGLISH)
                            }
                            "set_theme" -> {
                                val dark = act["dark"] == true || act["dark"]?.toString() == "true"
                                _uiState.update { it.copy(isDarkTheme = dark) }
                            }
                        }
                    }
                    res.navigateTab?.let { rawTab ->
                        val mappedTab = when (rawTab.lowercase()) {
                            "products" -> "stock"
                            "billing" -> "bill"
                            "analytics", "reorder", "finance" -> "reports"
                            else -> rawTab.lowercase()
                        }
                        onNavigateTab(mappedTab)
                    }
                }
                .onFailure { err ->
                    _uiState.update { it.copy(isAiBusy = false, errorMessage = err.message ?: "Assistant request failed") }
                }
        }
    }

    fun clearMessages() {
        _uiState.update { it.copy(errorMessage = null, statusMessage = null) }
    }
}
