from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.models.schemas import AuthResponse, ChangePinRequest, LoginRequest, SignupRequest
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.utils import serialize_shop, serialize_user, utc_now

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

MAX_FAILED_PIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 300
_DUMMY_PIN_HASH = hash_password("000000")


def _normalize_identifier(value: str) -> str:
    return value.strip().lower()


def _parse_dt(val: Any) -> datetime | None:
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
    if isinstance(val, str):
        try:
            dt = datetime.fromisoformat(val)
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthResponse:
    identifier = _normalize_identifier(payload.identifier)
    session_id = uuid4().hex
    doc: dict[str, Any] = {
        "full_name": payload.full_name.strip(),
        "identifier": identifier,
        "password_hash": hash_password(payload.password),
        "active_session_id": session_id,
        "failed_login_attempts": 0,
        "locked_until": None,
        "created_at": utc_now(),
    }
    try:
        res = await db.users.insert_one(doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone or email already exists.",
        ) from exc

    doc["_id"] = res.inserted_id
    token = create_access_token(user_id=str(res.inserted_id), identifier=identifier, session_id=session_id)
    return AuthResponse(access_token=token, user=serialize_user(doc), shop=None)


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthResponse:
    identifier = _normalize_identifier(payload.identifier)
    user = await db.users.find_one({"identifier": identifier})
    now = utc_now()

    if user:
        locked_until = _parse_dt(user.get("locked_until"))
        if locked_until and locked_until > now:
            wait_secs = max(1, int((locked_until - now).total_seconds()))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account temporarily locked after repeated wrong PIN attempts. Try again in {wait_secs}s.",
            )

    stored_hash = user.get("password_hash", "") if user else _DUMMY_PIN_HASH
    pin_ok = verify_password(payload.password, stored_hash)

    if not user or not pin_ok:
        if user:
            attempts = int(user.get("failed_login_attempts", 0)) + 1
            updates: dict[str, Any] = {"failed_login_attempts": attempts}
            if attempts >= MAX_FAILED_PIN_ATTEMPTS:
                updates["locked_until"] = now + timedelta(seconds=LOCKOUT_SECONDS)
                updates["failed_login_attempts"] = 0
                await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many wrong PIN attempts. Account locked for {LOCKOUT_SECONDS // 60} minutes.",
                )
            await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone/email or 6-digit PIN.",
        )

    session_id = uuid4().hex
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"active_session_id": session_id, "failed_login_attempts": 0, "locked_until": None}},
    )
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    token = create_access_token(user_id=str(user["_id"]), identifier=identifier, session_id=session_id)
    return AuthResponse(
        access_token=token,
        user=serialize_user(user),
        shop=serialize_shop(shop) if shop else None,
    )


@router.post("/change-pin", response_model=AuthResponse)
async def change_pin(
    payload: ChangePinRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthResponse:
    if not verify_password(payload.current_pin, user.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current PIN is incorrect.")
    if payload.new_pin == payload.current_pin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New PIN must be different from current PIN.")

    new_sid = uuid4().hex
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(payload.new_pin), "active_session_id": new_sid}},
    )
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    token = create_access_token(user_id=str(user["_id"]), identifier=user["identifier"], session_id=new_sid)
    return AuthResponse(
        access_token=token,
        user=serialize_user(user),
        shop=serialize_shop(shop) if shop else None,
    )


@router.post("/logout")
async def logout(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, str]:
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"active_session_id": ""}})
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthResponse)
async def get_me(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthResponse:
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    session_id = user.get("active_session_id", "")
    token = create_access_token(user_id=str(user["_id"]), identifier=user["identifier"], session_id=session_id)
    return AuthResponse(
        access_token=token,
        user=serialize_user(user),
        shop=serialize_shop(shop) if shop else None,
    )
