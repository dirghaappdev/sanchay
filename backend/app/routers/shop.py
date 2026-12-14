from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import ShopOut, ShopUpsertRequest
from app.security import get_current_user
from app.utils import serialize_shop, utc_now

router = APIRouter(prefix="/api/shop", tags=["Shop Setup"])


@router.get("", response_model=ShopOut)
async def get_my_shop(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ShopOut:
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    if not shop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shop profile not set up yet.",
        )
    return serialize_shop(shop)


@router.put("", response_model=ShopOut)
async def upsert_my_shop(
    payload: ShopUpsertRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ShopOut:
    owner_id = str(user["_id"])
    now = utc_now()
    existing = await db.shops.find_one({"owner_id": owner_id})

    fields = {
        "owner_id": owner_id,
        "shop_name": payload.shop_name.strip(),
        "owner_name": payload.owner_name.strip() or user["full_name"],
        "shop_type": payload.shop_type.strip() or "General, Cosmetic & Gift Shoppee",
        "phone": payload.phone.strip(),
        "email": payload.email.strip(),
        "address": payload.address.strip(),
        "city": payload.city.strip(),
        "pincode": payload.pincode.strip(),
        "gst_number": payload.gst_number.strip().upper(),
        "upi_id": payload.upi_id.strip(),
        "currency_symbol": payload.currency_symbol.strip() or "₹",
        "default_tax_percent": round(payload.default_tax_percent, 2),
        "gift_wrap_fee": round(payload.gift_wrap_fee, 2),
        "invoice_prefix": payload.invoice_prefix.strip().upper() or "SNC",
        "theme_palette": payload.theme_palette.strip().lower() or "rose",
        "shop_logo": payload.shop_logo.strip(),
        "updated_at": now,
    }

    if existing:
        updated = await db.shops.find_one_and_update(
            {"_id": existing["_id"]},
            {"$set": fields},
            return_document=ReturnDocument.AFTER,
        )
        return serialize_shop(updated)

    fields["created_at"] = now
    res = await db.shops.insert_one(fields)
    fields["_id"] = res.inserted_id
    return serialize_shop(fields)
