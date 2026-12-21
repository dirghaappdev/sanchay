import asyncio
import copy
import json
import re
import ssl
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlencode, urlparse, urlunparse

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

_SAFE_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_DOLLAR_PARAM_RE = re.compile(r"\$(\d+)")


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


def _decode_jsonb(raw: Any) -> dict[str, Any]:
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    doc = _from_json_value(parsed)
    return doc if isinstance(doc, dict) else {}


def _normalize_postgres_dsn(dsn: str) -> tuple[str, dict[str, Any]]:
    clean = dsn.strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean[len("postgres://") :]
    parsed = urlparse(clean)
    query = parse_qs(parsed.query, keep_blank_values=True)
    connect_kwargs: dict[str, Any] = {}

    ssl_modes = query.pop("sslmode", None)
    # asyncpg rejects channel_binding in some DSNs; handle SSL cleanly via kwargs
    query.pop("channel_binding", None)

    if ssl_modes:
        mode = ssl_modes[-1].lower()
        if mode in {"require", "verify-ca", "verify-full", "prefer", "allow"}:
            connect_kwargs["ssl"] = "require" if mode in {"require", "prefer", "allow"} else mode
        elif mode == "disable":
            connect_kwargs["ssl"] = False
    elif parsed.hostname and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        connect_kwargs["ssl"] = "require"

    new_query = urlencode([(k, v) for k, vals in query.items() for v in vals])
    normalized = urlunparse(parsed._replace(query=new_query))
    return normalized, connect_kwargs


def _dollars_to_format(sql: str, params: list[Any]) -> tuple[str, tuple[Any, ...]]:
    ordered: list[Any] = []

    def _repl(match: re.Match[str]) -> str:
        idx = int(match.group(1)) - 1
        ordered.append(params[idx])
        return "%s"

    converted_sql = _DOLLAR_PARAM_RE.sub(_repl, sql)
    return converted_sql, tuple(ordered)


@dataclass(frozen=True)
class TableSpec:
    name: str
    columns: dict[str, str]  # column_name -> 'text' | 'int' | 'bool' | 'timestamptz'
    ddl: str


