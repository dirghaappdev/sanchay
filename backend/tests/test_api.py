import copy
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.local_db import LocalSQLiteDatabase
from app.main import app


class InsertResult:
    def __init__(self, inserted_id: ObjectId):
        self.inserted_id = inserted_id


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]):
        self._docs = docs

    def sort(self, field: str, direction: int) -> "FakeCursor":
        self._docs.sort(key=lambda d: d.get(field), reverse=(direction < 0))
        return self

    async def to_list(self, length: int = 100) -> list[dict[str, Any]]:
        return [copy.deepcopy(d) for d in self._docs[:length]]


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


class FakeCollection:
    def __init__(self, unique_key_tuples: tuple[tuple[str, ...], ...] = ()):
        self._docs: list[dict[str, Any]] = []
        self._unique_key_tuples = unique_key_tuples

    async def insert_one(self, doc: dict[str, Any]) -> InsertResult:
        for key_tuple in self._unique_key_tuples:
            if any(
                all(existing.get(k) == doc.get(k) for k in key_tuple)
                for existing in self._docs
            ):
                raise DuplicateKeyError(f"Duplicate {key_tuple}")
        stored = copy.deepcopy(doc)
        stored["_id"] = stored.get("_id") or ObjectId()
        self._docs.append(stored)
        return InsertResult(stored["_id"])

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query: dict[str, Any] | None = None) -> FakeCursor:
        query = query or {}
        matched = [copy.deepcopy(d) for d in self._docs if _matches(d, query)]
        return FakeCursor(matched)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: ReturnDocument = ReturnDocument.BEFORE,
    ) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches(doc, query):
                before = copy.deepcopy(doc)
                for field, delta in update.get("$inc", {}).items():
                    doc[field] = doc.get(field, 0) + delta
                for field, val in update.get("$set", {}).items():
                    doc[field] = val
                return copy.deepcopy(doc) if return_document == ReturnDocument.AFTER else before
        return None

    async def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> None:
        await self.find_one_and_update(query, update)


class FakeDatabase:
    def __init__(self) -> None:
        self.users = FakeCollection(unique_key_tuples=(("identifier",),))
        self.shops = FakeCollection(unique_key_tuples=(("owner_id",),))
        self.products = FakeCollection(unique_key_tuples=(("shop_id", "sku"),))
        self.orders = FakeCollection(unique_key_tuples=(("shop_id", "invoice_number"),))
        self.stock_movements = FakeCollection()


class SanchayApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake_db = FakeDatabase()
        app.dependency_overrides[get_database] = lambda: self.fake_db
        self.client = TestClient(app, raise_server_exceptions=True)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_web_app_and_health(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        web = self.client.get("/")
        self.assertEqual(web.status_code, 200)
        self.assertIn("Sanchay", web.text)

    def test_phone_password_and_theme_validation(self) -> None:
        bad_phone = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "12345", "password": "Password1"},
        )
        self.assertEqual(bad_phone.status_code, 422)

        bad_pw = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "9876543210", "password": "onlyletters"},
        )
        self.assertEqual(bad_pw.status_code, 422)

        ok = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "9876543210", "password": "Pass123"},
        )
        self.assertEqual(ok.status_code, 201)
        headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}

        bad_shop_phone = self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Glow Shop", "phone": "123"},
        )
        self.assertEqual(bad_shop_phone.status_code, 422)

        good_shop = self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Glow Shop", "phone": "9876543210", "theme_palette": "emerald"},
        )
        self.assertEqual(good_shop.status_code, 200)
        self.assertEqual(good_shop.json()["theme_palette"], "emerald")

    def test_auth_shop_setup_and_multi_tenant_flow(self) -> None:
        # 1. Signup vendor 1
        signup = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Priya Deshmukh",
                "identifier": "9876543210",
                "password": "secret123",
            },
        )
        self.assertEqual(signup.status_code, 201, signup.text)
        auth_data = signup.json()
        self.assertIsNone(auth_data["shop"])
        headers = {"Authorization": f"Bearer {auth_data['access_token']}"}

        # 2. Products blocked until shop setup is complete
        pre_setup = self.client.get("/api/products", headers=headers)
        self.assertEqual(pre_setup.status_code, 400)

        # 3. Setup shop profile
        shop_resp = self.client.put(
            "/api/shop",
            headers=headers,
            json={
                "shop_name": "Sanchay Beauty & Gifts",
                "shop_type": "General, Cosmetic & Gift Shoppee",
                "phone": "9876543210",
                "city": "Pune",
                "upi_id": "sanchay@upi",
                "currency_symbol": "₹",
                "gift_wrap_fee": 25.0,
                "invoice_prefix": "SBG",
            },
        )
        self.assertEqual(shop_resp.status_code, 200, shop_resp.text)
        self.assertEqual(shop_resp.json()["invoice_prefix"], "SBG")

        # 4. Login returns user + shop
        login_resp = self.client.post(
            "/api/auth/login",
            json={"identifier": "9876543210", "password": "secret123"},
        )
        self.assertEqual(login_resp.status_code, 200, login_resp.text)
        self.assertEqual(login_resp.json()["shop"]["shop_name"], "Sanchay Beauty & Gifts")

        # 5. Add products
        r1 = self.client.post(
            "/api/products",
            headers=headers,
            json={
                "sku": "LIP-RUBY",
                "name": "Matte Lipstick",
                "brand": "Lakme",
                "variant": "Ruby Red",
                "category": "Cosmetics",
                "unit": "pcs",
                "expiry_date": "2028-06",
                "cost_price": 200,
                "selling_price": 325,
                "stock_qty": 20,
                "low_stock_threshold": 5,
            },
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        lip = r1.json()

        # 6. Create order with gift wrap
        order_resp = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_name": "Sneha",
                "items": [{"product_id": lip["id"], "quantity": 2}],
                "gift_wrap_charge": 25.0,
                "discount_amount": 0.0,
                "payment_mode": "UPI",
            },
        )
        self.assertEqual(order_resp.status_code, 201, order_resp.text)
        order = order_resp.json()
        self.assertTrue(order["invoice_number"].startswith("SBG-"))
        self.assertEqual(order["total_amount"], 675.0)

        # 7. Second vendor isolation check
        signup2 = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Rahul", "identifier": "rahul@shop.in", "password": "password123"},
        )
        headers2 = {"Authorization": f"Bearer {signup2.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers2, json={"shop_name": "Rahul Gifts"})
        list2 = self.client.get("/api/products", headers=headers2).json()
        self.assertEqual(len(list2), 0)

    def test_sqlite_disk_persistence_survives_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = str(Path(tmpdir) / "persist.db")
            db1 = LocalSQLiteDatabase(db_file)
            app.dependency_overrides[get_database] = lambda: db1
            signup = self.client.post(
                "/api/auth/signup",
                json={"full_name": "Asha", "identifier": "asha@sanchay.in", "password": "password123"},
            )
            self.assertEqual(signup.status_code, 201)
            headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
            self.client.put("/api/shop", headers=headers, json={"shop_name": "Asha Cosmetics"})
            self.client.post(
                "/api/products",
                headers=headers,
                json={"sku": "KAJ-01", "name": "Kajal", "cost_price": 80, "selling_price": 120, "stock_qty": 15},
            )
            db1.close()

            # Reopen fresh database instance from same disk file
            db2 = LocalSQLiteDatabase(db_file)
            app.dependency_overrides[get_database] = lambda: db2
            products = self.client.get("/api/products", headers=headers).json()
            self.assertEqual(len(products), 1)
            self.assertEqual(products[0]["name"], "Kajal")
            self.assertEqual(products[0]["stock_qty"], 15)
            db2.close()


if __name__ == "__main__":
    unittest.main()
