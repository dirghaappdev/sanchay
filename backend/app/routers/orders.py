from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import KhataEntryType, MovementType, OrderCreate, OrderOut, OrderStatus, PaymentMode
from app.routers.customers import upsert_customer_from_order
from app.routers.products import record_stock_movement
from app.security import get_current_shop
from app.utils import parse_object_id, parse_utc_day_range, serialize_order, utc_now

router = APIRouter(prefix="/api/orders", tags=["Orders & Billing"])


def _generate_invoice_number(prefix: str) -> str:
    clean_prefix = (prefix or "SNC").strip().upper()
    stamp = utc_now().strftime("%Y%m%d-%H%M%S")
    suffix = uuid4().hex[:4].upper()
    return f"{clean_prefix}-{stamp}-{suffix}"


async def _rollback_deductions(
    db: AsyncIOMotorDatabase,
    shop_id: str,
    deducted: list[tuple[Any, int]],
) -> None:
    for product_oid, qty in deducted:
        await db.products.update_one(
            {"_id": product_oid, "shop_id": shop_id},
            {"$inc": {"stock_qty": qty}, "$set": {"updated_at": utc_now()}},
        )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> OrderOut:
    shop_id = str(shop["_id"])
    merged_quantities: dict[str, int] = {}
    for item in payload.items:
        merged_quantities[item.product_id] = merged_quantities.get(item.product_id, 0) + item.quantity

    deducted_records: list[tuple[Any, int]] = []
    line_items: list[dict[str, Any]] = []
    movement_snapshots: list[tuple[dict[str, Any], int, int, int]] = []
    subtotal = 0.0
    total_cost = 0.0

    for product_id, qty in merged_quantities.items():
        oid = parse_object_id(product_id, "product_id")
        updated_product = await db.products.find_one_and_update(
            {"_id": oid, "shop_id": shop_id, "is_active": True, "stock_qty": {"$gte": qty}},
            {"$inc": {"stock_qty": -qty}, "$set": {"updated_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        if not updated_product:
            await _rollback_deductions(db, shop_id, deducted_records)
            existing = await db.products.find_one({"_id": oid, "shop_id": shop_id})
            if not existing or not existing.get("is_active", True):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Active product not found: {product_id}",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock for '{existing['name']}'. Available: {existing['stock_qty']}, requested: {qty}",
            )

        deducted_records.append((oid, qty))
        new_stock = int(updated_product["stock_qty"])
        previous_stock = new_stock + qty
        unit_price = float(updated_product["selling_price"])
        cost_price = float(updated_product["cost_price"])
        line_total = round(unit_price * qty, 2)

        subtotal += line_total
        total_cost += cost_price * qty
        line_items.append(
            {
                "product_id": str(updated_product["_id"]),
                "sku": updated_product["sku"],
                "product_name": updated_product["name"],
                "hsn_code": updated_product.get("hsn_code", ""),
                "gst_percent": round(float(updated_product.get("gst_percent", 0.0)), 2),
                "tax_amount": 0.0,
                "quantity": qty,
                "unit_price": unit_price,
                "cost_price": cost_price,
                "line_total": line_total,
            }
        )
        movement_snapshots.append((updated_product, -qty, previous_stock, new_stock))

    subtotal = round(subtotal, 2)
    gift_wrap = round(payload.gift_wrap_charge, 2)
    discount = round(min(payload.discount_amount, subtotal + gift_wrap), 2)
    taxable_amount = max(subtotal + gift_wrap - discount, 0.0)
    has_item_gst = any(item["gst_percent"] > 0 for item in line_items)
    if payload.tax_percent is not None:
        tax_pct = payload.tax_percent
        tax_amount = round(taxable_amount * (tax_pct / 100.0), 2)
    elif has_item_gst and subtotal > 0:
        discount_ratio = max(0.0, (subtotal - min(discount, subtotal)) / subtotal)
        tax_amount = 0.0
        for item in line_items:
            item_tax = round(item["line_total"] * discount_ratio * (item["gst_percent"] / 100.0), 2)
            item["tax_amount"] = item_tax
            tax_amount += item_tax
        tax_amount = round(tax_amount, 2)
    else:
        tax_pct = float(shop.get("default_tax_percent", 0.0))
        tax_amount = round(taxable_amount * (tax_pct / 100.0), 2)
    cgst_amount = round(tax_amount / 2.0, 2)
    sgst_amount = round(tax_amount - cgst_amount, 2)
    total_amount = round(taxable_amount + tax_amount, 2)
    estimated_profit = round(taxable_amount - total_cost, 2)

    if payload.payment_mode == PaymentMode.CREDIT and payload.paid_amount is None:
        paid_amount = 0.0
    elif payload.paid_amount is not None:
        paid_amount = round(min(payload.paid_amount, total_amount), 2)
    else:
        paid_amount = total_amount
    due_amount = round(max(0.0, total_amount - paid_amount), 2)

    clean_cust_name = payload.customer_name.strip()
    clean_cust_phone = payload.customer_phone.strip()
    customer_id: str | None = None

    if payload.customer_id:
        cust_oid = parse_object_id(payload.customer_id, "customer_id")
        selected_customer = await db.customers.find_one({"_id": cust_oid, "shop_id": shop_id})
        if not selected_customer:
            await _rollback_deductions(db, shop_id, deducted_records)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected customer was not found.",
            )
        customer_id = str(selected_customer["_id"])
        clean_cust_name = clean_cust_name if (clean_cust_name and clean_cust_name.lower() != "walk-in customer") else selected_customer["name"]
        clean_cust_phone = clean_cust_phone or selected_customer.get("phone", "")
    else:
        is_walkin = (not clean_cust_phone) and (
            not clean_cust_name or clean_cust_name.lower() == "walk-in customer"
        )
        if due_amount > 0 and is_walkin:
            await _rollback_deductions(db, shop_id, deducted_records)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please select a customer or enter name/phone for Khata / Udhar bills.",
            )
        customer_id = await upsert_customer_from_order(
            db=db,
            shop_id=shop_id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
        )

    now = utc_now()
    order_doc = {
        "shop_id": shop_id,
        "customer_id": customer_id,
        "invoice_number": _generate_invoice_number(shop.get("invoice_prefix", "SNC")),
        "customer_name": clean_cust_name or "Walk-in Customer",
        "customer_phone": clean_cust_phone,
        "items": line_items,
        "subtotal": subtotal,
        "gift_wrap_charge": gift_wrap,
        "discount_amount": discount,
        "tax_amount": tax_amount,
        "cgst_amount": cgst_amount,
        "sgst_amount": sgst_amount,
        "total_amount": total_amount,
        "paid_amount": paid_amount,
        "due_amount": due_amount,
        "estimated_profit": estimated_profit,
        "payment_mode": payload.payment_mode.value,
        "status": OrderStatus.COMPLETED.value,
        "created_at": now,
    }

    res = await db.orders.insert_one(order_doc)
    order_doc["_id"] = res.inserted_id
    order_id_str = str(res.inserted_id)

    if due_amount > 0 and customer_id:
        await db.khata_transactions.insert_one(
            {
                "shop_id": shop_id,
                "customer_id": customer_id,
                "order_id": order_id_str,
                "invoice_number": order_doc["invoice_number"],
                "entry_type": KhataEntryType.CREDIT_BILL.value,
                "amount": due_amount,
                "signed_delta": due_amount,
                "payment_mode": payload.payment_mode.value,
                "note": f"Bill {order_doc['invoice_number']} added to Khata (Bill Total {total_amount:.2f})",
                "created_at": now,
            }
        )

    for product_doc, change_qty, prev_stock, new_stock in movement_snapshots:
        await record_stock_movement(
            db=db,
            shop_id=shop_id,
            product=product_doc,
            change_qty=change_qty,
            previous_stock=prev_stock,
            new_stock=new_stock,
            movement_type=MovementType.SALE,
            note=f"Bill {order_doc['invoice_number']}",
            order_id=order_id_str,
        )

    return serialize_order(order_doc)


