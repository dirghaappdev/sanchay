from difflib import SequenceMatcher
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import (
    AssistantCommandOut,
    AssistantCommandRequest,
    KhataEntryCreate,
    MovementType,
    OrderCreate,
    OrderItemIn,
    PaymentMode,
)
from app.routers.analytics import get_dashboard
from app.routers.customers import _build_customer_summary, record_khata_entry
from app.routers.orders import create_order
from app.routers.products import record_stock_movement
from app.security import get_current_shop
from app.utils import serialize_product, utc_now

router = APIRouter(prefix="/api/assistant", tags=["Sanchay AI Assistant"])

_WORD_NUMBERS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "ek": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "four": 4,
    "char": 4,
    "five": 5,
    "paanch": 5,
    "panch": 5,
    "six": 6,
    "chhe": 6,
    "seven": 7,
    "saat": 7,
    "eight": 8,
    "aath": 8,
    "nine": 9,
    "nau": 9,
    "ten": 10,
    "das": 10,
    "fifteen": 15,
    "pandrah": 15,
    "twenty": 20,
    "bees": 20,
    "thirty": 30,
    "tees": 30,
    "fifty": 50,
    "pachas": 50,
    "hundred": 100,
    "sau": 100,
}

_STOP_WORDS = {
    "add",
    "restock",
    "increase",
    "plus",
    "badhao",
    "aaya",
    "reduce",
    "remove",
    "decrease",
    "deduct",
    "minus",
    "kam",
    "ghatao",
    "damage",
    "damaged",
    "set",
    "stock",
    "inventory",
    "price",
    "rate",
    "selling",
    "to",
    "of",
    "by",
    "in",
    "from",
    "for",
    "the",
    "a",
    "an",
    "me",
    "mein",
    "ko",
    "ka",
    "ki",
    "karo",
    "kardo",
    "pcs",
    "pc",
    "pieces",
    "piece",
    "unit",
    "units",
    "pack",
    "packs",
    "strip",
    "strips",
    "bill",
    "invoice",
    "create",
    "issue",
    "make",
    "generate",
    "sell",
    "order",
    "cash",
    "upi",
    "card",
    "credit",
    "khata",
    "udhar",
    "paid",
    "pay",
    "rupees",
    "rs",
    "please",
    "plz",
    "update",
    "change",
    "new",
    "customer",
    "via",
    "on",
    "with",
}


def _normalize_command(text: str) -> str:
    cleaned = re.sub(r"[₹]", " ", text.strip())
    tokens = re.findall(r"[a-zA-Z0-9.+_-]+", cleaned.lower())
    normalized: list[str] = []
    for tok in tokens:
        if tok in _WORD_NUMBERS:
            normalized.append(str(_WORD_NUMBERS[tok]))
        else:
            normalized.append(tok)
    return " ".join(normalized)


