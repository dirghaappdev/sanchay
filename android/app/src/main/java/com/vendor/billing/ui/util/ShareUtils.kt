package com.vendor.billing.ui.util

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.print.PrintAttributes
import android.print.PrintManager
import android.text.TextUtils
import android.webkit.WebView
import android.webkit.WebViewClient
import com.vendor.billing.data.model.Order
import com.vendor.billing.data.model.ReorderItem
import com.vendor.billing.data.model.ShopProfile
import java.util.Locale

fun openWhatsAppShare(context: Context, phone: String, message: String) {
    val digits = phone.filter { it.isDigit() }
    val target = if (digits.length == 10) "91$digits" else digits
    val url = if (target.isNotBlank()) {
        "https://wa.me/$target?text=${Uri.encode(message)}"
    } else {
        "https://wa.me/?text=${Uri.encode(message)}"
    }
    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
}

fun openSmsApp(context: Context, phones: List<String>, message: String) {
    val cleaned = phones.map { it.filter { ch -> ch.isDigit() } }.filter { it.isNotBlank() }
    val target = cleaned.joinToString(",")
    val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:$target")).apply {
        putExtra("sms_body", message)
    }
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
    if (order.dueAmount > 0) {
        sb.appendLine("Paid: $cur${order.paidAmount} | *Balance Due (Khata): $cur${order.dueAmount}*")
    }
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

fun printOrderInvoice(context: Context, shop: ShopProfile, order: Order, thermal: Boolean = false) {
    val cur = TextUtils.htmlEncode(shop.currencySymbol.ifBlank { "₹" })
    val e = { s: String -> TextUtils.htmlEncode(s) }
    val pageCss = if (thermal) "@page { size: 80mm auto; margin: 4mm; }" else "@page { size: A4; margin: 14mm; }"
    val logoTag = if (shop.shopLogo.isNotBlank()) {
        "<img src=\"${e(shop.shopLogo)}\" style=\"width:${if (thermal) "34px" else "52px"};height:${if (thermal) "34px" else "52px"};object-fit:cover;border-radius:8px;border:1px solid #d1d5db;\"/>"
    } else ""
    val rows = order.items.mapIndexed { idx, item ->
        "<tr><td style=\"padding:6px 4px;border-bottom:1px solid #e5e7eb;\">${if (thermal) "" else "${idx + 1}. "}${e(item.productName)}</td>" +
            "<td style=\"text-align:center;border-bottom:1px solid #e5e7eb;\">${item.quantity}</td>" +
            "<td style=\"text-align:right;border-bottom:1px solid #e5e7eb;\">$cur${String.format(Locale.US, "%.2f", item.unitPrice)}</td>" +
            "<td style=\"text-align:right;border-bottom:1px solid #e5e7eb;font-weight:bold;\">$cur${String.format(Locale.US, "%.2f", item.lineTotal)}</td></tr>"
    }.joinToString("")
    val dueHtml = if (order.dueAmount > 0) {
        "<div style=\"display:flex;justify-content:space-between;color:#b91c1c;font-weight:bold;\"><span>Balance Due (Khata)</span><span>$cur${String.format(Locale.US, "%.2f", order.dueAmount)}</span></div>"
    } else ""
    val html = """
        <!DOCTYPE html><html><head><meta charset="utf-8"><style>
        $pageCss
        body{font-family:sans-serif;color:#111827;font-size:${if (thermal) "11px" else "13px"};margin:0;padding:${if (thermal) "6px" else "16px"};}
        .hdr{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #111827;padding-bottom:8px;margin-bottom:8px;}
        table{width:100%;border-collapse:collapse;margin-top:8px;}
        th{text-align:left;border-bottom:1.5px solid #111827;padding:6px 4px;}
        </style></head><body>
        <div class="hdr">
          <div style="display:flex;align-items:center;gap:10px;">$logoTag<div>
            <div style="font-size:${if (thermal) "14px" else "19px"};font-weight:800;">${e(shop.shopName)}</div>
            <div style="font-size:10px;color:#4b5563;">${e(listOf(shop.address, shop.city).filter { it.isNotBlank() }.joinToString(", "))}</div>
            ${if (shop.gstNumber.isNotBlank()) "<div style=\"font-size:10px;font-weight:bold;\">GSTIN: ${e(shop.gstNumber)}</div>" else ""}
          </div></div>
          <div style="text-align:right;">
            <div style="font-weight:800;">INVOICE</div>
            <div style="font-size:10px;">${e(order.invoiceNumber)}</div>
          </div>
        </div>
        <div><strong>Customer:</strong> ${e(order.customerName)} (${e(order.paymentMode)})</div>
        <table><thead><tr><th>Item</th><th style="text-align:center;">Qty</th><th style="text-align:right;">Rate</th><th style="text-align:right;">Amt</th></tr></thead><tbody>$rows</tbody></table>
        <div style="margin-top:10px;border-top:1.5px solid #111827;padding-top:6px;">
          <div style="display:flex;justify-content:space-between;"><span>Subtotal</span><span>$cur${String.format(Locale.US, "%.2f", order.subtotal)}</span></div>
          ${if (order.discountAmount > 0) "<div style=\"display:flex;justify-content:space-between;\"><span>Discount</span><span>-$cur${String.format(Locale.US, "%.2f", order.discountAmount)}</span></div>" else ""}
          <div style="display:flex;justify-content:space-between;font-weight:800;font-size:15px;margin-top:4px;"><span>Grand Total</span><span>$cur${String.format(Locale.US, "%.2f", order.totalAmount)}</span></div>
          $dueHtml
        </div>
        <p style="text-align:center;margin-top:14px;font-size:11px;color:#4b5563;">Thank you for shopping with ${e(shop.shopName)}!</p>
        </body></html>
    """.trimIndent()

    val webView = WebView(context)
    webView.webViewClient = object : WebViewClient() {
        override fun onPageFinished(view: WebView?, url: String?) {
            val printManager = context.getSystemService(Context.PRINT_SERVICE) as PrintManager
            val adapter = webView.createPrintDocumentAdapter(order.invoiceNumber)
            val attrs = PrintAttributes.Builder()
                .setMediaSize(if (thermal) PrintAttributes.MediaSize.ISO_A7 else PrintAttributes.MediaSize.ISO_A4)
                .build()
            printManager.print("Sanchay_${order.invoiceNumber}", adapter, attrs)
        }
    }
    webView.loadDataWithBaseURL(null, html, "text/HTML", "UTF-8", null)
}
