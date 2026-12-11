package com.vendor.billing.ui.util

import android.content.Context
import android.content.Intent
import android.net.Uri
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ShopProfile

fun openWhatsAppShare(context: Context, phone: String, message: String) {
    val digits = phone.filter { it.isDigit() }
    val target = if (digits.length == 10) "91$digits" else digits
    val url = if (target.isNotBlank()) {
        "https://wa.me/$target?text=${Uri.encode(message)}"
    } else {
        "https://wa.me/?text=${Uri.encode(message)}"
    }
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    context.startActivity(intent)
}

fun formatBillReceipt(shop: ShopProfile, order: Order): String {
    val cur = shop.currencySymbol.ifBlank { "₹" }
    val sb = StringBuilder()
    sb.appendLine("*${shop.shopName}*")
    if (shop.address.isNotBlank()) sb.appendLine(shop.address)
    sb.appendLine("Invoice: ${order.invoiceNumber}")
    sb.appendLine("Customer: ${order.customerName}")
    sb.appendLine("------------------------")
    order.items.forEach { item ->
        sb.appendLine("${item.productName} x ${item.quantity} = $cur${item.lineTotal}")
    }
    sb.appendLine("------------------------")
    if (order.giftWrapCharge > 0) sb.appendLine("Gift Wrap: $cur${order.giftWrapCharge}")
    if (order.discountAmount > 0) sb.appendLine("Discount: -$cur${order.discountAmount}")
    sb.appendLine("*Total: $cur${order.totalAmount}* (${order.paymentMode})")
    if (shop.upiId.isNotBlank()) sb.appendLine("UPI: ${shop.upiId}")
    sb.append("Thank you for shopping with us!")
    return sb.toString()
}

fun formatReorderText(shop: ShopProfile, items: List<ReorderItem>): String {
    val sb = StringBuilder()
    sb.appendLine("*Purchase Order — ${shop.shopName}*")
    sb.appendLine("------------------------")
    items.forEachIndexed { idx, item ->
        sb.append("${idx + 1}. ${item.productName} — Order: *${item.orderQty} ${item.unit}* (Stock: ${item.currentStock})")
        if (item.note.isNotBlank()) sb.append(" [${item.note}]")
        sb.appendLine()
    }
    return sb.toString()
}
