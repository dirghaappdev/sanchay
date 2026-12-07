from typing import Any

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
    doc: dict[str, Any] = {
        "full_name": payload.full_name.strip(),
        "identifier": identifier,
        "password_hash": hash_password(payload.password),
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
    token = create_access_token(user_id=str(res.inserted_id), identifier=identifier)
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
            detail="Invalid phone/email or password.",
        )

    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    token = create_access_token(user_id=str(user["_id"]), identifier=identifier)
    return AuthResponse(
        access_token=token,
        user=serialize_user(user),
        shop=serialize_shop(shop) if shop else None,
    )


@router.get("/me", response_model=AuthResponse)
async def get_me(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthResponse:
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    token = create_access_token(user_id=str(user["_id"]), identifier=user["identifier"])
    return AuthResponse(
        access_token=token,
        user=serialize_user(user),
        shop=serialize_shop(shop) if shop else None,
    )
