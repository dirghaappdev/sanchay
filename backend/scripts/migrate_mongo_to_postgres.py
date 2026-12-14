"""Idempotent migration script: copy all Sanchay collections from MongoDB to PostgreSQL."""

import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.postgres_db import PostgresDatabase  # noqa: E402

COLLECTIONS = (
    "users",
    "shops",
    "products",
    "orders",
    "stock_movements",
    "customers",
    "campaigns",
    "reorder_drafts",
)


async def migrate(mongo_uri: str, mongo_db_name: str, postgres_uri: str) -> None:
    mongo_client = AsyncIOMotorClient(mongo_uri)
    mongo_db = mongo_client[mongo_db_name]
    pg = PostgresDatabase(postgres_uri)
    await pg.connect()

    try:
        for name in COLLECTIONS:
            docs = await mongo_db[name].find({}).to_list(length=50000)
            pg_col = getattr(pg, name)
            inserted = 0
            skipped = 0
            for doc in docs:
                existing = await pg_col.find_one({"_id": doc["_id"]})
                if existing:
                    skipped += 1
                    continue
                try:
                    await pg_col.insert_one(doc)
                    inserted += 1
                except DuplicateKeyError:
                    skipped += 1
            print(f"{name}: total={len(docs)}, inserted={inserted}, skipped={skipped}")
    finally:
        await pg.close()
        mongo_client.close()


if __name__ == "__main__":
    m_uri = os.environ.get("MONGODB_URI") or settings.mongodb_uri
    m_name = os.environ.get("MONGODB_DB_NAME") or settings.mongodb_db_name
    p_uri = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URI") or settings.effective_postgres_uri
    asyncio.run(migrate(m_uri, m_name, p_uri))
