from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.models.schemas import (
    MovementType,
    ProductCreate,
    ProductOut,
    ProductUpdate,
    ReorderItemOut,
    ReorderListSaveRequest,
    StockAdjustmentCreate,
    StockMovementOut,
)
from app.security import get_current_shop
from app.utils import (
    parse_object_id,
    serialize_product,
    serialize_stock_movement,
    utc_now,
)

router = APIRouter(prefix="/api/products", tags=["Products & Inventory"])


async def record_stock_movement(
    db: AsyncIOMotorDatabase,
    shop_id: str,
    product: dict[str, Any],
    change_qty: int,
    previous_stock: int,
    new_stock: int,
    movement_type: MovementType,
    note: str = "",
    order_id: str | None = None,
) -> dict[str, Any]:
    movement_doc = {
        "shop_id": shop_id,
        "product_id": str(product["_id"]),
        "product_name": product["name"],
        "sku": product["sku"],
        "change_qty": change_qty,
        "previous_stock": previous_stock,
        "new_stock": new_stock,
        "movement_type": movement_type.value,
        "note": note,
        "order_id": order_id,
        "created_at": utc_now(),
    }
    res = await db.stock_movements.insert_one(movement_doc)
    movement_doc["_id"] = res.inserted_id
    return movement_doc


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductOut:
    shop_id = str(shop["_id"])
    now = utc_now()
    doc = {
        "shop_id": shop_id,
        "sku": payload.sku.strip().upper(),
        "name": payload.name.strip(),
        "brand": payload.brand.strip(),
        "variant": payload.variant.strip(),
        "category": payload.category.strip() or "Cosmetics",
        "unit": payload.unit.strip() or "pcs",
        "expiry_date": payload.expiry_date.strip() if payload.expiry_date else None,
        "hsn_code": payload.hsn_code.strip().upper(),
        "gst_percent": round(float(payload.gst_percent), 2),
        "cost_price": round(payload.cost_price, 2),
        "selling_price": round(payload.selling_price, 2),
        "stock_qty": payload.stock_qty,
        "low_stock_threshold": payload.low_stock_threshold,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    try:
        res = await db.products.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product with SKU '{doc['sku']}' already exists in your shop.",
        ) from exc

    doc["_id"] = res.inserted_id
    if payload.stock_qty > 0:
        await record_stock_movement(
            db=db,
            shop_id=shop_id,
            product=doc,
            change_qty=payload.stock_qty,
            previous_stock=0,
            new_stock=payload.stock_qty,
            movement_type=MovementType.RESTOCK,
            note="Initial opening stock",
        )
    return serialize_product(doc)


@router.get("", response_model=list[ProductOut])
async def list_products(
    search: str | None = Query(default=None, description="Search by name, SKU, brand, or variant"),
    category: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    include_inactive: bool = Query(default=False),
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ProductOut]:
    query: dict[str, Any] = {"shop_id": str(shop["_id"])}
    if not include_inactive:
        query["is_active"] = True
    if category:
        query["category"] = category.strip()
    if search:
        term = search.strip()
        query["$or"] = [
            {"name": {"$regex": term, "$options": "i"}},
            {"sku": {"$regex": term, "$options": "i"}},
            {"brand": {"$regex": term, "$options": "i"}},
            {"variant": {"$regex": term, "$options": "i"}},
        ]

    cursor = db.products.find(query).sort("name", 1)
    docs = await cursor.to_list(length=500)
    products = [serialize_product(doc) for doc in docs]
    if low_stock_only:
        products = [p for p in products if p.is_low_stock]
    return products