TABLE_SPECS: dict[str, TableSpec] = {
    "users": TableSpec(
        name="users",
        columns={"id": "text", "identifier": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            identifier TEXT UNIQUE NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        """,
    ),
    "shops": TableSpec(
        name="shops",
        columns={"id": "text", "owner_id": "text", "created_at": "timestamptz", "updated_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS shops (
            id TEXT PRIMARY KEY,
            owner_id TEXT UNIQUE NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        """,
    ),
    "products": TableSpec(
        name="products",
        columns={
            "id": "text",
            "shop_id": "text",
            "sku": "text",
            "name": "text",
            "brand": "text",
            "variant": "text",
            "category": "text",
            "stock_qty": "int",
            "is_active": "bool",
            "created_at": "timestamptz",
            "updated_at": "timestamptz",
        },
        ddl="""
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            sku TEXT NOT NULL,
            name TEXT NOT NULL,
            brand TEXT NOT NULL DEFAULT '',
            variant TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'Cosmetics',
            stock_qty INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL,
            UNIQUE (shop_id, sku)
        );
        CREATE INDEX IF NOT EXISTS idx_products_shop_name ON products (shop_id, name);
        CREATE INDEX IF NOT EXISTS idx_products_shop_stock ON products (shop_id, stock_qty);
        """,
    ),
    "orders": TableSpec(
        name="orders",
        columns={
            "id": "text",
            "shop_id": "text",
            "customer_id": "text",
            "invoice_number": "text",
            "status": "text",
            "created_at": "timestamptz",
        },
        ddl="""
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            customer_id TEXT,
            invoice_number TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL,
            UNIQUE (shop_id, invoice_number)
        );
        CREATE INDEX IF NOT EXISTS idx_orders_shop_created ON orders (shop_id, created_at DESC);
        """,
    ),
    "stock_movements": TableSpec(
        name="stock_movements",
        columns={"id": "text", "shop_id": "text", "product_id": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS stock_movements (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            product_id TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_movements_shop_created ON stock_movements (shop_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_movements_shop_product ON stock_movements (shop_id, product_id);
        """,
    ),
    "customers": TableSpec(
        name="customers",
        columns={
            "id": "text",
            "shop_id": "text",
            "name": "text",
            "name_lower": "text",
            "phone": "text",
            "created_at": "timestamptz",
            "updated_at": "timestamptz",
        },
        ddl="""
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            name TEXT NOT NULL,
            name_lower TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_customers_shop_name ON customers (shop_id, name_lower);
        CREATE INDEX IF NOT EXISTS idx_customers_shop_phone ON customers (shop_id, phone);
        """,
    ),
    "campaigns": TableSpec(
        name="campaigns",
        columns={"id": "text", "shop_id": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS campaigns (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_campaigns_shop_created ON campaigns (shop_id, created_at DESC);
        """,
    ),
    "reorder_drafts": TableSpec(
        name="reorder_drafts",
        columns={"id": "text", "shop_id": "text", "updated_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS reorder_drafts (
            id TEXT PRIMARY KEY,
            shop_id TEXT UNIQUE NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        """,
    ),
    "khata_transactions": TableSpec(
        name="khata_transactions",
        columns={
            "id": "text",
            "shop_id": "text",
            "customer_id": "text",
            "entry_type": "text",
            "created_at": "timestamptz",
        },
        ddl="""
        CREATE TABLE IF NOT EXISTS khata_transactions (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            entry_type TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_khata_shop_created ON khata_transactions (shop_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_khata_shop_cust ON khata_transactions (shop_id, customer_id);
        """,
    ),
    "expenses": TableSpec(
        name="expenses",
        columns={"id": "text", "shop_id": "text", "category": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS expenses (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'General',
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_expenses_shop_created ON expenses (shop_id, created_at DESC);
        """,
    ),
    "cash_closings": TableSpec(
        name="cash_closings",
        columns={"id": "text", "shop_id": "text", "date": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS cash_closings (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            date TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL,
            UNIQUE (shop_id, date)
        );
        """,
    ),
    "purchases": TableSpec(
        name="purchases",
        columns={"id": "text", "shop_id": "text", "supplier_name": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS purchases (
            id TEXT PRIMARY KEY,
            shop_id TEXT NOT NULL,
            supplier_name TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_purchases_shop_created ON purchases (shop_id, created_at DESC);
        """,
    ),
    "app_secrets": TableSpec(
        name="app_secrets",
        columns={"id": "text", "key": "text", "created_at": "timestamptz"},
        ddl="""
        CREATE TABLE IF NOT EXISTS app_secrets (
            id TEXT PRIMARY KEY,
            key TEXT UNIQUE NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            data JSONB NOT NULL
        );
        """,
    ),
}


def _coerce_col_value(col_type: str, value: Any) -> Any:
    if value is None:
        return None
    if col_type == "text":
        return str(value)
    if col_type == "int":
        return int(value)
    if col_type == "bool":
        return bool(value)
    if col_type == "timestamptz":
        if isinstance(value, str):
            dt = datetime.fromisoformat(value)
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        if isinstance(value, datetime):
            return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return value


def _build_where(spec: TableSpec, query: dict[str, Any] | None, params: list[Any]) -> str:
    if not query:
        return "TRUE"
    clauses: list[str] = []
    for raw_key, expected in query.items():
        if raw_key == "$or":
            sub_clauses = [f"({_build_where(spec, sub, params)})" for sub in expected]
            clauses.append("(" + " OR ".join(sub_clauses) + ")" if sub_clauses else "FALSE")
            continue

        col_name = "id" if raw_key == "_id" else raw_key
        if not _SAFE_IDENT_RE.match(col_name):
            raise ValueError(f"Unsupported query field: {raw_key}")

        col_type = spec.columns.get(col_name)
        lhs = col_name if col_type else f"(data->>'{col_name}')"

        if isinstance(expected, dict):
            for op, op_val in expected.items():
                if op == "$gte":
                    params.append(_coerce_col_value(col_type or "text", op_val))
                    clauses.append(f"{lhs} >= ${len(params)}")
                elif op == "$lt":
                    params.append(_coerce_col_value(col_type or "text", op_val))
                    clauses.append(f"{lhs} < ${len(params)}")
                elif op == "$regex":
                    opts = str(expected.get("$options", ""))
                    pg_op = "~*" if "i" in opts else "~"
                    params.append(str(op_val))
                    clauses.append(f"{lhs} {pg_op} ${len(params)}")
                elif op == "$options":
                    continue
                else:
                    raise ValueError(f"Unsupported query operator: {op}")
        else:
            if expected is None:
                clauses.append(f"{lhs} IS NULL")
            else:
                params.append(_coerce_col_value(col_type or "text", expected))
                clauses.append(f"{lhs} = ${len(params)}")

    return " AND ".join(clauses) if clauses else "TRUE"


def _build_order_by(spec: TableSpec, sorts: list[tuple[str, int]]) -> str:
    if not sorts:
        return ""
    parts: list[str] = []
    for raw_field, direction in sorts:
        col_name = "id" if raw_field == "_id" else raw_field
        if not _SAFE_IDENT_RE.match(col_name):
            raise ValueError(f"Unsupported sort field: {raw_field}")
        col_type = spec.columns.get(col_name)
        expr = col_name if col_type else f"(data->>'{col_name}')"
        parts.append(f"{expr} {'DESC' if direction < 0 else 'ASC'}")
    return " ORDER BY " + ", ".join(parts)


class _BackendAdapter:
    async def fetch_rows(self, sql: str, params: list[Any]) -> list[dict[str, Any]]: ...
    async def fetch_val(self, sql: str, params: list[Any]) -> Any: ...
    async def execute(self, sql: str, params: list[Any]) -> None: ...
    async def find_and_update_tx(
        self,
        select_sql: str,
        select_params: list[Any],
        build_update_fn: Callable[[dict[str, Any]], tuple[str, list[Any], dict[str, Any]]],
    ) -> tuple[dict[str, Any], dict[str, Any]] | None: ...
    async def execute_ddl(self, ddl: str) -> None: ...
    async def close(self) -> None: ...


class _AsyncpgAdapter(_BackendAdapter):
    def __init__(self, pool: Any, asyncpg_mod: Any):
        self._pool = pool
        self._unique_exc = asyncpg_mod.UniqueViolationError
        self._transient_excs = (
            asyncpg_mod.ConnectionDoesNotExistError,
            asyncpg_mod.ConnectionFailureError,
            asyncpg_mod.InterfaceError,
            OSError,
        )

    async def _run_retry(self, fn: Callable[[], Any]) -> Any:
        for attempt in range(3):
            try:
                return await fn()
            except self._transient_excs:
                if attempt >= 2:
                    raise
                try:
                    await self._pool.expire_connections()
                except Exception:
                    pass
                await asyncio.sleep(0.3 * (attempt + 1))

    async def fetch_rows(self, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        async def _op() -> list[dict[str, Any]]:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(sql, *params)
            return [dict(r) for r in rows]

        return await self._run_retry(_op)

    async def fetch_val(self, sql: str, params: list[Any]) -> Any:
        async def _op() -> Any:
            async with self._pool.acquire() as conn:
                return await conn.fetchval(sql, *params)

        return await self._run_retry(_op)

    async def execute(self, sql: str, params: list[Any]) -> None:
        async def _op() -> None:
            try:
                async with self._pool.acquire() as conn:
                    await conn.execute(sql, *params)
            except self._unique_exc as exc:
                raise DuplicateKeyError(str(exc)) from exc

        await self._run_retry(_op)

    async def find_and_update_tx(
        self,
        select_sql: str,
        select_params: list[Any],
        build_update_fn: Callable[[dict[str, Any]], tuple[str, list[Any], dict[str, Any]]],
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        async def _op() -> tuple[dict[str, Any], dict[str, Any]] | None:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    row = await conn.fetchrow(select_sql, *select_params)
                    if not row:
                        return None
                    before_raw = _decode_jsonb(row["data"])
                    before = copy.deepcopy(before_raw)
                    upd_sql, upd_params, after = build_update_fn(dict(row))
                    try:
                        await conn.execute(upd_sql, *upd_params)
                    except self._unique_exc as exc:
                        raise DuplicateKeyError(str(exc)) from exc
                    return before, after

        return await self._run_retry(_op)

    async def execute_ddl(self, ddl: str) -> None:
        async def _op() -> None:
            async with self._pool.acquire() as conn:
                await conn.execute(ddl)

        await self._run_retry(_op)

    async def close(self) -> None:
        await self._pool.close()


class _Pg8000Adapter(_BackendAdapter):
    """Pure-Python pg8000 adapter for platforms where Cython extensions are blocked."""

    def __init__(self, dsn: str, connect_kwargs: dict[str, Any]):
        import pg8000.dbapi

        self._pg = pg8000.dbapi
        parsed = urlparse(dsn)
        self._host = parsed.hostname or "localhost"
        self._port = int(parsed.port or 5432)
        self._database = (parsed.path or "/postgres").lstrip("/") or "postgres"
        self._user = unquote(parsed.username or "postgres")
        self._password = unquote(parsed.password or "")
        ssl_opt = connect_kwargs.get("ssl")
        if ssl_opt and ssl_opt is not False:
            self._ssl_ctx: ssl.SSLContext | None = ssl.create_default_context()
        else:
            self._ssl_ctx = None
        self._lock = threading.Lock()
        self._conn = self._open_conn()

    def _open_conn(self) -> Any:
        conn = self._pg.connect(
            user=self._user,
            password=self._password,
            host=self._host,
            port=self._port,
            database=self._database,
            ssl_context=self._ssl_ctx,
            timeout=15,
        )
        conn.autocommit = True
        return conn

    def _ensure_conn(self) -> Any:
        try:
            cur = self._conn.cursor()
            cur.execute("SELECT 1")
            cur.close()
        except Exception:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = self._open_conn()
        return self._conn

    @staticmethod
    def _is_unique_violation(exc: BaseException) -> bool:
        for arg in getattr(exc, "args", ()):
            if isinstance(arg, dict) and arg.get("C") == "23505":
                return True
        return "23505" in str(exc) or "duplicate key value" in str(exc).lower()

    def _sync_fetch_rows(self, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        q_sql, q_params = _dollars_to_format(sql, params)
        with self._lock:
            conn = self._ensure_conn()
            cur = conn.cursor()
            try:
                cur.execute(q_sql, q_params)
                cols = [d[0] for d in (cur.description or [])]
                return [dict(zip(cols, row)) for row in cur.fetchall()]
            finally:
                cur.close()

    def _sync_fetch_val(self, sql: str, params: list[Any]) -> Any:
        q_sql, q_params = _dollars_to_format(sql, params)
        with self._lock:
            conn = self._ensure_conn()
            cur = conn.cursor()
            try:
                cur.execute(q_sql, q_params)
                row = cur.fetchone()
                return row[0] if row else None
            finally:
                cur.close()

    def _sync_execute(self, sql: str, params: list[Any]) -> None:
        q_sql, q_params = _dollars_to_format(sql, params)
        with self._lock:
            conn = self._ensure_conn()
            cur = conn.cursor()
            try:
                cur.execute(q_sql, q_params)
            except self._pg.Error as exc:
                if self._is_unique_violation(exc):
                    raise DuplicateKeyError(str(exc)) from exc
                raise
            finally:
                cur.close()

    def _sync_find_and_update_tx(
        self,
        select_sql: str,
        select_params: list[Any],
        build_update_fn: Callable[[dict[str, Any]], tuple[str, list[Any], dict[str, Any]]],
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        s_sql, s_params = _dollars_to_format(select_sql, select_params)
        with self._lock:
            conn = self._ensure_conn()
            conn.autocommit = False
            cur = conn.cursor()
            try:
                cur.execute(s_sql, s_params)
                cols = [d[0] for d in (cur.description or [])]
                row = cur.fetchone()
                if not row:
                    conn.rollback()
                    return None
                row_dict = dict(zip(cols, row))
                before = _decode_jsonb(row_dict["data"])
                upd_sql, upd_params, after = build_update_fn(row_dict)
                u_sql, u_params = _dollars_to_format(upd_sql, upd_params)
                cur.execute(u_sql, u_params)
                conn.commit()
                return before, after
            except self._pg.Error as exc:
                conn.rollback()
                if self._is_unique_violation(exc):
                    raise DuplicateKeyError(str(exc)) from exc
                raise
            except Exception:
                conn.rollback()
                raise
            finally:
                cur.close()
                conn.autocommit = True

    def _sync_execute_ddl(self, ddl: str) -> None:
        statements = [s.strip() for s in ddl.split(";") if s.strip()]
        with self._lock:
            conn = self._ensure_conn()
            cur = conn.cursor()
            try:
                for stmt in statements:
                    cur.execute(stmt)
            finally:
                cur.close()

    async def fetch_rows(self, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._sync_fetch_rows, sql, params)

    async def fetch_val(self, sql: str, params: list[Any]) -> Any:
        return await asyncio.to_thread(self._sync_fetch_val, sql, params)

    async def execute(self, sql: str, params: list[Any]) -> None:
        await asyncio.to_thread(self._sync_execute, sql, params)

    async def find_and_update_tx(
        self,
        select_sql: str,
        select_params: list[Any],
        build_update_fn: Callable[[dict[str, Any]], tuple[str, list[Any], dict[str, Any]]],
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        return await asyncio.to_thread(self._sync_find_and_update_tx, select_sql, select_params, build_update_fn)

    async def execute_ddl(self, ddl: str) -> None:
        await asyncio.to_thread(self._sync_execute_ddl, ddl)

    async def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass


class InsertResult:
    def __init__(self, inserted_id: ObjectId):
        self.inserted_id = inserted_id


class PostgresCursor:
    def __init__(self, collection: "PostgresCollection", query: dict[str, Any] | None = None):
        self._collection = collection
        self._query = query or {}
        self._sorts: list[tuple[str, int]] = []

    def sort(self, field: str, direction: int) -> "PostgresCursor":
        self._sorts.append((field, direction))
        return self

    async def to_list(self, length: int = 100) -> list[dict[str, Any]]:
        params: list[Any] = []
        where_sql = _build_where(self._collection.spec, self._query, params)
        order_sql = _build_order_by(self._collection.spec, self._sorts)
        params.append(int(length))
        sql = f"SELECT data FROM {self._collection.spec.name} WHERE {where_sql}{order_sql} LIMIT ${len(params)}"
        rows = await self._collection.adapter.fetch_rows(sql, params)
        return [_decode_jsonb(r["data"]) for r in rows]


class PostgresCollection:
    def __init__(self, adapter: _BackendAdapter, spec: TableSpec):
        self.adapter = adapter
        self.spec = spec

    async def count_documents(self, query: dict[str, Any]) -> int:
        params: list[Any] = []
        where_sql = _build_where(self.spec, query, params)
        sql = f"SELECT COUNT(*) AS cnt FROM {self.spec.name} WHERE {where_sql}"
        val = await self.adapter.fetch_val(sql, params)
        return int(val or 0)

    async def insert_one(self, doc: dict[str, Any]) -> InsertResult:
        stored = copy.deepcopy(doc)
        oid = stored.get("_id")
        if oid is None:
            oid = ObjectId()
        elif isinstance(oid, str) and ObjectId.is_valid(oid):
            oid = ObjectId(oid)
        stored["_id"] = oid

        now = datetime.now(timezone.utc)
        col_names: list[str] = []
        col_values: list[Any] = []
        for col, col_type in self.spec.columns.items():
            col_names.append(col)
            if col == "id":
                col_values.append(str(oid))
            elif col in stored:
                col_values.append(_coerce_col_value(col_type, stored[col]))
            elif col in {"created_at", "updated_at"}:
                col_values.append(now)
            elif col_type == "int":
                col_values.append(0)
            elif col_type == "bool":
                col_values.append(True)
            else:
                col_values.append("" if col != "customer_id" else None)

        col_names.append("data")
        col_values.append(json.dumps(_to_json_value(stored)))

        placeholders = ", ".join(
            f"${i + 1}::jsonb" if name == "data" else f"${i + 1}"
            for i, name in enumerate(col_names)
        )
        sql = f"INSERT INTO {self.spec.name} ({', '.join(col_names)}) VALUES ({placeholders})"
        await self.adapter.execute(sql, col_values)
        return InsertResult(oid)

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        params: list[Any] = []
        where_sql = _build_where(self.spec, query, params)
        sql = f"SELECT data FROM {self.spec.name} WHERE {where_sql} LIMIT 1"
        rows = await self.adapter.fetch_rows(sql, params)
        return _decode_jsonb(rows[0]["data"]) if rows else None

    def find(self, query: dict[str, Any] | None = None) -> PostgresCursor:
        return PostgresCursor(self, query)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: ReturnDocument = ReturnDocument.BEFORE,
    ) -> dict[str, Any] | None:
        params: list[Any] = []
        where_sql = _build_where(self.spec, query, params)
        select_sql = f"SELECT id, data FROM {self.spec.name} WHERE {where_sql} ORDER BY id LIMIT 1 FOR UPDATE"

        def _build_update(row: dict[str, Any]) -> tuple[str, list[Any], dict[str, Any]]:
            doc = _decode_jsonb(row["data"])
            for field, delta in update.get("$inc", {}).items():
                doc[field] = doc.get(field, 0) + delta
            for field, val in update.get("$set", {}).items():
                doc[field] = val

            set_parts: list[str] = []
            upd_params: list[Any] = [row["id"]]
            for col, col_type in self.spec.columns.items():
                if col == "id":
                    continue
                if col in doc:
                    upd_params.append(_coerce_col_value(col_type, doc[col]))
                    set_parts.append(f"{col} = ${len(upd_params)}")
            upd_params.append(json.dumps(_to_json_value(doc)))
            set_parts.append(f"data = ${len(upd_params)}::jsonb")
            update_sql = f"UPDATE {self.spec.name} SET {', '.join(set_parts)} WHERE id = $1"
            return update_sql, upd_params, copy.deepcopy(doc)

        res = await self.adapter.find_and_update_tx(select_sql, params, _build_update)
        if not res:
            return None
        before, after = res
        return copy.deepcopy(after if return_document == ReturnDocument.AFTER else before)

    async def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> None:
        await self.find_one_and_update(query, update)


class PostgresDatabase:
    def __init__(self, dsn: str):
        self._raw_dsn = dsn
        self._adapter: _BackendAdapter | None = None
        self.users: PostgresCollection
        self.shops: PostgresCollection
        self.products: PostgresCollection
        self.orders: PostgresCollection
        self.stock_movements: PostgresCollection
        self.customers: PostgresCollection
        self.campaigns: PostgresCollection
        self.reorder_drafts: PostgresCollection
        self.khata_transactions: PostgresCollection
        self.expenses: PostgresCollection
        self.cash_closings: PostgresCollection
        self.purchases: PostgresCollection
        self.app_secrets: PostgresCollection

    async def connect(self) -> None:
        normalized_dsn, connect_kwargs = _normalize_postgres_dsn(self._raw_dsn)
        try:
            import asyncpg

            pool_kwargs = dict(connect_kwargs)
            if "-pooler" in normalized_dsn:
                pool_kwargs["statement_cache_size"] = 0
            pool = await asyncpg.create_pool(
                dsn=normalized_dsn,
                min_size=0,
                max_size=10,
                max_inactive_connection_lifetime=60.0,
                **pool_kwargs,
            )
            self._adapter = _AsyncpgAdapter(pool, asyncpg)
        except ImportError:
            self._adapter = _Pg8000Adapter(normalized_dsn, connect_kwargs)

        self.users = PostgresCollection(self._adapter, TABLE_SPECS["users"])
        self.shops = PostgresCollection(self._adapter, TABLE_SPECS["shops"])
        self.products = PostgresCollection(self._adapter, TABLE_SPECS["products"])
        self.orders = PostgresCollection(self._adapter, TABLE_SPECS["orders"])
        self.stock_movements = PostgresCollection(self._adapter, TABLE_SPECS["stock_movements"])
        self.customers = PostgresCollection(self._adapter, TABLE_SPECS["customers"])
        self.campaigns = PostgresCollection(self._adapter, TABLE_SPECS["campaigns"])
        self.reorder_drafts = PostgresCollection(self._adapter, TABLE_SPECS["reorder_drafts"])
        self.khata_transactions = PostgresCollection(self._adapter, TABLE_SPECS["khata_transactions"])
        self.expenses = PostgresCollection(self._adapter, TABLE_SPECS["expenses"])
        self.cash_closings = PostgresCollection(self._adapter, TABLE_SPECS["cash_closings"])
        self.purchases = PostgresCollection(self._adapter, TABLE_SPECS["purchases"])
        self.app_secrets = PostgresCollection(self._adapter, TABLE_SPECS["app_secrets"])
        await self.ensure_schema()

    async def ensure_schema(self) -> None:
        assert self._adapter is not None
        for spec in TABLE_SPECS.values():
            await self._adapter.execute_ddl(spec.ddl)

    async def close(self) -> None:
        if self._adapter is not None:
            await self._adapter.close()
            self._adapter = None