def _match_product(fragment: str, products: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    frag_tokens = [tok for tok in re.findall(r"[a-z0-9]+", fragment.lower()) if tok not in _STOP_WORDS and not tok.isdigit()]
    clean_frag = " ".join(frag_tokens).strip()
    if not clean_frag or not products:
        return None, 0.0

    best_doc: dict[str, Any] | None = None
    best_score = 0.0
    for prod in products:
        name = (prod.get("name") or "").lower()
        brand = (prod.get("brand") or "").lower()
        variant = (prod.get("variant") or "").lower()
        sku = (prod.get("sku") or "").lower()
        combined = " ".join(part for part in [name, brand, variant, sku] if part).strip()
        if clean_frag == name or clean_frag == sku:
            return prod, 1.0

        score = 0.0
        if clean_frag in name:
            score = max(score, 0.90)
        elif name in clean_frag and len(name) >= 3:
            score = max(score, 0.86)
        elif clean_frag in combined:
            score = max(score, 0.78)

        prod_tokens = set(re.findall(r"[a-z0-9]+", combined))
        if frag_tokens and prod_tokens:
            overlap = sum(1 for t in frag_tokens if t in prod_tokens or any(t in pt or pt in t for pt in prod_tokens if len(pt) >= 3))
            token_ratio = overlap / len(frag_tokens)
            score = max(score, token_ratio * 0.85)

        seq_ratio = SequenceMatcher(None, clean_frag, name).ratio()
        score = max(score, seq_ratio * 0.82)

        if score > best_score:
            best_score = score
            best_doc = prod

    if best_score < 0.44:
        return None, best_score
    return best_doc, best_score


def _match_customer(text: str, customers: list[dict[str, Any]]) -> dict[str, Any] | None:
    lowered = text.lower()
    phone_digits = re.findall(r"\b\d{10}\b", lowered)
    if phone_digits:
        for cust in customers:
            if cust.get("phone") == phone_digits[0]:
                return cust

    best: dict[str, Any] | None = None
    best_score = 0.0
    for cust in customers:
        cname = (cust.get("name") or "").strip()
        if not cname:
            continue
        clow = cname.lower()
        if re.search(rf"\b{re.escape(clow)}\b", lowered):
            return cust
        for part in clow.split():
            if len(part) >= 3 and re.search(rf"\b{re.escape(part)}\b", lowered):
                score = len(part) / max(len(clow), 1) + 0.5
                if score > best_score:
                    best_score = score
                    best = cust
    return best


def _extract_customer_details(raw_norm: str, customers: list[dict[str, Any]]) -> tuple[str | None, str, str]:
    matched_cust = _match_customer(raw_norm, customers)
    phone_matches = re.findall(r"\b(\d{10})\b", raw_norm)
    phone = phone_matches[0] if phone_matches else (matched_cust.get("phone", "") if matched_cust else "")

    name = matched_cust["name"] if matched_cust else ""
    if not name:
        m_cust = re.search(
            r"\b(?:for|customer|client|buyer|to)\s+([a-z][a-z]+(?:\s+[a-z][a-z]+)?)(?=\s+(?:via|by|on|in|paid|pay|cash|upi|card|credit|khata|udhar|\d)|$)",
            raw_norm,
        )
        if m_cust:
            candidate = " ".join(w for w in m_cust.group(1).split() if w not in _STOP_WORDS)
            if len(candidate) >= 2:
                name = candidate.title()

    if not name:
        m_khata_owner = re.search(r"\bto\s+([a-z][a-z]+)(?:'s)?\s+khata\b", raw_norm)
        if m_khata_owner and m_khata_owner.group(1) not in _STOP_WORDS:
            name = m_khata_owner.group(1).title()

    return (str(matched_cust["_id"]) if matched_cust else None), name, phone


def _extract_bill_items(raw_norm: str, products: list[dict[str, Any]], matched_cust_name: str) -> tuple[list[OrderItemIn], list[str]]:
    cleaned = raw_norm
    cleaned = re.sub(r"\b\d{10}\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:paid|jama|discount)\s+\d+(?:\.\d+)?\b", " ", cleaned)
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:paid|rupees|rs)\b", " ", cleaned)
    if matched_cust_name:
        for tok in matched_cust_name.lower().split():
            if len(tok) >= 2:
                cleaned = re.sub(rf"\b(?:for|to|customer)\s+{re.escape(tok)}\b", " ", cleaned)
                cleaned = re.sub(rf"\b{re.escape(tok)}\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:to\s+)?[a-z]+\s+khata\b", " ", cleaned)

    segments = [s.strip() for s in re.split(r"\s*(?:,|\band\b|\baur\b|\+)\s*", cleaned) if s.strip()]
    qty_map: dict[str, int] = {}
    name_map: dict[str, str] = {}

    for seg in segments:
        nums = re.findall(r"\b(\d+)\b", seg)
        qty = int(nums[0]) if nums else 1
        qty = max(1, min(qty, 5000))
        prod, _ = _match_product(seg, products)
        if prod:
            pid = str(prod["_id"])
            qty_map[pid] = qty_map.get(pid, 0) + qty
            name_map[pid] = prod["name"]

    items = [OrderItemIn(product_id=pid, quantity=q) for pid, q in qty_map.items()]
    labels = [f"{q} × {name_map[pid]}" for pid, q in qty_map.items()]
    return items, labels