@router.get("/reorder-list", response_model=list[ReorderItemOut])
async def get_reorder_list(
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ReorderItemOut]:
    shop_id = str(shop["_id"])
    draft = await db.reorder_drafts.find_one({"shop_id": shop_id})
    saved_by_pid = {
        item["product_id"]: item for item in (draft.get("items", []) if draft else [])
    }

    docs = await db.products.find({"shop_id": shop_id, "is_active": True}).sort("stock_qty", 1).to_list(length=500)
    product_map = {str(d["_id"]): d for d in docs}
    result: list[ReorderItemOut] = []

    for doc in docs:
        pid = str(doc["_id"])
        stock_qty = int(doc.get("stock_qty", 0))
        threshold = int(doc.get("low_stock_threshold", 5))
        saved = saved_by_pid.get(pid)
        if stock_qty <= threshold or saved:
            suggested = max(10, threshold * 2 - stock_qty)
            order_qty = int(saved["order_qty"]) if saved else suggested
            cost_price = float(doc.get("cost_price", 0.0))
            result.append(
                ReorderItemOut(
                    product_id=pid,
                    sku=doc["sku"],
                    product_name=doc["name"],
                    brand=doc.get("brand", ""),
                    current_stock=stock_qty,
                    low_stock_threshold=threshold,
                    order_qty=order_qty,
                    unit=doc.get("unit", "pcs"),
                    estimated_cost=round(cost_price * order_qty, 2),
                    note=saved.get("note", "") if saved else "",
                )
            )
    # Include custom manual items that may not match active product IDs
    for pid, saved in saved_by_pid.items():
        if pid not in product_map:
            result.append(
                ReorderItemOut(
                    product_id=pid,
                    sku=saved.get("sku", ""),
                    product_name=saved["product_name"],
                    brand="",
                    current_stock=int(saved.get("current_stock", 0)),
                    low_stock_threshold=0,
                    order_qty=int(saved["order_qty"]),
                    unit=saved.get("unit", "pcs"),
                    estimated_cost=0.0,
                    note=saved.get("note", ""),
                )
            )
    return result


@router.put("/reorder-list", response_model=list[ReorderItemOut])
async def save_reorder_list(
    payload: ReorderListSaveRequest,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ReorderItemOut]:
    shop_id = str(shop["_id"])
    items_data = [item.model_dump() for item in payload.items]
    existing = await db.reorder_drafts.find_one({"shop_id": shop_id})
    now = utc_now()
    if existing:
        await db.reorder_drafts.update_one(
            {"_id": existing["_id"]},
            {"$set": {"items": items_data, "updated_at": now}},
        )
    else:
        await db.reorder_drafts.insert_one(
            {"shop_id": shop_id, "items": items_data, "updated_at": now}
        )
    return await get_reorder_list(shop=shop, db=db)


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: str,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductOut:
    oid = parse_object_id(product_id, "product_id")
    doc = await db.products.find_one({"_id": oid, "shop_id": str(shop["_id"])})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return serialize_product(doc)


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductOut:
    oid = parse_object_id(product_id, "product_id")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")

    if "cost_price" in updates and updates["cost_price"] is not None:
        updates["cost_price"] = round(updates["cost_price"], 2)
    if "selling_price" in updates and updates["selling_price"] is not None:
        updates["selling_price"] = round(updates["selling_price"], 2)
    updates["updated_at"] = utc_now()

    updated = await db.products.find_one_and_update(
        {"_id": oid, "shop_id": str(shop["_id"])},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return serialize_product(updated)


@router.post("/{product_id}/stock", response_model=StockMovementOut)
async def adjust_product_stock(
    product_id: str,
    payload: StockAdjustmentCreate,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> StockMovementOut:
    if payload.change_qty == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="change_qty cannot be zero",
        )

    shop_id = str(shop["_id"])
    oid = parse_object_id(product_id, "product_id")
    filter_query: dict[str, Any] = {"_id": oid, "shop_id": shop_id}
    if payload.change_qty < 0:
        filter_query["stock_qty"] = {"$gte": abs(payload.change_qty)}

    updated = await db.products.find_one_and_update(
        filter_query,
        {"$inc": {"stock_qty": payload.change_qty}, "$set": {"updated_at": utc_now()}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        existing = await db.products.find_one({"_id": oid, "shop_id": shop_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient stock. Available: {existing['stock_qty']}",
        )

    new_stock = int(updated["stock_qty"])
    previous_stock = new_stock - payload.change_qty
    movement_doc = await record_stock_movement(
        db=db,
        shop_id=shop_id,
        product=updated,
        change_qty=payload.change_qty,
        previous_stock=previous_stock,
        new_stock=new_stock,
        movement_type=payload.movement_type,
        note=payload.note.strip(),
    )
    return serialize_stock_movement(movement_doc)
