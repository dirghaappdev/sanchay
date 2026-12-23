from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app.config import settings
from app.database import close_database_connection, connect_to_database
from app.routers import analytics, assistant, auth, customers, finance, orders, products, shop
from app.security import get_client_ip, rate_limiter

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_INDEX = STATIC_DIR / "index.html"
STATIC_LOGO = STATIC_DIR / "sanchay-logo.jpg"
STATIC_SPLASH_GIF = STATIC_DIR / "sanchay-splash.gif"
STATIC_CSS = STATIC_DIR / "app.css"
STATIC_QR_JS = STATIC_DIR / "qrcode.min.js"
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MB

_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https: blob:; "
    "connect-src 'self' https://sanchay-billing-api.onrender.com; "
    "media-src 'self' blob:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await connect_to_database()
    yield
    await close_database_connection()


app = FastAPI(
    title=settings.app_name,
    version="2.1.0",
    description="Sanchay FastAPI + PostgreSQL backend with vendor auth, shop setup, billing, inventory, customers & analytics",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=("*" not in origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                return JSONResponse(status_code=413, content={"detail": "Request payload too large."})
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

    if path.startswith("/api/"):
        ip = get_client_ip(request)
        if path in {"/api/auth/login", "/api/auth/signup", "/api/auth/change-pin"}:
            allowed, retry_after = rate_limiter.check("auth", ip, limit=30, window_seconds=60)
        elif path.startswith("/api/assistant/"):
            allowed, retry_after = rate_limiter.check("assistant", ip, limit=45, window_seconds=60)
        else:
            allowed, retry_after = rate_limiter.check("api", ip, limit=240, window_seconds=60)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please slow down and try again shortly."},
                headers={"Retry-After": str(retry_after)},
            )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(), payment=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def safe_internal_exception_handler(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


@app.get("/", include_in_schema=False)
async def serve_web_app() -> FileResponse:
    return FileResponse(STATIC_INDEX)


@app.get("/sanchay-logo.jpg", include_in_schema=False)
@app.get("/favicon.ico", include_in_schema=False)
async def serve_logo() -> FileResponse:
    return FileResponse(
        STATIC_LOGO,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/sanchay-splash.gif", include_in_schema=False)
async def serve_splash_gif() -> FileResponse:
    return FileResponse(
        STATIC_SPLASH_GIF,
        media_type="image/gif",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/app.css", include_in_schema=False)
async def serve_app_css() -> FileResponse:
    return FileResponse(
        STATIC_CSS,
        media_type="text/css",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/qrcode.min.js", include_in_schema=False)
async def serve_qr_js() -> FileResponse:
    return FileResponse(
        STATIC_QR_JS,
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/manifest.json", include_in_schema=False)
async def serve_pwa_manifest() -> JSONResponse:
    return JSONResponse(
        {
            "name": "Sanchay — Smart Billing & Inventory",
            "short_name": "Sanchay",
            "description": "Smart Shop Billing, Inventory, Khata, UPI QR & AI Voice Assistant",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#fdf2f8",
            "theme_color": "#db2777",
            "icons": [
                {"src": "/sanchay-logo.jpg", "sizes": "192x192", "type": "image/jpeg"},
                {"src": "/sanchay-logo.jpg", "sizes": "512x512", "type": "image/jpeg"},
            ],
        }
    )


@app.get("/sw.js", include_in_schema=False)
async def serve_service_worker() -> Response:
    sw_code = """
const CACHE_NAME = 'sanchay-shell-v7';
const SHELL_URLS = ['/', '/app.css?v=1', '/qrcode.min.js', '/sanchay-logo.jpg', '/sanchay-splash.gif?v=4', '/manifest.json'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL_URLS)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))).then(() => self.clients.claim())
  );
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/') || url.pathname === '/health') return;
  e.respondWith(
    fetch(e.request).then((res) => {
      if (res && res.status === 200) {
        const clone = res.clone();
        caches.open(CACHE_NAME).then((c) => c.put(e.request, clone)).catch(() => {});
      }
      return res;
    }).catch(() => caches.match(e.request))
  );
});
""".strip()
    return Response(content=sw_code, media_type="application/javascript")


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


app.include_router(auth.router)
app.include_router(shop.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(analytics.router)
app.include_router(customers.router)
app.include_router(assistant.router)
app.include_router(finance.router)
