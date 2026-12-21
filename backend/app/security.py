import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config import settings
from app.database import get_database

bearer_scheme = HTTPBearer(auto_error=False)

_DEFAULT_INSECURE_SECRET = "change-this-secret-key-in-production-sanchay"
_runtime_jwt_secret: str | None = None
_secret_lock = threading.Lock()


def get_signing_secret() -> str:
    """Return configured JWT_SECRET, or a persisted DB-backed / CSPRNG secret (never the public default)."""
    global _runtime_jwt_secret
    env_secret = (settings.jwt_secret or "").strip()
    if env_secret and env_secret != _DEFAULT_INSECURE_SECRET and len(env_secret) >= 24:
        return env_secret
    with _secret_lock:
        if not _runtime_jwt_secret:
            _runtime_jwt_secret = secrets.token_urlsafe(48)
        return _runtime_jwt_secret


async def init_runtime_security(db: Any) -> None:
    """Ensure a strong persistent signing key exists in DB when JWT_SECRET env var isn't customized."""
    global _runtime_jwt_secret
    env_secret = (settings.jwt_secret or "").strip()
    if env_secret and env_secret != _DEFAULT_INSECURE_SECRET and len(env_secret) >= 24:
        return
    try:
        existing = await db.app_secrets.find_one({"key": "jwt_signing_key"})
        if existing and isinstance(existing.get("value"), str) and len(existing["value"]) >= 32:
            with _secret_lock:
                _runtime_jwt_secret = existing["value"]
            return
        generated = secrets.token_urlsafe(48)
        try:
            await db.app_secrets.insert_one(
                {
                    "key": "jwt_signing_key",
                    "value": generated,
                    "created_at": datetime.now(timezone.utc),
                }
            )
            with _secret_lock:
                _runtime_jwt_secret = generated
        except Exception:
            # Another worker may have inserted first
            again = await db.app_secrets.find_one({"key": "jwt_signing_key"})
            if again and isinstance(again.get("value"), str):
                with _secret_lock:
                    _runtime_jwt_secret = again["value"]
    except Exception:
        # Keep CSPRNG in-memory fallback if secret table isn't available
        get_signing_secret()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _derive_encryption_keys(nonce: bytes) -> tuple[bytes, bytes]:
    master = get_signing_secret().encode("utf-8")
    enc_key = hmac.new(master, b"sanchay-enc-v1:" + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(master, b"sanchay-mac-v1:" + nonce, hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive credentials (e.g. shop AI API keys) at rest using Encrypt-then-MAC."""
    clean = (plaintext or "").strip()
    if not clean:
        return ""
    if clean.startswith("enc$v1$"):
        return clean
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_encryption_keys(nonce)
    raw = clean.encode("utf-8")
    stream = _keystream(enc_key, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    mac = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    return f"enc$v1${_b64url_encode(nonce)}${_b64url_encode(cipher)}${_b64url_encode(mac)}"


def decrypt_secret(stored: str) -> str:
    """Decrypt stored secret; passes through legacy unencrypted values safely."""
    val = (stored or "").strip()
    if not val:
        return ""
    if not val.startswith("enc$v1$"):
        return val
    parts = val.split("$")
    if len(parts) != 5:
        return ""
    try:
        nonce = _b64url_decode(parts[2])
        cipher = _b64url_decode(parts[3])
        mac = _b64url_decode(parts[4])
        enc_key, mac_key = _derive_encryption_keys(nonce)
        expected_mac = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(expected_mac, mac):
            return ""
        stream = _keystream(enc_key, len(cipher))
        plain = bytes(a ^ b for a, b in zip(cipher, stream))
        return plain.decode("utf-8")
    except Exception:
        return ""


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"{salt}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_b64 = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return hmac.compare_digest(_b64url_encode(dk), expected_b64)


def create_access_token(user_id: str, identifier: str, session_id: str) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=settings.jwt_expire_hours)
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {
                "iss": "sanchay",
                "sub": user_id,
                "identifier": identifier,
                "sid": session_id,
                "jti": secrets.token_hex(8),
                "iat": int(now.timestamp()),
                "exp": int(exp.timestamp()),
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(get_signing_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    if not token or len(token) > 2048:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token")
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256" or header.get("typ") != "JWT":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unsupported token algorithm")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(get_signing_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token signature")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload") from exc

    if not isinstance(payload, dict) or int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    return payload


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_access_token(credentials.credentials)
    sub = str(payload.get("sub", ""))
    sid = str(payload.get("sid", ""))
    if not ObjectId.is_valid(sub):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user subject")
    user = await db.users.find_one({"_id": ObjectId(sub)})
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    active_sid = str(user.get("active_session_id", ""))
    if not active_sid or not sid or not hmac.compare_digest(sid, active_sid):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Logged out because this account was signed in on another device or session expired.",
        )
    return user


async def get_current_shop(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    shop = await db.shops.find_one({"owner_id": str(user["_id"])})
    if not shop:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Shop profile not configured yet. Please complete shop setup first.",
        )
    return shop


# ---------------------------------------------------------------------------
# Sliding-Window Rate Limiter (Auth Brute-Force & API Flood Protection)
# ---------------------------------------------------------------------------
class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, bucket: str, client_ip: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        return xff.split(",")[0].strip()[:64] or "unknown"
    return (request.client.host if request.client else "") or "unknown"
