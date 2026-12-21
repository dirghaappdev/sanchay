import asyncio
import copy
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


def _to_json_value(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return {"$oid": str(value)}
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return {"$date": dt.isoformat()}
    if isinstance(value, dict):
        return {k: _to_json_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_json_value(v) for v in value]
    return value


def _from_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value.keys()) == {"$oid"}:
            return ObjectId(value["$oid"])
        if set(value.keys()) == {"$date"}:
            dt = datetime.fromisoformat(value["$date"])
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        return {k: _from_json_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_json_value(v) for v in value]
    return value


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(doc, sub) for sub in expected):
                return False
            continue
        actual = doc.get(key)
        if isinstance(expected, dict):
            if "$gte" in expected and not (actual is not None and actual >= expected["$gte"]):
                return False
            if "$lt" in expected and not (actual is not None and actual < expected["$lt"]):
                return False
            if "$regex" in expected:
                flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
                if not isinstance(actual, str) or re.search(expected["$regex"], actual, flags) is None:
                    return False
        else:
            if actual != expected:
                return False
    return True


class InsertResult:
    def __init__(self, inserted_id: ObjectId):
        self.inserted_id = inserted_id


class LocalCursor:
    def __init__(self, docs: list[dict[str, Any]]):
        self._docs = docs

    def sort(self, field: str, direction: int) -> "LocalCursor":
        self._docs.sort(key=lambda d: d.get(field), reverse=(direction < 0))
        return self

    async def to_list(self, length: int = 100) -> list[dict[str, Any]]:
        return [copy.deepcopy(d) for d in self._docs[:length]]


class SQLiteCollection:
    def __init__(
        self,
        conn: sqlite3.Connection,
        lock: asyncio.Lock,
        name: str,
        unique_key_tuples: tuple[tuple[str, ...], ...] = (),
    ):
        self._conn = conn
        self._lock = lock
        self._name = name
        self._unique_key_tuples = unique_key_tuples
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                collection TEXT NOT NULL,
                id TEXT NOT NULL,
                data TEXT NOT NULL,
                PRIMARY KEY (collection, id)
            )
            """
        )
        self._conn.commit()

    def _load_all(self) -> list[dict[str, Any]]:
        cur = self._conn.execute(
            "SELECT data FROM documents WHERE collection = ?",
            (self._name,),
        )
        return [_from_json_value(json.loads(row[0])) for row in cur.fetchall()]

    async def count_documents(self, query: dict[str, Any]) -> int:
        async with self._lock:
            return sum(1 for doc in self._load_all() if _matches(doc, query))

    async def insert_one(self, doc: dict[str, Any]) -> InsertResult:
        async with self._lock:
            existing_docs = self._load_all()
            for key_tuple in self._unique_key_tuples:
                if any(all(ex.get(k) == doc.get(k) for k in key_tuple) for ex in existing_docs):
                    raise DuplicateKeyError(f"Duplicate {key_tuple}")
            stored = copy.deepcopy(doc)
            oid = stored.get("_id") or ObjectId()
            stored["_id"] = oid
            payload = json.dumps(_to_json_value(stored))
            self._conn.execute(
                "INSERT INTO documents (collection, id, data) VALUES (?, ?, ?)",
                (self._name, str(oid), payload),
            )
            self._conn.commit()
            return InsertResult(oid)

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        async with self._lock:
            for doc in self._load_all():
                if _matches(doc, query):
                    return copy.deepcopy(doc)
            return None

    def find(self, query: dict[str, Any] | None = None) -> LocalCursor:
        query = query or {}
        matched = [copy.deepcopy(d) for d in self._load_all() if _matches(d, query)]
        return LocalCursor(matched)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: ReturnDocument = ReturnDocument.BEFORE,
    ) -> dict[str, Any] | None:
        async with self._lock:
            for doc in self._load_all():
                if _matches(doc, query):
                    before = copy.deepcopy(doc)
                    for field, delta in update.get("$inc", {}).items():
                        doc[field] = doc.get(field, 0) + delta
                    for field, val in update.get("$set", {}).items():
                        doc[field] = val
                    self._conn.execute(
                        "UPDATE documents SET data = ? WHERE collection = ? AND id = ?",
                        (json.dumps(_to_json_value(doc)), self._name, str(doc["_id"])),
                    )
                    self._conn.commit()
                    return copy.deepcopy(doc) if return_document == ReturnDocument.AFTER else before
            return None

    async def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> None:
        await self.find_one_and_update(query, update)


class LocalSQLiteDatabase:
    def __init__(self, db_path: str):
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = asyncio.Lock()
        self.users = SQLiteCollection(self._conn, self._lock, "users", unique_key_tuples=(("identifier",),))
        self.shops = SQLiteCollection(self._conn, self._lock, "shops", unique_key_tuples=(("owner_id",),))
        self.products = SQLiteCollection(self._conn, self._lock, "products", unique_key_tuples=(("shop_id", "sku"),))
        self.orders = SQLiteCollection(self._conn, self._lock, "orders", unique_key_tuples=(("shop_id", "invoice_number"),))
        self.stock_movements = SQLiteCollection(self._conn, self._lock, "stock_movements")
        self.customers = SQLiteCollection(self._conn, self._lock, "customers")
        self.campaigns = SQLiteCollection(self._conn, self._lock, "campaigns")
        self.reorder_drafts = SQLiteCollection(self._conn, self._lock, "reorder_drafts", unique_key_tuples=(("shop_id",),))
        self.khata_transactions = SQLiteCollection(self._conn, self._lock, "khata_transactions")
        self.expenses = SQLiteCollection(self._conn, self._lock, "expenses")
        self.cash_closings = SQLiteCollection(self._conn, self._lock, "cash_closings", unique_key_tuples=(("shop_id", "date"),))
        self.purchases = SQLiteCollection(self._conn, self._lock, "purchases")
        self.app_secrets = SQLiteCollection(self._conn, self._lock, "app_secrets", unique_key_tuples=(("key",),))

    def close(self) -> None:
        self._conn.close()