@router.post("/command", response_model=AssistantCommandOut)
async def execute_assistant_command(
    payload: AssistantCommandRequest,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AssistantCommandOut:
    raw = payload.command.strip()
    norm = _normalize_command(raw)
    cur = shop.get("currency_symbol", "₹")
    shop_id = str(shop["_id"])

    if re.search(r"\b(help|what can you do|commands|guide|examples)\b", norm):
        return AssistantCommandOut(
            intent="HELP",
            reply=(
                "You can speak or type shop instructions like: "
                "\"Add 20 Matte Lipstick to stock\", "
                "\"Create bill for 2 Lipstick and 1 Perfume for Priya via UPI\", "
                "\"Add bill of 2 Kajal to Ramesh khata\", "
                "\"Ramesh paid 200 khata\", or \"Show today's daily analytics\"."
            ),
            spoken_reply="Try saying add 20 items to stock, create bill for a customer, or show daily analytics.",
            suggestions=[
                "Show today's daily analytics",
                "Show low stock items",
                "Add 10 stock",
                "Create bill",
            ],
        )

    # 1. Explicit navigation requests
    nav_only_match = re.fullmatch(
        r"(?:open|go to|show|view|switch to)\s+(home|dashboard|stock|inventory|bill|billing|orders|customers|khata|reports|analytics)",
        norm,
    )
    if nav_only_match:
        target = nav_only_match.group(1)
        tab_map = {
            "home": "home",
            "dashboard": "home",
            "stock": "stock",
            "inventory": "stock",
            "bill": "bill",
            "billing": "bill",
            "orders": "bill",
            "customers": "customers",
            "khata": "customers",
            "reports": "reports",
            "analytics": "reports",
        }
        chosen = tab_map[target]
        return AssistantCommandOut(
            intent="NAVIGATE",
            reply=f"Opened the {chosen.title()} screen.",
            spoken_reply=f"Opened {chosen}.",
            navigate_tab=chosen,
        )

    # 2. Low-stock inquiry
    if re.search(r"\b(low stock|out of stock|reorder|need restock|kam saman|khatam)\b", norm):
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        low_list = dash.low_stock_products
        if not low_list:
            return AssistantCommandOut(
                intent="LOW_STOCK",
                reply="Great news! All products are currently above their low-stock threshold.",
                spoken_reply="All products are well stocked.",
                navigate_tab="stock",
                analytics=dash,
            )
        preview = ", ".join(f"{p.name} ({p.stock_qty} {p.unit} left)" for p in low_list[:5])
        more = f" and {len(low_list) - 5} more." if len(low_list) > 5 else "."
        return AssistantCommandOut(
            intent="LOW_STOCK",
            reply=f"{len(low_list)} low-stock item(s): {preview}{more}",
            spoken_reply=f"You have {len(low_list)} low stock items including {low_list[0].name}.",
            navigate_tab="stock",
            analytics=dash,
            suggestions=[f"Add 15 {low_list[0].name} to stock"],
        )

    # 3. Daily analytics / sales / profit / demanding products
    if re.search(
        r"\b(analytics|daily|summary|sales|bikri|revenue|profit|munafa|demanding|top selling|today|report|reports)\b",
        norm,
    ) and not re.search(r"\b(bill|sell|invoice|add|restock|reduce|remove)\b", norm):
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        s = dash.daily_summary
        top_part = ""
        if dash.top_demanding_products:
            top = dash.top_demanding_products[0]
            top_part = f" Top demanding item: {top.product_name} ({top.units_sold} sold)."
        reply = (
            f"Today's Summary ({s.date}): {s.total_orders} bill(s), "
            f"Revenue {cur}{s.total_revenue:.0f}, Estimated Profit +{cur}{s.estimated_profit:.0f}, "
            f"Units sold: {s.total_units_sold}, Low stock items: {s.low_stock_products_count}.{top_part}"
        )
        return AssistantCommandOut(
            intent="DAILY_ANALYTICS",
            reply=reply,
            spoken_reply=(
                f"Today you made {s.total_orders} bills with revenue {s.total_revenue:.0f} "
                f"and profit {s.estimated_profit:.0f}.{top_part}"
            ),
            navigate_tab="reports",
            analytics=dash,
            suggestions=["Show low stock items", "Open billing"],
        )

    products = await db.products.find({"shop_id": shop_id, "is_active": True}).to_list(length=500)
    customers = await db.customers.find({"shop_id": shop_id}).to_list(length=1000)

    # 4. Khata payment or Khata inquiry
    if re.search(r"\b(khata|udhar|jama|due)\b", norm) and not re.search(
        r"\b(bill|invoice|sell|order|create bill|make bill|issue bill|add bill)\b", norm
    ):
        matched_cust = _match_customer(norm, customers)
        amt_match = re.search(r"\b(\d+(?:\.\d+)?)\b", norm)
        if matched_cust and amt_match and re.search(r"\b(paid|pay|receive|received|jama|clear)\b", norm):
            amount = float(amt_match.group(1))
            if amount <= 0:
                return AssistantCommandOut(
                    intent="KHATA_PAYMENT",
                    success=False,
                    reply="Please mention an amount greater than 0 to record payment.",
                    spoken_reply="Please mention an amount greater than zero.",
                )
            pmode = PaymentMode.UPI if "upi" in norm else PaymentMode.CARD if "card" in norm else PaymentMode.CASH
            insights = await record_khata_entry(
                customer_id=str(matched_cust["_id"]),
                payload=KhataEntryCreate(
                    amount=amount,
                    entry_type="PAYMENT",
                    payment_mode=pmode,
                    note="Recorded via Sanchay AI",
                ),
                shop=shop,
                db=db,
            )
            return AssistantCommandOut(
                intent="KHATA_PAYMENT",
                reply=(
                    f"Recorded {cur}{amount:.0f} Khata payment from {insights.customer.name}. "
                    f"Updated balance: {cur}{insights.khata_balance:.0f}."
                ),
                spoken_reply=f"Recorded {amount:.0f} from {insights.customer.name}.",
                navigate_tab="customers",
                mutated=True,
            )

        khata_docs = await db.khata_transactions.find({"shop_id": shop_id}).to_list(length=5000)
        shop_orders = await db.orders.find({"shop_id": shop_id, "status": "COMPLETED"}).to_list(length=2000)
        if matched_cust:
            summary = _build_customer_summary(matched_cust, shop_orders, khata_docs)
            return AssistantCommandOut(
                intent="CUSTOMER_SUMMARY",
                reply=f"{summary.name} has a Khata balance of {cur}{summary.khata_balance:.0f} across {summary.total_orders} bills.",
                spoken_reply=f"{summary.name} khata balance is {summary.khata_balance:.0f}.",
                navigate_tab="customers",
            )
        pending = [
            _build_customer_summary(c, shop_orders, khata_docs)
            for c in customers
        ]
        pending = [c for c in pending if c.khata_balance > 0]
        pending.sort(key=lambda x: x.khata_balance, reverse=True)
        if not pending:
            return AssistantCommandOut(
                intent="CUSTOMER_SUMMARY",
                reply="No pending Khata balances right now!",
                spoken_reply="No pending khata balances.",
                navigate_tab="customers",
            )
        top_text = ", ".join(f"{c.name} ({cur}{c.khata_balance:.0f})" for c in pending[:5])
        return AssistantCommandOut(
            intent="CUSTOMER_SUMMARY",
            reply=f"{len(pending)} customer(s) with pending Khata: {top_text}.",
            spoken_reply=f"{len(pending)} customers have pending khata.",
            navigate_tab="customers",
        )

    # 5. Issue / Create Bill
    if re.search(r"\b(bill|invoice|sell|becho|order|create bill|make bill|issue bill)\b", norm):
        if not products:
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply="Your shop has no products yet. Add products in Stock first.",
                spoken_reply="No products found. Please add products first.",
                navigate_tab="stock",
            )
        cust_id, cust_name, cust_phone = _extract_customer_details(norm, customers)
        items, labels = _extract_bill_items(norm, products, cust_name)
        if not items:
            sample = products[0]["name"]
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply=f"I couldn't match a product to bill. Try saying: \"Create bill for 2 {sample}\".",
                spoken_reply="Please mention the product name and quantity to create a bill.",
                suggestions=[f"Create bill for 1 {sample}"],
            )

        payment_mode = PaymentMode.CASH
        if re.search(r"\b(khata|credit|udhar)\b", norm):
            payment_mode = PaymentMode.CREDIT
        elif "upi" in norm:
            payment_mode = PaymentMode.UPI
        elif "card" in norm:
            payment_mode = PaymentMode.CARD

        paid_amount: float | None = None
        m_paid = re.search(r"\bpaid\s+(\d+(?:\.\d+)?)\b|\b(\d+(?:\.\d+)?)\s+paid\b|\bjama\s+(\d+(?:\.\d+)?)\b", norm)
        if m_paid:
            paid_val_str = m_paid.group(1) or m_paid.group(2) or m_paid.group(3)
            paid_amount = float(paid_val_str)

        order_req = OrderCreate(
            customer_id=cust_id,
            customer_name=cust_name or "Walk-in Customer",
            customer_phone=cust_phone,
            items=items,
            discount_amount=0.0,
            payment_mode=payment_mode,
            paid_amount=paid_amount,
        )
        try:
            order = await create_order(payload=order_req, shop=shop, db=db)
        except HTTPException as exc:
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply=str(exc.detail),
                spoken_reply=str(exc.detail),
                navigate_tab="bill",
            )

        due_note = (
            f" ({cur}{order.due_amount:.0f} added to {order.customer_name}'s Khata)"
            if order.due_amount > 0
            else f" via {order.payment_mode.value}"
        )
        reply = f"Bill issued! {order.invoice_number} for {', '.join(labels)} — Total {cur}{order.total_amount:.0f}{due_note}."
        return AssistantCommandOut(
            intent="CREATE_BILL",
            reply=reply,
            spoken_reply=f"Bill created for {order.total_amount:.0f}.",
            navigate_tab="bill",
            mutated=True,
            order=order,
            suggestions=["Show today's daily analytics"],
        )

    # 6. Update selling price
    if re.search(r"\b(price|rate|kimat)\b", norm):
        nums = re.findall(r"\b(\d+(?:\.\d+)?)\b", norm)
        prod, _ = _match_product(norm, products)
        if prod and nums:
            new_price = round(float(nums[-1]), 2)
            if new_price <= 0:
                return AssistantCommandOut(
                    intent="UPDATE_PRICE",
                    success=False,
                    reply="Selling price must be greater than 0.",
                    spoken_reply="Price must be greater than zero.",
                )
            updated = await db.products.find_one_and_update(
                {"_id": prod["_id"], "shop_id": shop_id},
                {"$set": {"selling_price": new_price, "updated_at": utc_now()}},
                return_document=ReturnDocument.AFTER,
            )
            out_prod = serialize_product(updated)
            return AssistantCommandOut(
                intent="UPDATE_PRICE",
                reply=f"Updated {out_prod.name} selling price to {cur}{out_prod.selling_price:.0f}.",
                spoken_reply=f"Updated {out_prod.name} price to {out_prod.selling_price:.0f}.",
                navigate_tab="stock",
                mutated=True,
                updated_product=out_prod,
            )

    # 7. Stock adjustments (Add / Restock / Reduce / Set stock)
    is_reduce = bool(re.search(r"\b(reduce|remove|decrease|deduct|minus|kam|ghatao|damage|damaged)\b", norm))
    is_set = bool(re.search(r"\b(set stock|make stock|stock to|stock is)\b", norm))
    is_add = bool(re.search(r"\b(add|restock|increase|plus|badhao|aaya|stock|received)\b", norm))

    if is_reduce or is_set or is_add:
        nums = re.findall(r"\b(\d+)\b", norm)
        prod, _ = _match_product(norm, products)
        if not prod:
            sample = products[0]["name"] if products else "Lipstick"
            return AssistantCommandOut(
                intent="RESTOCK",
                success=False,
                reply=f"Which product should I update? Try: \"Add 15 {sample} to stock\".",
                spoken_reply="Which product should I update in stock?",
                suggestions=[f"Add 10 {sample} to stock"] if products else [],
            )
        if not nums:
            return AssistantCommandOut(
                intent="RESTOCK",
                success=False,
                reply=f"How many units of {prod['name']}? Try: \"Add 10 {prod['name']} to stock\".",
                spoken_reply=f"How many units of {prod['name']}?",
            )

        qty = int(nums[0])
        current_qty = int(prod["stock_qty"])
        if is_set:
            new_qty = max(0, qty)
            change_qty = new_qty - current_qty
            mtype = MovementType.ADJUSTMENT
        elif is_reduce:
            if qty > current_qty:
                return AssistantCommandOut(
                    intent="REDUCE_STOCK",
                    success=False,
                    reply=f"Cannot reduce {qty} from {prod['name']}; only {current_qty} {prod.get('unit', 'pcs')} available.",
                    spoken_reply=f"Only {current_qty} available for {prod['name']}.",
                )
            change_qty = -qty
            new_qty = current_qty - qty
            mtype = MovementType.DAMAGE if "damage" in norm else MovementType.ADJUSTMENT
        else:
            change_qty = qty
            new_qty = current_qty + qty
            mtype = MovementType.RESTOCK

        updated = await db.products.find_one_and_update(
            {"_id": prod["_id"], "shop_id": shop_id},
            {"$set": {"stock_qty": new_qty, "updated_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        await record_stock_movement(
            db=db,
            shop_id=shop_id,
            product=updated,
            change_qty=change_qty,
            previous_stock=current_qty,
            new_stock=new_qty,
            movement_type=mtype,
            note=f"Voice/AI: {raw[:90]}",
        )
        out_prod = serialize_product(updated)
        verb = "Reduced" if change_qty < 0 else "Set" if is_set else "Added"
        reply = f"{verb} stock for {out_prod.name}: {current_qty} -> {new_qty} {out_prod.unit}."
        return AssistantCommandOut(
            intent="REDUCE_STOCK" if change_qty < 0 else "SET_STOCK" if is_set else "RESTOCK",
            reply=reply,
            spoken_reply=f"{out_prod.name} stock is now {new_qty}.",
            navigate_tab="stock",
            mutated=True,
            updated_product=out_prod,
        )

    return AssistantCommandOut(
        intent="HELP",
        success=False,
        reply=(
            "I didn't catch a shop action in that message. Try saying: "
            "\"Add 15 Matte Lipstick to stock\", \"Create bill for 2 Matte Lipstick\", "
            "\"Show daily analytics\", or \"Show low stock items\"."
        ),
        spoken_reply="Please say add stock, create bill, or show daily analytics.",
        suggestions=[
            "Show today's daily analytics",
            "Show low stock items",
            f"Add 10 {products[0]['name']} to stock" if products else "Open stock",
            f"Create bill for 1 {products[0]['name']}" if products else "Open billing",
        ],
    )
