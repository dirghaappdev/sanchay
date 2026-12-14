from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import (
    CampaignCreate,
    CampaignOut,
    CampaignRecipientOut,
    CustomerCreate,
    CustomerInsightsOut,
    CustomerOut,
    KhataEntryCreate,
    KhataEntryType,
    KhataTransactionOut,
    MonthlySpendPoint,
    OrderStatus,
    PaymentMode,
    RecurringProductOut,
)
from app.security import get_current_shop
from app.utils import parse_object_id, utc_now

router = APIRouter(prefix="/api", tags=["Customers & Notifications"])


async def upsert_customer_from_order(
    db: AsyncIOMotorDatabase,
    shop_id: str,
    customer_name: str,
    customer_phone: str,
) -> str | None:
    clean_name = customer_name.strip()
    clean_phone = customer_phone.strip()
    is_generic_walkin = (not clean_phone) and (
        not clean_name or clean_name.lower() == "walk-in customer"
    )
    if is_generic_walkin:
        return None

    display_name = clean_name or f"Customer {clean_phone}"
    name_lower = display_name.lower()
    now = utc_now()

    existing = None
    if clean_phone:
        existing = await db.customers.find_one({"shop_id": shop_id, "phone": clean_phone})
    if not existing:
        existing = await db.customers.find_one({"shop_id": shop_id, "name_lower": name_lower})

    if existing:
        updates: dict[str, Any] = {"updated_at": now}
        if clean_name and clean_name.lower() != "walk-in customer":
            updates["name"] = display_name
            updates["name_lower"] = name_lower
        if clean_phone and not existing.get("phone"):
            updates["phone"] = clean_phone
        await db.customers.update_one({"_id": existing["_id"]}, {"$set": updates})
        return str(existing["_id"])

    doc = {
        "shop_id": shop_id,
        "name": display_name,
        "name_lower": name_lower,
        "phone": clean_phone,
        "notes": "",
        "created_at": now,
        "updated_at": now,
    }
    res = await db.customers.insert_one(doc)
    return str(res.inserted_id)


def _order_matches_customer(order: dict[str, Any], customer: dict[str, Any]) -> bool:
    if order.get("customer_id") and str(order["customer_id"]) == str(customer["_id"]):
        return True
    cust_phone = (customer.get("phone") or "").strip()
    order_phone = (order.get("customer_phone") or "").strip()
    if cust_phone and order_phone and cust_phone == order_phone:
        return True
    cust_name_lower = (customer.get("name_lower") or customer.get("name", "").lower()).strip()
    order_name_lower = (order.get("customer_name") or "").strip().lower()
    return bool(cust_name_lower and order_name_lower == cust_name_lower and cust_name_lower != "walk-in customer")


def _serialize_khata_tx(doc: dict[str, Any]) -> KhataTransactionOut:
    return KhataTransactionOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        customer_id=str(doc["customer_id"]),
        order_id=str(doc["order_id"]) if doc.get("order_id") else None,
        invoice_number=doc.get("invoice_number", ""),
        entry_type=KhataEntryType(doc["entry_type"]),
        amount=round(float(doc["amount"]), 2),
        signed_delta=round(float(doc["signed_delta"]), 2),
        payment_mode=PaymentMode(doc.get("payment_mode", PaymentMode.CASH.value)),
        note=doc.get("note", ""),
        created_at=doc["created_at"],
    )


def _compute_khata_balance(customer_id: str, khata_docs: list[dict[str, Any]]) -> float:
    return round(
        sum(float(tx.get("signed_delta", 0.0)) for tx in khata_docs if str(tx.get("customer_id")) == customer_id),
        2,
    )


def _build_customer_summary(
    customer: dict[str, Any],
    shop_orders: list[dict[str, Any]],
    khata_docs: list[dict[str, Any]] | None = None,
) -> CustomerOut:
    this_month = utc_now().strftime("%Y-%m")
    matched = [
        o
        for o in shop_orders
        if o.get("status") == OrderStatus.COMPLETED.value and _order_matches_customer(o, customer)
    ]
    total_spent = round(sum(float(o["total_amount"]) for o in matched), 2)
    this_month_spent = 0.0
    last_order_at: datetime | None = None
    for o in matched:
        created: datetime = o["created_at"]
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created.astimezone(timezone.utc).strftime("%Y-%m") == this_month:
            this_month_spent += float(o["total_amount"])
        if last_order_at is None or created > last_order_at:
            last_order_at = created

    cust_id = str(customer["_id"])
    khata_balance = _compute_khata_balance(cust_id, khata_docs or [])
    return CustomerOut(
        id=cust_id,
        shop_id=str(customer["shop_id"]),
        name=customer["name"],
        phone=customer.get("phone", ""),
        notes=customer.get("notes", ""),
        total_orders=len(matched),
        total_spent=total_spent,
        this_month_spent=round(this_month_spent, 2),
        khata_balance=khata_balance,
        last_order_at=last_order_at,
        created_at=customer["created_at"],
    )