@router.get("", response_model=list[OrderOut])
async def list_orders(
    date: str | None = Query(default=None, description="Filter by UTC date YYYY-MM-DD"),
    limit: int = Query(default=100, ge=1, le=500),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[OrderOut]:
    query: dict[str, Any] = {"shop_id": str(shop["_id"])}
    if date:
        _, start, end = parse_utc_day_range(date)
        query["created_at"] = {"$gte": start, "$lt": end}

    docs = await db.orders.find(query).sort("created_at", -1).to_list(length=limit)
    return [serialize_order(doc) for doc in docs]


@router.get("/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: str,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> OrderOut:
    oid = parse_object_id(order_id, "order_id")
    doc = await db.orders.find_one({"_id": oid, "shop_id": str(shop["_id"])})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return serialize_order(doc)


@router.post("/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(
    order_id: str,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> OrderOut:
    shop_id = str(shop["_id"])
    oid = parse_object_id(order_id, "order_id")
    updated_order = await db.orders.find_one_and_update(
        {"_id": oid, "shop_id": shop_id, "status": OrderStatus.COMPLETED.value},
        {"$set": {"status": OrderStatus.CANCELLED.value}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated_order:
        existing = await db.orders.find_one({"_id": oid, "shop_id": shop_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order is already cancelled",
        )

    for item in updated_order.get("items", []):
        p_oid = parse_object_id(item["product_id"], "product_id")
        qty = int(item["quantity"])
        restored = await db.products.find_one_and_update(
            {"_id": p_oid, "shop_id": shop_id},
            {"$inc": {"stock_qty": qty}, "$set": {"updated_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        if restored:
            new_stock = int(restored["stock_qty"])
            await record_stock_movement(
                db=db,
                shop_id=shop_id,
                product=restored,
                change_qty=qty,
                previous_stock=new_stock - qty,
                new_stock=new_stock,
                movement_type=MovementType.RETURN,
                note=f"Cancelled {updated_order['invoice_number']}",
                order_id=str(updated_order["_id"]),
            )

    due_to_reverse = round(float(updated_order.get("due_amount", 0.0)), 2)
    cust_id = updated_order.get("customer_id")
    if due_to_reverse > 0 and cust_id:
        await db.khata_transactions.insert_one(
            {
                "shop_id": shop_id,
                "customer_id": str(cust_id),
                "order_id": str(updated_order["_id"]),
                "invoice_number": updated_order["invoice_number"],
                "entry_type": KhataEntryType.CANCEL_REVERSAL.value,
                "amount": due_to_reverse,
                "signed_delta": -due_to_reverse,
                "payment_mode": PaymentMode.CREDIT.value,
                "note": f"Cancelled Bill {updated_order['invoice_number']}",
                "created_at": utc_now(),
            }
        )

    return serialize_order(updated_order)
