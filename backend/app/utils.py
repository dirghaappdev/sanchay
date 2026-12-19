from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from fastapi import HTTPException, status

from app.models.schemas import (
    MovementType,
    OrderItemOut,
    OrderOut,
    OrderStatus,
    PaymentMode,
    ProductOut,
    ShopOut,
    StockMovementOut,
    UserOut,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_object_id(value: str, label: str = "id") -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}: {value}",
        )
    return ObjectId(value)


def parse_utc_day_range(date_str: str | None) -> tuple[str, datetime, datetime]:
    if date_str:
        try:
            day = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="date must be in YYYY-MM-DD format",
            ) from exc
    else:
        now = utc_now()
        day = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    return day.strftime("%Y-%m-%d"), day, day + timedelta(days=1)


def serialize_user(doc: dict[str, Any]) -> UserOut:
    return UserOut(
        id=str(doc["_id"]),
        full_name=doc["full_name"],
        identifier=doc["identifier"],
        created_at=doc["created_at"],
    )


def serialize_shop(doc: dict[str, Any]) -> ShopOut:
    return ShopOut(
        id=str(doc["_id"]),
        owner_id=str(doc["owner_id"]),
        shop_name=doc["shop_name"],
        owner_name=doc.get("owner_name", ""),
        shop_type=doc.get("shop_type", "General, Cosmetic & Gift Shoppee"),
        phone=doc.get("phone", ""),
        email=doc.get("email", ""),
        address=doc.get("address", ""),
        city=doc.get("city", ""),
        pincode=doc.get("pincode", ""),
        gst_number=doc.get("gst_number", ""),
        upi_id=doc.get("upi_id", ""),
        currency_symbol=doc.get("currency_symbol", "₹"),
        default_tax_percent=float(doc.get("default_tax_percent", 0.0)),
        gift_wrap_fee=float(doc.get("gift_wrap_fee", 20.0)),
        invoice_prefix=doc.get("invoice_prefix", "SNC"),
        theme_palette=doc.get("theme_palette", "rose"),
        shop_logo=doc.get("shop_logo", ""),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def serialize_product(doc: dict[str, Any]) -> ProductOut:
    stock_qty = int(doc.get("stock_qty", 0))
    threshold = int(doc.get("low_stock_threshold", 5))
    return ProductOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        sku=doc["sku"],
        name=doc["name"],
        brand=doc.get("brand", ""),
        variant=doc.get("variant", ""),
        category=doc.get("category", "Cosmetics"),
        unit=doc.get("unit", "pcs"),
        expiry_date=doc.get("expiry_date"),
        hsn_code=doc.get("hsn_code", ""),
        gst_percent=float(doc.get("gst_percent", 0.0)),
        cost_price=float(doc["cost_price"]),
        selling_price=float(doc["selling_price"]),
        stock_qty=stock_qty,
        low_stock_threshold=threshold,
        is_low_stock=stock_qty <= threshold,
        is_active=bool(doc.get("is_active", True)),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def serialize_stock_movement(doc: dict[str, Any]) -> StockMovementOut:
    return StockMovementOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        product_id=str(doc["product_id"]),
        product_name=doc["product_name"],
        sku=doc["sku"],
        change_qty=int(doc["change_qty"]),
        previous_stock=int(doc["previous_stock"]),
        new_stock=int(doc["new_stock"]),
        movement_type=MovementType(doc["movement_type"]),
        note=doc.get("note", ""),
        order_id=str(doc["order_id"]) if doc.get("order_id") else None,
        created_at=doc["created_at"],
    )


def serialize_order(doc: dict[str, Any]) -> OrderOut:
    items = [OrderItemOut(**item) for item in doc.get("items", [])]
    tax_amt = float(doc.get("tax_amount", 0.0))
    cgst = float(doc.get("cgst_amount", round(tax_amt / 2.0, 2)))
    sgst = float(doc.get("sgst_amount", round(tax_amt - cgst, 2)))
    return OrderOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        invoice_number=doc["invoice_number"],
        customer_name=doc.get("customer_name", "Walk-in Customer"),
        customer_phone=doc.get("customer_phone", ""),
        items=items,
        subtotal=float(doc["subtotal"]),
        gift_wrap_charge=float(doc.get("gift_wrap_charge", 0.0)),
        discount_amount=float(doc.get("discount_amount", 0.0)),
        tax_amount=tax_amt,
        cgst_amount=cgst,
        sgst_amount=sgst,
        total_amount=float(doc["total_amount"]),
        paid_amount=float(doc.get("paid_amount", doc["total_amount"])),
        due_amount=float(doc.get("due_amount", 0.0)),
        estimated_profit=float(doc.get("estimated_profit", 0.0)),
        payment_mode=PaymentMode(doc.get("payment_mode", PaymentMode.CASH.value)),
        status=OrderStatus(doc.get("status", OrderStatus.COMPLETED.value)),
        created_at=doc["created_at"],
    )
