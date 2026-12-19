from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import (
    CashClosingCreate,
    CashClosingOut,
    CashRegisterSummaryOut,
    ExpenseCreate,
    ExpenseOut,
    KhataEntryType,
    MovementType,
    OrderStatus,
    PaymentMode,
    PurchaseCreate,
    PurchaseOut,
    PurchasePaymentCreate,
)
from app.routers.products import record_stock_movement
from app.security import get_current_shop
from app.utils import parse_object_id, parse_utc_day_range, utc_now

router = APIRouter(prefix="/api/finance", tags=["Expenses, Galla & Suppliers"])


def _serialize_expense(doc: dict[str, Any]) -> ExpenseOut:
    return ExpenseOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        title=doc["title"],
        category=doc.get("category", "Shop Expense"),
        amount=round(float(doc["amount"]), 2),
        payment_mode=PaymentMode(doc.get("payment_mode", PaymentMode.CASH.value)),
        note=doc.get("note", ""),
        created_at=doc["created_at"],
    )


def _serialize_closing(doc: dict[str, Any]) -> CashClosingOut:
    return CashClosingOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        date=doc["date"],
        opening_cash=round(float(doc.get("opening_cash", 0.0)), 2),
        cash_sales=round(float(doc.get("cash_sales", 0.0)), 2),
        khata_cash_received=round(float(doc.get("khata_cash_received", 0.0)), 2),
        cash_expenses=round(float(doc.get("cash_expenses", 0.0)), 2),
        expected_cash=round(float(doc.get("expected_cash", 0.0)), 2),
        actual_cash_counted=round(float(doc.get("actual_cash_counted", 0.0)), 2),
        difference=round(float(doc.get("difference", 0.0)), 2),
        note=doc.get("note", ""),
        created_at=doc["created_at"],
    )


def _serialize_purchase(doc: dict[str, Any]) -> PurchaseOut:
    total = round(float(doc["total_amount"]), 2)
    paid = round(float(doc.get("paid_amount", 0.0)), 2)
    return PurchaseOut(
        id=str(doc["_id"]),
        shop_id=str(doc["shop_id"]),
        supplier_name=doc["supplier_name"],
        supplier_phone=doc.get("supplier_phone", ""),
        invoice_number=doc.get("invoice_number", ""),
        product_id=str(doc["product_id"]) if doc.get("product_id") else None,
        restock_qty=int(doc.get("restock_qty", 0)),
        items_summary=doc.get("items_summary", ""),
        total_amount=total,
        paid_amount=paid,
        due_amount=round(max(0.0, total - paid), 2),
        payment_mode=PaymentMode(doc.get("payment_mode", PaymentMode.CASH.value)),
        note=doc.get("note", ""),
        created_at=doc["created_at"],
    )


@router.get("/expenses", response_model=list[ExpenseOut])
async def list_expenses(
    date: str | None = Query(default=None, description="Optional UTC date YYYY-MM-DD"),
    limit: int = Query(default=100, ge=1, le=500),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ExpenseOut]:
    query: dict[str, Any] = {"shop_id": str(shop["_id"]), "is_active": True}
    if date:
        _, start, end = parse_utc_day_range(date)
        query["created_at"] = {"$gte": start, "$lt": end}
    docs = await db.expenses.find(query).sort("created_at", -1).to_list(length=limit)
    return [_serialize_expense(d) for d in docs]


