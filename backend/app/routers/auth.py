from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.models.schemas import AuthResponse, LoginRequest, SignupRequest
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.utils import serialize_shop, serialize_user, utc_now

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _normalize_identifier(value: str) -> str:
    return value.strip().lower()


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
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone/email or 6-digit PIN.",
        )

    session_id = uuid4().hex
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"active_session_id": session_id}})
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    token = create_access_token(user_id=str(user["_id"]), identifier=identifier, session_id=session_id)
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
