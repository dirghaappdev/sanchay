from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import settings
from app.database import close_database_connection, connect_to_database
from app.routers import analytics, assistant, auth, customers, orders, products, shop

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_INDEX = STATIC_DIR / "index.html"
STATIC_LOGO = STATIC_DIR / "sanchay-logo.jpg"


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