@router.post("/expenses", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
async def create_expense(
    payload: ExpenseCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ExpenseOut:
    doc = {
        "shop_id": str(shop["_id"]),
        "title": payload.title.strip(),
        "category": payload.category.strip() or "Shop Expense",
        "amount": round(payload.amount, 2),
        "payment_mode": payload.payment_mode.value,
        "note": payload.note.strip(),
        "is_active": True,
        "created_at": utc_now(),
    }
    res = await db.expenses.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_expense(doc)


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_200_OK)
async def delete_expense(
    expense_id: str,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, str]:
    oid = parse_object_id(expense_id, "expense_id")
    deleted = await db.expenses.find_one_and_update(
        {"_id": oid, "shop_id": str(shop["_id"]), "is_active": True},
        {"$set": {"is_active": False}},
        return_document=ReturnDocument.AFTER,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return {"status": "deleted"}


@router.get("/register", response_model=CashRegisterSummaryOut)
async def get_cash_register(
    date: str | None = Query(default=None),
    opening_cash: float | None = Query(default=None, ge=0),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CashRegisterSummaryOut:
    shop_id = str(shop["_id"])
    date_label, start, end = parse_utc_day_range(date)

    orders = await db.orders.find(
        {"shop_id": shop_id, "created_at": {"$gte": start, "$lt": end}, "status": OrderStatus.COMPLETED.value}
    ).to_list(length=2000)

    cash_sales = 0.0
    upi_sales = 0.0
    card_sales = 0.0
    credit_sales = 0.0
    gross_profit = 0.0
    for o in orders:
        paid = float(o.get("paid_amount", o.get("total_amount", 0.0)))
        due = float(o.get("due_amount", 0.0))
        pm = o.get("payment_mode", PaymentMode.CASH.value)
        if pm == PaymentMode.UPI.value:
            upi_sales += paid
        elif pm == PaymentMode.CARD.value:
            card_sales += paid
        elif pm == PaymentMode.CASH.value:
            cash_sales += paid
        credit_sales += due
        gross_profit += float(o.get("estimated_profit", 0.0))

    khata_docs = await db.khata_transactions.find(
        {
            "shop_id": shop_id,
            "created_at": {"$gte": start, "$lt": end},
            "entry_type": KhataEntryType.PAYMENT.value,
        }
    ).to_list(length=2000)

    khata_cash = sum(float(k.get("amount", 0.0)) for k in khata_docs if k.get("payment_mode", "CASH") == "CASH")
    khata_upi = sum(float(k.get("amount", 0.0)) for k in khata_docs if k.get("payment_mode", "CASH") != "CASH")

    expenses = await db.expenses.find(
        {"shop_id": shop_id, "is_active": True, "created_at": {"$gte": start, "$lt": end}}
    ).to_list(length=1000)
    total_expenses = sum(float(e.get("amount", 0.0)) for e in expenses)
    cash_expenses = sum(float(e.get("amount", 0.0)) for e in expenses if e.get("payment_mode", "CASH") == "CASH")

    today_closing_doc = await db.cash_closings.find_one({"shop_id": shop_id, "date": date_label})
    if opening_cash is not None:
        effective_opening = round(opening_cash, 2)
    elif today_closing_doc:
        effective_opening = round(float(today_closing_doc.get("opening_cash", 0.0)), 2)
    else:
        prev_closings = (
            await db.cash_closings.find({"shop_id": shop_id, "date": {"$lt": date_label}})
            .sort("date", -1)
            .to_list(length=1)
        )
        effective_opening = round(float(prev_closings[0].get("actual_cash_counted", 0.0)), 2) if prev_closings else 0.0

    expected_cash = round(effective_opening + cash_sales + khata_cash - cash_expenses, 2)

    return CashRegisterSummaryOut(
        date=date_label,
        opening_cash=effective_opening,
        cash_sales=round(cash_sales, 2),
        upi_sales=round(upi_sales, 2),
        card_sales=round(card_sales, 2),
        credit_sales=round(credit_sales, 2),
        khata_cash_received=round(khata_cash, 2),
        khata_upi_received=round(khata_upi, 2),
        total_expenses=round(total_expenses, 2),
        cash_expenses=round(cash_expenses, 2),
        gross_profit=round(gross_profit, 2),
        net_profit=round(gross_profit - total_expenses, 2),
        expected_cash_in_drawer=expected_cash,
        today_closing=_serialize_closing(today_closing_doc) if today_closing_doc else None,
    )


@router.post("/register/close", response_model=CashClosingOut, status_code=status.HTTP_201_CREATED)
async def close_cash_register(
    payload: CashClosingCreate,
    date: str | None = Query(default=None),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> CashClosingOut:
    summary = await get_cash_register(date=date, opening_cash=payload.opening_cash, shop=shop, db=db)
    shop_id = str(shop["_id"])
    now = utc_now()
    actual = round(payload.actual_cash_counted, 2)
    diff = round(actual - summary.expected_cash_in_drawer, 2)

    existing = await db.cash_closings.find_one({"shop_id": shop_id, "date": summary.date})
    doc = {
        "shop_id": shop_id,
        "date": summary.date,
        "opening_cash": summary.opening_cash,
        "cash_sales": summary.cash_sales,
        "khata_cash_received": summary.khata_cash_received,
        "cash_expenses": summary.cash_expenses,
        "expected_cash": summary.expected_cash_in_drawer,
        "actual_cash_counted": actual,
        "difference": diff,
        "note": payload.note.strip(),
        "created_at": existing["created_at"] if existing else now,
    }
    if existing:
        updated = await db.cash_closings.find_one_and_update(
            {"_id": existing["_id"]},
            {"$set": doc},
            return_document=ReturnDocument.AFTER,
        )
        return _serialize_closing(updated)

    res = await db.cash_closings.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_closing(doc)


@router.get("/purchases", response_model=list[PurchaseOut])
async def list_purchases(
    limit: int = Query(default=100, ge=1, le=500),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[PurchaseOut]:
    docs = await db.purchases.find({"shop_id": str(shop["_id"])}).sort("created_at", -1).to_list(length=limit)
    return [_serialize_purchase(d) for d in docs]


@router.post("/purchases", response_model=PurchaseOut, status_code=status.HTTP_201_CREATED)
async def create_purchase(
    payload: PurchaseCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> PurchaseOut:
    shop_id = str(shop["_id"])
    summary_text = payload.items_summary.strip()
    now = utc_now()

    if payload.product_id:
        p_oid = parse_object_id(payload.product_id, "product_id")
        prod = await db.products.find_one({"_id": p_oid, "shop_id": shop_id, "is_active": True})
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked product not found")
        if payload.restock_qty > 0:
            prev_stock = int(prod.get("stock_qty", 0))
            updated_prod = await db.products.find_one_and_update(
                {"_id": p_oid, "shop_id": shop_id},
                {"$inc": {"stock_qty": payload.restock_qty}, "$set": {"updated_at": now}},
                return_document=ReturnDocument.AFTER,
            )
            await record_stock_movement(
                db=db,
                shop_id=shop_id,
                product=updated_prod,
                change_qty=payload.restock_qty,
                previous_stock=prev_stock,
                new_stock=int(updated_prod["stock_qty"]),
                movement_type=MovementType.RESTOCK,
                note=f"Supplier: {payload.supplier_name.strip()} ({payload.invoice_number.strip() or 'Bill'})",
            )
        if not summary_text:
            summary_text = f"{prod['name']} (+{payload.restock_qty} {prod.get('unit', 'pcs')})"

    total = round(payload.total_amount, 2)
    paid = round(min(total, payload.paid_amount), 2)
    doc = {
        "shop_id": shop_id,
        "supplier_name": payload.supplier_name.strip(),
        "supplier_phone": payload.supplier_phone.strip(),
        "invoice_number": payload.invoice_number.strip().upper(),
        "product_id": payload.product_id,
        "restock_qty": payload.restock_qty,
        "items_summary": summary_text or "Wholesale stock purchase",
        "total_amount": total,
        "paid_amount": paid,
        "payment_mode": payload.payment_mode.value,
        "note": payload.note.strip(),
        "created_at": now,
    }
    res = await db.purchases.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_purchase(doc)


@router.post("/purchases/{purchase_id}/pay", response_model=PurchaseOut)
async def pay_supplier_due(
    purchase_id: str,
    payload: PurchasePaymentCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> PurchaseOut:
    oid = parse_object_id(purchase_id, "purchase_id")
    shop_id = str(shop["_id"])
    doc = await db.purchases.find_one({"_id": oid, "shop_id": shop_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier purchase not found")

    total = round(float(doc["total_amount"]), 2)
    prev_paid = round(float(doc.get("paid_amount", 0.0)), 2)
    remaining = max(0.0, total - prev_paid)
    if remaining <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier bill is already fully paid.")
    pay_amt = round(min(remaining, payload.amount), 2)
    new_paid = round(prev_paid + pay_amt, 2)
    note_add = payload.note.strip() or f"Paid {pay_amt:.0f} ({payload.payment_mode.value})"
    prev_note = doc.get("note", "").strip()
    merged_note = f"{prev_note} | {note_add}".strip(" |")

    updated = await db.purchases.find_one_and_update(
        {"_id": oid, "shop_id": shop_id},
        {"$set": {"paid_amount": new_paid, "note": merged_note}},
        return_document=ReturnDocument.AFTER,
    )
    return _serialize_purchase(updated)
