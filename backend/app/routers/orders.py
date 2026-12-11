from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import MovementType, OrderCreate, OrderOut, OrderStatus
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
    tax_pct = payload.tax_percent if payload.tax_percent is not None else float(shop.get("default_tax_percent", 0.0))
    tax_amount = round(taxable_amount * (tax_pct / 100.0), 2)
    total_amount = round(taxable_amount + tax_amount, 2)
    estimated_profit = round(taxable_amount - total_cost, 2)

    customer_id = await upsert_customer_from_order(
        db=db,
        shop_id=shop_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
    )

    order_doc = {
        "shop_id": shop_id,
        "customer_id": customer_id,
        "invoice_number": _generate_invoice_number(shop.get("invoice_prefix", "SNC")),
        "customer_name": payload.customer_name.strip() or "Walk-in Customer",
        "customer_phone": payload.customer_phone.strip(),
        "items": line_items,
        "subtotal": subtotal,
        "gift_wrap_charge": gift_wrap,
        "discount_amount": discount,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "estimated_profit": estimated_profit,
        "payment_mode": payload.payment_mode.value,
        "status": OrderStatus.COMPLETED.value,
        "created_at": utc_now(),
    }

    res = await db.orders.insert_one(order_doc)
    order_doc["_id"] = res.inserted_id
    order_id_str = str(res.inserted_id)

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

    return serialize_order(updated_order)