@router.get("/customers", response_model=list[CustomerOut])
async def list_customers(
    search: str | None = Query(default=None),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[CustomerOut]:
    shop_id = str(shop["_id"])
    customers = await db.customers.find({"shop_id": shop_id}).sort("name", 1).to_list(length=1000)
    orders = await db.orders.find({"shop_id": shop_id, "status": OrderStatus.COMPLETED.value}).to_list(length=5000)
    khata_docs = await db.khata_transactions.find({"shop_id": shop_id}).to_list(length=10000)

    term = (search or "").strip().lower()
    result = []
    for c in customers:
        if term and term not in c["name"].lower() and term not in c.get("phone", "").lower():
            continue
        result.append(_build_customer_summary(c, orders, khata_docs))
    result.sort(key=lambda row: (row.khata_balance > 0, row.khata_balance, row.total_spent, row.total_orders), reverse=True)
    return result


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
async def create_or_update_customer(
    payload: CustomerCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CustomerOut:
    shop_id = str(shop["_id"])
    now = utc_now()
    clean_name = payload.name.strip()
    clean_phone = payload.phone.strip()

    existing = None
    if clean_phone:
        existing = await db.customers.find_one({"shop_id": shop_id, "phone": clean_phone})
    if not existing:
        existing = await db.customers.find_one({"shop_id": shop_id, "name_lower": clean_name.lower()})

    if existing:
        updated = await db.customers.find_one_and_update(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "name": clean_name,
                    "name_lower": clean_name.lower(),
                    "phone": clean_phone or existing.get("phone", ""),
                    "notes": payload.notes.strip(),
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        orders = await db.orders.find({"shop_id": shop_id, "status": OrderStatus.COMPLETED.value}).to_list(length=5000)
        khata_docs = await db.khata_transactions.find({"shop_id": shop_id, "customer_id": str(existing["_id"])}).to_list(length=1000)
        return _build_customer_summary(updated, orders, khata_docs)

    doc = {
        "shop_id": shop_id,
        "name": clean_name,
        "name_lower": clean_name.lower(),
        "phone": clean_phone,
        "notes": payload.notes.strip(),
        "created_at": now,
        "updated_at": now,
    }
    res = await db.customers.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _build_customer_summary(doc, [])


@router.get("/customers/{customer_id}/insights", response_model=CustomerInsightsOut)
async def get_customer_insights(
    customer_id: str,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CustomerInsightsOut:
    shop_id = str(shop["_id"])
    oid = parse_object_id(customer_id, "customer_id")
    customer = await db.customers.find_one({"_id": oid, "shop_id": shop_id})
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    all_orders = await db.orders.find(
        {"shop_id": shop_id, "status": OrderStatus.COMPLETED.value}
    ).sort("created_at", -1).to_list(length=5000)
    matched = [o for o in all_orders if _order_matches_customer(o, customer)]

    product_stats: dict[str, dict[str, Any]] = {}
    monthly_stats: dict[str, dict[str, Any]] = {}

    for order in matched:
        created: datetime = order["created_at"]
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        month_key = created.astimezone(timezone.utc).strftime("%Y-%m")
        if month_key not in monthly_stats:
            monthly_stats[month_key] = {"orders_count": 0, "total_spent": 0.0}
        monthly_stats[month_key]["orders_count"] += 1
        monthly_stats[month_key]["total_spent"] += float(order["total_amount"])

        seen_in_order: set[str] = set()
        for item in order.get("items", []):
            pid = item["product_id"]
            if pid not in product_stats:
                product_stats[pid] = {
                    "product_id": pid,
                    "sku": item.get("sku", ""),
                    "product_name": item.get("product_name", "Item"),
                    "times_ordered": 0,
                    "total_units": 0,
                    "total_spent": 0.0,
                    "last_bought_at": created,
                }
            product_stats[pid]["total_units"] += int(item["quantity"])
            product_stats[pid]["total_spent"] += float(item["line_total"])
            if created > product_stats[pid]["last_bought_at"]:
                product_stats[pid]["last_bought_at"] = created
            if pid not in seen_in_order:
                product_stats[pid]["times_ordered"] += 1
                seen_in_order.add(pid)

    recurring = [
        RecurringProductOut(
            product_id=row["product_id"],
            sku=row["sku"],
            product_name=row["product_name"],
            times_ordered=row["times_ordered"],
            total_units=row["total_units"],
            total_spent=round(row["total_spent"], 2),
            last_bought_at=row["last_bought_at"],
        )
        for row in sorted(
            product_stats.values(),
            key=lambda r: (r["times_ordered"], r["total_units"]),
            reverse=True,
        )
    ]

    monthly = [
        MonthlySpendPoint(
            month=month_key,
            orders_count=vals["orders_count"],
            total_spent=round(vals["total_spent"], 2),
        )
        for month_key, vals in sorted(monthly_stats.items(), reverse=True)
    ]

    khata_docs = (
        await db.khata_transactions.find({"shop_id": shop_id, "customer_id": customer_id})
        .sort("created_at", -1)
        .to_list(length=100)
    )
    khata_balance = _compute_khata_balance(customer_id, khata_docs)
    khata_history = [_serialize_khata_tx(tx) for tx in khata_docs[:50]]

    return CustomerInsightsOut(
        customer=_build_customer_summary(customer, matched, khata_docs),
        recurring_products=recurring,
        monthly_buying=monthly,
        khata_balance=khata_balance,
        khata_history=khata_history,
    )


@router.post("/customers/{customer_id}/khata", response_model=CustomerInsightsOut, status_code=status.HTTP_201_CREATED)
async def record_khata_entry(
    customer_id: str,
    payload: KhataEntryCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CustomerInsightsOut:
    shop_id = str(shop["_id"])
    oid = parse_object_id(customer_id, "customer_id")
    customer = await db.customers.find_one({"_id": oid, "shop_id": shop_id})
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    amt = round(payload.amount, 2)
    signed_delta = -amt if payload.entry_type == "PAYMENT" else amt
    default_note = "Payment received (Jama)" if payload.entry_type == "PAYMENT" else "Manual Udhar added"

    await db.khata_transactions.insert_one(
        {
            "shop_id": shop_id,
            "customer_id": customer_id,
            "order_id": None,
            "invoice_number": "",
            "entry_type": payload.entry_type,
            "amount": amt,
            "signed_delta": signed_delta,
            "payment_mode": payload.payment_mode.value,
            "note": payload.note.strip() or default_note,
            "created_at": utc_now(),
        }
    )
    return await get_customer_insights(customer_id=customer_id, shop=shop, db=db)


@router.get("/notifications", response_model=list[CampaignOut])
async def list_notifications(
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[CampaignOut]:
    docs = await db.campaigns.find({"shop_id": str(shop["_id"])}).sort("created_at", -1).to_list(length=100)
    return [
        CampaignOut(
            id=str(doc["_id"]),
            shop_id=str(doc["shop_id"]),
            title=doc["title"],
            message=doc["message"],
            promo_code=doc.get("promo_code", ""),
            recipients_count=int(doc.get("recipients_count", 0)),
            recipients=[CampaignRecipientOut(**r) for r in doc.get("recipients", [])],
            created_at=doc["created_at"],
        )
        for doc in docs
    ]


@router.post("/notifications", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
async def create_sale_notification(
    payload: CampaignCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CampaignOut:
    shop_id = str(shop["_id"])
    customers = await db.customers.find({"shop_id": shop_id}).sort("name", 1).to_list(length=2000)
    recipients = [
        {
            "customer_id": str(c["_id"]),
            "name": c["name"],
            "phone": c.get("phone", ""),
        }
        for c in customers
        if c.get("phone")
    ]
    doc = {
        "shop_id": shop_id,
        "title": payload.title.strip(),
        "message": payload.message.strip(),
        "promo_code": payload.promo_code.strip().upper(),
        "recipients_count": len(recipients),
        "recipients": recipients,
        "created_at": utc_now(),
    }
    res = await db.campaigns.insert_one(doc)
    doc["_id"] = res.inserted_id
    return CampaignOut(
        id=str(doc["_id"]),
        shop_id=shop_id,
        title=doc["title"],
        message=doc["message"],
        promo_code=doc["promo_code"],
        recipients_count=doc["recipients_count"],
        recipients=[CampaignRecipientOut(**r) for r in recipients],
        created_at=doc["created_at"],
    )
