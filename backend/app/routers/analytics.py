from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.schemas import (
    AnalyticsDashboardOut,
    DailySummaryOut,
    OrderStatus,
    ProductDemandOut,
    RevenueTrendPoint,
    StockMovementOut,
)
from app.security import get_current_shop
from app.utils import (
    parse_utc_day_range,
    serialize_product,
    serialize_stock_movement,
    utc_now,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reporting"])


async def _build_daily_summary(
    db: AsyncIOMotorDatabase,
    shop_id: str,
    date_label: str,
    start: datetime,
    end: datetime,
) -> DailySummaryOut:
    orders = await db.orders.find(
        {
            "shop_id": shop_id,
            "created_at": {"$gte": start, "$lt": end},
            "status": OrderStatus.COMPLETED.value,
        }
    ).to_list(length=2000)

    total_revenue = round(sum(float(o["total_amount"]) for o in orders), 2)
    estimated_profit = round(sum(float(o.get("estimated_profit", 0.0)) for o in orders), 2)
    total_units_sold = sum(
        int(item["quantity"]) for order in orders for item in order.get("items", [])
    )

    movements = await db.stock_movements.find(
        {"shop_id": shop_id, "created_at": {"$gte": start, "$lt": end}}
    ).to_list(length=5000)

    stock_increased = sum(int(m["change_qty"]) for m in movements if int(m["change_qty"]) > 0)
    stock_reduced = sum(abs(int(m["change_qty"])) for m in movements if int(m["change_qty"]) < 0)

    active_products = await db.products.find({"shop_id": shop_id, "is_active": True}).to_list(length=1000)
    low_stock_count = sum(
        1
        for p in active_products
        if int(p.get("stock_qty", 0)) <= int(p.get("low_stock_threshold", 5))
    )

    return DailySummaryOut(
        date=date_label,
        total_orders=len(orders),
        total_revenue=total_revenue,
        estimated_profit=estimated_profit,
        total_units_sold=total_units_sold,
        stock_increased_units=stock_increased,
        stock_reduced_units=stock_reduced,
        low_stock_products_count=low_stock_count,
    )


async def _build_product_demand(
    db: AsyncIOMotorDatabase,
    shop_id: str,
    days: int,
    limit: int,
) -> list[ProductDemandOut]:
    since = utc_now() - timedelta(days=days)
    orders = await db.orders.find(
        {
            "shop_id": shop_id,
            "created_at": {"$gte": since},
            "status": OrderStatus.COMPLETED.value,
        }
    ).to_list(length=5000)

    products = await db.products.find({"shop_id": shop_id, "is_active": True}).to_list(length=1000)
    product_map: dict[str, dict[str, Any]] = {str(p["_id"]): p for p in products}

    stats: dict[str, dict[str, Any]] = {}
    for order in orders:
        seen_in_order: set[str] = set()
        for item in order.get("items", []):
            pid = item["product_id"]
            if pid not in stats:
                prod = product_map.get(pid, {})
                stats[pid] = {
                    "product_id": pid,
                    "sku": item.get("sku", prod.get("sku", "")),
                    "product_name": item.get("product_name", prod.get("name", "Unknown")),
                    "category": prod.get("category", "Cosmetics"),
                    "units_sold": 0,
                    "revenue_generated": 0.0,
                    "orders_count": 0,
                    "current_stock": int(prod.get("stock_qty", 0)),
                }
            stats[pid]["units_sold"] += int(item["quantity"])
            stats[pid]["revenue_generated"] += float(item["line_total"])
            if pid not in seen_in_order:
                stats[pid]["orders_count"] += 1
                seen_in_order.add(pid)

    ranked = sorted(
        stats.values(),
        key=lambda row: (row["units_sold"], row["revenue_generated"]),
        reverse=True,
    )[:limit]

    return [
        ProductDemandOut(
            product_id=row["product_id"],
            sku=row["sku"],
            product_name=row["product_name"],
            category=row["category"],
            units_sold=row["units_sold"],
            revenue_generated=round(row["revenue_generated"], 2),
            orders_count=row["orders_count"],
            current_stock=row["current_stock"],
        )
        for row in ranked
    ]


async def _build_revenue_trend(db: AsyncIOMotorDatabase, shop_id: str, days: int) -> list[RevenueTrendPoint]:
    now = utc_now()
    today_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    start_date = today_start - timedelta(days=days - 1)

    orders = await db.orders.find(
        {
            "shop_id": shop_id,
            "created_at": {"$gte": start_date},
            "status": OrderStatus.COMPLETED.value,
        }
    ).to_list(length=5000)

    buckets: dict[str, dict[str, float | int]] = {}
    for offset in range(days):
        day_label = (start_date + timedelta(days=offset)).strftime("%Y-%m-%d")
        buckets[day_label] = {"orders_count": 0, "revenue": 0.0}

    for order in orders:
        created_at: datetime = order["created_at"]
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        key = created_at.astimezone(timezone.utc).strftime("%Y-%m-%d")
        if key in buckets:
            buckets[key]["orders_count"] = int(buckets[key]["orders_count"]) + 1
            buckets[key]["revenue"] = float(buckets[key]["revenue"]) + float(order["total_amount"])

    return [
        RevenueTrendPoint(
            date=day_label,
            orders_count=int(vals["orders_count"]),
            revenue=round(float(vals["revenue"]), 2),
        )
        for day_label, vals in buckets.items()
    ]


@router.get("/daily", response_model=DailySummaryOut)
async def get_daily_summary(
    date: str | None = Query(default=None, description="UTC date YYYY-MM-DD (defaults to today)"),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> DailySummaryOut:
    date_label, start, end = parse_utc_day_range(date)
    return await _build_daily_summary(db, str(shop["_id"]), date_label, start, end)


@router.get("/demand", response_model=list[ProductDemandOut])
async def get_product_demand(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=100),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ProductDemandOut]:
    return await _build_product_demand(db, shop_id=str(shop["_id"]), days=days, limit=limit)


@router.get("/trend", response_model=list[RevenueTrendPoint])
async def get_revenue_trend(
    days: int = Query(default=7, ge=1, le=90),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[RevenueTrendPoint]:
    return await _build_revenue_trend(db, shop_id=str(shop["_id"]), days=days)


@router.get("/stock-movements", response_model=list[StockMovementOut])
async def list_stock_movements(
    date: str | None = Query(default=None, description="Optional UTC date YYYY-MM-DD"),
    product_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[StockMovementOut]:
    query: dict[str, Any] = {"shop_id": str(shop["_id"])}
    if date:
        _, start, end = parse_utc_day_range(date)
        query["created_at"] = {"$gte": start, "$lt": end}
    if product_id:
        query["product_id"] = product_id

    docs = await db.stock_movements.find(query).sort("created_at", -1).to_list(length=limit)
    return [serialize_stock_movement(doc) for doc in docs]


@router.get("/dashboard", response_model=AnalyticsDashboardOut)
async def get_dashboard(
    date: str | None = Query(default=None),
    demand_days: int = Query(default=30, ge=1, le=365),
    trend_days: int = Query(default=7, ge=1, le=90),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AnalyticsDashboardOut:
    shop_id = str(shop["_id"])
    date_label, start, end = parse_utc_day_range(date)
    daily_summary = await _build_daily_summary(db, shop_id, date_label, start, end)
    top_demanding = await _build_product_demand(db, shop_id=shop_id, days=demand_days, limit=10)
    revenue_trend = await _build_revenue_trend(db, shop_id=shop_id, days=trend_days)

    active_docs = await db.products.find({"shop_id": shop_id, "is_active": True}).sort("stock_qty", 1).to_list(length=500)
    low_stock_products = [
        p for p in (serialize_product(d) for d in active_docs) if p.is_low_stock
    ]

    return AnalyticsDashboardOut(
        daily_summary=daily_summary,
        top_demanding_products=top_demanding,
        low_stock_products=low_stock_products,
        revenue_trend=revenue_trend,
    )
