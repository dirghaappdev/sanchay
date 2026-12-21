from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.config import settings
from app.local_db import LocalSQLiteDatabase
from app.postgres_db import PostgresDatabase


class DatabaseManager:
    client: AsyncIOMotorClient | None = None
    db: Any = None


db_manager = DatabaseManager()


async def connect_to_database() -> None:
    from app.security import init_runtime_security

    mode = settings.storage_mode.lower()
    if mode in {"postgres", "postgresql"}:
        pg = PostgresDatabase(settings.effective_postgres_uri)
        await pg.connect()
        db_manager.client = None
        db_manager.db = pg
        await init_runtime_security(db_manager.db)
        return

    if mode == "sqlite":
        db_manager.client = None
        db_manager.db = LocalSQLiteDatabase(settings.sqlite_db_path)
        await init_runtime_security(db_manager.db)
        return

    db_manager.client = AsyncIOMotorClient(settings.mongodb_uri)
    db_manager.db = db_manager.client[settings.mongodb_db_name]
    await ensure_indexes(db_manager.db)
    await init_runtime_security(db_manager.db)


async def close_database_connection() -> None:
    if db_manager.client is not None:
        db_manager.client.close()
        db_manager.client = None
    elif isinstance(db_manager.db, PostgresDatabase):
        await db_manager.db.close()
    elif isinstance(db_manager.db, LocalSQLiteDatabase):
        db_manager.db.close()
    db_manager.db = None


connect_to_mongo = connect_to_database
close_mongo_connection = close_database_connection


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.users.create_index([("identifier", ASCENDING)], unique=True)
    await db.shops.create_index([("owner_id", ASCENDING)], unique=True)
    await db.products.create_index([("shop_id", ASCENDING), ("sku", ASCENDING)], unique=True)
    await db.products.create_index([("shop_id", ASCENDING), ("name", ASCENDING)])
    await db.orders.create_index([("shop_id", ASCENDING), ("invoice_number", ASCENDING)], unique=True)
    await db.orders.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.stock_movements.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.stock_movements.create_index([("shop_id", ASCENDING), ("product_id", ASCENDING)])
    await db.customers.create_index([("shop_id", ASCENDING), ("name_lower", ASCENDING)])
    await db.customers.create_index([("shop_id", ASCENDING), ("phone", ASCENDING)])
    await db.campaigns.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.reorder_drafts.create_index([("shop_id", ASCENDING)], unique=True)
    await db.khata_transactions.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.khata_transactions.create_index([("shop_id", ASCENDING), ("customer_id", ASCENDING)])
    await db.expenses.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.cash_closings.create_index([("shop_id", ASCENDING), ("date", ASCENDING)], unique=True)
    await db.purchases.create_index([("shop_id", ASCENDING), ("created_at", DESCENDING)])
    await db.app_secrets.create_index([("key", ASCENDING)], unique=True)


def get_database() -> Any:
    if db_manager.db is None:
        raise RuntimeError("Database connection is not initialized.")
    return db_manager.db
