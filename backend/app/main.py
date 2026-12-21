from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app.config import settings
from app.database import close_database_connection, connect_to_database
from app.routers import analytics, assistant, auth, customers, finance, orders, products, shop

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_INDEX = STATIC_DIR / "index.html"
STATIC_LOGO = STATIC_DIR / "sanchay-logo.jpg"
STATIC_SPLASH_VIDEO = STATIC_DIR / "sanchay-splash.mp4"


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
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.get("/sanchay-splash.mp4", include_in_schema=False)
async def serve_splash_video() -> FileResponse:
    return FileResponse(
        STATIC_SPLASH_VIDEO,
        media_type="video/mp4",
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
const CACHE_NAME = 'sanchay-shell-v2';
const SHELL_URLS = ['/', '/sanchay-logo.jpg', '/sanchay-splash.mp4', '/manifest.json'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL_URLS)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(self.clients.claim());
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
