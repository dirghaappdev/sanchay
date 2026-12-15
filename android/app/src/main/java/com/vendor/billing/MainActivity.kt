package com.vendor.billing

import android.graphics.BitmapFactory
import android.os.Bundle
import android.util.Base64
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.BarChart
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Inventory2
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.LightMode
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.People
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import kotlinx.coroutines.delay
import com.vendor.billing.ui.components.AiAssistantDialog
import com.vendor.billing.ui.components.ShopThemedLoader
import com.vendor.billing.ui.i18n.AppLanguage
import com.vendor.billing.ui.i18n.stringsFor
import com.vendor.billing.ui.model.ShopCategoryCatalog
import com.vendor.billing.ui.screens.AnalyticsScreen
import com.vendor.billing.ui.screens.AuthScreen
import com.vendor.billing.ui.screens.BillingScreen
import com.vendor.billing.ui.screens.CustomersScreen
import com.vendor.billing.ui.screens.DashboardScreen
import com.vendor.billing.ui.screens.InventoryScreen
import com.vendor.billing.ui.screens.ShopSetupScreen
import com.vendor.billing.ui.theme.VendorBillingTheme
import com.vendor.billing.ui.viewmodel.VendorViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            val viewModel: VendorViewModel = viewModel()
            val state by viewModel.uiState.collectAsState()
            VendorBillingTheme(darkTheme = state.isDarkTheme, palette = state.palette) {
                SanchayAppRoot(viewModel = viewModel)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SanchayAppRoot(viewModel: VendorViewModel) {
    val state by viewModel.uiState.collectAsState()
    val strings = stringsFor(state.language)
    var selectedTab by remember { mutableIntStateOf(0) }
    var showLangMenu by remember { mutableStateOf(false) }
    var showAiDialog by remember { mutableStateOf(false) }
    var showSplash by remember { mutableStateOf(true) }
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(Unit) {
        delay(1200)
        showSplash = false
    }

    LaunchedEffect(state.errorMessage, state.statusMessage) {
        val message = state.errorMessage ?: state.statusMessage
        if (message != null) {
            snackbarHostState.showSnackbar(message)
            viewModel.clearMessages()
        }
    }

    if (showSplash || state.isCheckingSession) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Box(
                modifier = Modifier
                    .size(116.dp)
                    .clip(RoundedCornerShape(28.dp))
                    .background(Color.White)
                    .padding(10.dp),
                contentAlignment = Alignment.Center
            ) {
                Image(
                    painter = painterResource(id = R.drawable.sanchay_logo),
                    contentDescription = "Sanchay Logo",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize()
                )
            }
            Spacer(modifier = Modifier.height(18.dp))
            Text(
                text = "Sanchay",
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.ExtraBold,
                color = MaterialTheme.colorScheme.primary
            )
            Text(
                text = "Smart Billing, Stock & Daily Insights",
                style = MaterialTheme.typography.bodySmall
            )
            Spacer(modifier = Modifier.height(20.dp))
            ShopThemedLoader(
                shopType = state.shop?.shopType,
                headline = "Opening your shop counter",
                subtitle = "Arranging products, bills & khata"
            )
        }
        return
    }

    if (state.currentUser == null) {
        AuthScreen(
            isLoading = state.isLoading,
            errorMessage = state.errorMessage,
            onLogin = viewModel::login,
            onSignup = viewModel::signup
        )
        return
    }

    if (state.shopProfile == null || state.editingShopProfile) {
        ShopSetupScreen(
            existingShop = state.shopProfile,
            ownerDefaultName = state.currentUser?.fullName ?: "",
            ownerIdentifier = state.currentUser?.identifier ?: "",
            isLoading = state.isLoading,
            isDarkTheme = state.isDarkTheme,
            currentPalette = state.palette,
            canCancel = state.shopProfile != null,
            onToggleTheme = viewModel::toggleTheme,
            onSelectPalette = viewModel::setPalette,
            onCancel = { viewModel.openShopSettings(false) },
            onSaveShop = viewModel::saveShopProfile
        )
        return
    }

    val shop = state.shopProfile!!
    val categoryConfig = ShopCategoryCatalog.forShopType(shop.shopType)
    val tabs = listOf(
        Pair(strings.tabHome, Icons.Rounded.Home),
        Pair(strings.tabStock, Icons.Rounded.Inventory2),
        Pair(strings.tabBill, Icons.Rounded.ReceiptLong),
        Pair(strings.tabCustomers, Icons.Rounded.People),
        Pair(strings.tabReports, Icons.Rounded.BarChart)
    )

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        val customLogoBitmap = remember(shop.shopLogo) {
                            val raw = shop.shopLogo.trim()
                            val idx = raw.indexOf("base64,")
                            if (raw.startsWith("data:image/") && idx >= 0) {
                                try {
                                    val bytes = Base64.decode(raw.substring(idx + 7), Base64.DEFAULT)
                                    BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                                } catch (_: Exception) {
                                    null
                                }
                            } else null
                        }
                        Box(
                            modifier = Modifier
                                .size(34.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(Color.White)
                                .padding(3.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            if (customLogoBitmap != null) {
                                Image(
                                    bitmap = customLogoBitmap.asImageBitmap(),
                                    contentDescription = shop.shopName,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(8.dp))
                                )
                            } else {
                                Image(
                                    painter = painterResource(id = R.drawable.sanchay_logo),
                                    contentDescription = "Sanchay",
                                    contentScale = ContentScale.Fit,
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                        }
                        Column {
                            Text(shop.shopName, style = MaterialTheme.typography.titleMedium)
                            if (shop.city.isNotBlank()) {
                                Text(shop.city, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                },
                actions = {
                    Box {
                        IconButton(onClick = { showLangMenu = true }) {
                            Icon(Icons.Rounded.Language, contentDescription = "Language")
                        }
                        DropdownMenu(
                            expanded = showLangMenu,
                            onDismissRequest = { showLangMenu = false }
                        ) {
                            AppLanguage.entries.forEach { lang ->
                                DropdownMenuItem(
                                    text = { Text("${lang.displayName} (${lang.code})") },
                                    onClick = {
                                        viewModel.setLanguage(lang)
                                        showLangMenu = false
                                    }
                                )
                            }
                        }
                    }
                    IconButton(onClick = { viewModel.toggleTheme() }) {
                        Icon(
                            imageVector = if (state.isDarkTheme) Icons.Rounded.LightMode else Icons.Rounded.DarkMode,
                            contentDescription = "Theme"
                        )
                    }
                    IconButton(onClick = { viewModel.openShopSettings(true) }) {
                        Icon(Icons.Rounded.Storefront, contentDescription = "Shop Settings")
                    }
                    IconButton(onClick = { viewModel.refreshAll() }) {
                        Icon(Icons.Rounded.Refresh, contentDescription = "Refresh")
                    }
                    IconButton(onClick = { viewModel.logout() }) {
                        Icon(Icons.AutoMirrored.Rounded.Logout, contentDescription = "Logout")
                    }
                }
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = { showAiDialog = true },
                icon = { Icon(Icons.Rounded.Mic, contentDescription = "Sanchay AI Voice") },
                text = { Text("Sanchay AI") }
            )
        },
        bottomBar = {
            NavigationBar {
                tabs.forEachIndexed { index, (label, icon) ->
                    NavigationBarItem(
                        selected = selectedTab == index,
                        onClick = { selectedTab = index },
                        icon = { Icon(icon, contentDescription = label) },
                        label = { Text(label) }
                    )
                }
            }
        }
    ) { innerPadding ->
        Box(modifier = Modifier.padding(innerPadding)) {
            when (selectedTab) {
                0 -> DashboardScreen(
                    dashboard = state.dashboard,
                    strings = strings,
                    shopType = shop.shopType,
                    shopName = shop.shopName,
                    onQuickNewBill = { selectedTab = 2 },
                    onQuickManageStock = { selectedTab = 1 },
                    onQuickRestock = { pid ->
                        viewModel.adjustStock(pid, 10, "RESTOCK", "Quick restock from Home")
                    }
                )
                1 -> InventoryScreen(
                    products = state.products,
                    reorderItems = state.reorderItems,
                    searchQuery = state.searchQuery,
                    shopProfile = shop,
                    categoryConfig = categoryConfig,
                    strings = strings,
                    onSearchChange = viewModel::updateSearchQuery,
                    onAddProduct = viewModel::addProduct,
                    onUpdatePrice = viewModel::updateSellingPrice,
                    onAdjustStock = viewModel::adjustStock,
                    onSaveReorderList = viewModel::saveReorderList
                )
                2 -> BillingScreen(
                    products = state.products,
                    orders = state.orders,
                    customers = state.customers,
                    cartQuantities = state.cartQuantities,
                    giftWrapFeeDefault = shop.giftWrapFee,
                    shopProfile = shop,
                    categoryConfig = categoryConfig,
                    strings = strings,
                    isSaving = state.isLoading,
                    onQuantityChange = viewModel::setCartQuantity,
                    onSubmitBill = viewModel::submitBill,
                    onCancelOrder = viewModel::cancelOrder
                )
                3 -> CustomersScreen(
                    customers = state.customers,
                    selectedInsights = state.selectedCustomerInsights,
                    campaigns = state.campaigns,
                    shopProfile = shop,
                    strings = strings,
                    onAddCustomer = viewModel::addCustomer,
                    onOpenInsights = viewModel::openCustomerInsights,
                    onCloseInsights = viewModel::clearCustomerInsights,
                    onRecordKhata = viewModel::recordKhataEntry,
                    onCreateOffer = viewModel::sendOfferNotification
                )
                else -> AnalyticsScreen(
                    dashboard = state.dashboard,
                    stockMovements = state.stockMovements,
                    strings = strings,
                    shopType = shop.shopType,
                    shopName = shop.shopName
                )
            }
        }
    }

    if (showAiDialog) {
        AiAssistantDialog(
            shopName = shop.shopName,
            languageCode = state.language.code,
            isBusy = state.isAiBusy,
            responses = state.aiHistory,
            onSendCommand = { cmd ->
                viewModel.executeAssistantCommand(cmd) { tab ->
                    selectedTab = when (tab) {
                        "stock" -> 1
                        "bill" -> 2
                        "customers" -> 3
                        "reports" -> 4
                        else -> 0
                    }
                }
            },
            onDismiss = { showAiDialog = false }
        )
    }
}
