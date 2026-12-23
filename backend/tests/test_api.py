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
from app.postgres_db import (
    TABLE_SPECS,
    PostgresCollection,
    _build_order_by,
    _build_where,
    _from_json_value,
    _normalize_postgres_dsn,
    _to_json_value,
)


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

    async def count_documents(self, query: dict[str, Any]) -> int:
        return sum(1 for d in self._docs if _matches(d, query))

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
        self.customers = FakeCollection()
        self.campaigns = FakeCollection()
        self.reorder_drafts = FakeCollection(unique_key_tuples=(("shop_id",),))
        self.khata_transactions = FakeCollection()
        self.expenses = FakeCollection()
        self.cash_closings = FakeCollection(unique_key_tuples=(("shop_id", "date"),))
        self.purchases = FakeCollection()
        self.app_secrets = FakeCollection(unique_key_tuples=(("key",),))


class SanchayApiTests(unittest.TestCase):
    def setUp(self) -> None:
        from app.security import rate_limiter

        rate_limiter.reset()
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
        self.assertIn("/sanchay-logo.jpg", web.text)
        self.assertIn("/sanchay-splash.gif", web.text)
        self.assertIn("sanchaySplashGif", web.text)
        self.assertIn("renderSplashScreen", web.text)
        self.assertIn("/app.css?v=1", web.text)
        self.assertIn("/qrcode.min.js", web.text)
        self.assertIn("function toggleDark", web.text)
        self.assertIn("function setPalette", web.text)
        self.assertIn("toggleAuthPinVisibility", web.text)
        self.assertIn("authFieldErrors", web.text)
        self.assertIn("handlePinBoxInput", web.text)
        self.assertIn("stockCatBar", web.text)
        self.assertIn("enforceTenDigits", web.text)
        self.assertIn("renderShopLoader", web.text)
        self.assertIn("shop-marquee-track", web.text)
        self.assertIn("handleBillPaidInput", web.text)
        self.assertIn("toastHost", web.text)
        self.assertIn("savingBill", web.text)
        self.assertIn("openAiAssistant", web.text)
        self.assertIn("toggleAiVoice", web.text)
        self.assertIn("openBarcodeScanner", web.text)
        self.assertIn("printBarcodeLabel", web.text)
        self.assertIn("createQrSvg", web.text)
        self.assertIn("downloadAccountantCsv", web.text)
        self.assertIn("submitCashClosing", web.text)
        self.assertIn("lookupBarcodeIntoAddForm", web.text)
        self.assertNotIn("Loading live data from backend", web.text)

        manifest = self.client.get("/manifest.json")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["short_name"], "Sanchay")

        sw = self.client.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("sanchay-shell", sw.text)

        logo = self.client.get("/sanchay-logo.jpg")
        self.assertEqual(logo.status_code, 200)
        self.assertEqual(logo.headers.get("content-type"), "image/jpeg")

        splash = self.client.get("/sanchay-splash.gif")
        self.assertEqual(splash.status_code, 200)
        self.assertEqual(splash.headers.get("content-type"), "image/gif")
        self.assertTrue(splash.content.startswith(b"GIF89a"))
        self.assertGreater(len(splash.content), 500_000)

        css = self.client.get("/app.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css.headers.get("content-type", ""))
        self.assertIn(".max-w-md", css.text)

        qr = self.client.get("/qrcode.min.js")
        self.assertEqual(qr.status_code, 200)
        self.assertGreater(len(qr.content), 10_000)

        favicon = self.client.get("/favicon.ico")
        self.assertEqual(favicon.status_code, 200)

    def test_phone_password_and_theme_validation(self) -> None:
        bad_email_signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "priya@sanchay.in", "password": "123456"},
        )
        self.assertEqual(bad_email_signup.status_code, 422)

        bad_email_login = self.client.post(
            "/api/auth/login",
            json={"identifier": "priya@sanchay.in", "password": "123456"},
        )
        self.assertEqual(bad_email_login.status_code, 422)

        bad_phone = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "12345", "password": "123456"},
        )
        self.assertEqual(bad_phone.status_code, 422)

        bad_pin_letters = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "9876543210", "password": "abc123"},
        )
        self.assertEqual(bad_pin_letters.status_code, 422)

        bad_pin_short = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "9876543210", "password": "12345"},
        )
        self.assertEqual(bad_pin_short.status_code, 422)

        bad_login_pin = self.client.post(
            "/api/auth/login",
            json={"identifier": "9876543210", "password": "pass"},
        )
        self.assertEqual(bad_login_pin.status_code, 422)

        ok = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Priya", "identifier": "9876543210", "password": "123456"},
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
        self.assertEqual(good_shop.json()["shop_logo"], "")

        bad_logo = self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Glow Shop", "shop_logo": "javascript:alert(1)"},
        )
        self.assertEqual(bad_logo.status_code, 422)

        good_logo = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        saved_logo = self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Glow Shop", "shop_logo": good_logo},
        )
        self.assertEqual(saved_logo.status_code, 200, saved_logo.text)
        self.assertEqual(saved_logo.json()["shop_logo"], good_logo)

    def test_auth_shop_setup_and_multi_tenant_flow(self) -> None:
        # 1. Signup vendor 1
        signup = self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Priya Deshmukh",
                "identifier": "9876543210",
                "password": "112233",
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
            json={"identifier": "9876543210", "password": "112233"},
        )
        self.assertEqual(login_resp.status_code, 200, login_resp.text)
        self.assertEqual(login_resp.json()["shop"]["shop_name"], "Sanchay Beauty & Gifts")
        headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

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
            json={"full_name": "Rahul", "identifier": "9111222333", "password": "654321"},
        )
        headers2 = {"Authorization": f"Bearer {signup2.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers2, json={"shop_name": "Rahul Gifts"})
        list2 = self.client.get("/api/products", headers=headers2).json()
        self.assertEqual(len(list2), 0)

    def test_single_active_session_enforcement(self) -> None:
        s1 = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Single User", "identifier": "9988776655", "password": "246810"},
        )
        self.assertEqual(s1.status_code, 201)
        token1 = s1.json()["access_token"]
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token1}"}).status_code, 200)

        # Second login with same credentials invalidates token1 immediately
        s2 = self.client.post(
            "/api/auth/login",
            json={"identifier": "9988776655", "password": "246810"},
        )
        self.assertEqual(s2.status_code, 200)
        token2 = s2.json()["access_token"]
        self.assertNotEqual(token1, token2)

        old_check = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token1}"})
        self.assertEqual(old_check.status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code, 200)

        # Manual logout also invalidates active session on the server
        out = self.client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token2}"})
        self.assertEqual(out.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code, 401)

    def test_reorder_customer_insights_and_offer_notifications(self) -> None:
        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Meera", "identifier": "9222333444", "password": "135790"},
        )
        self.assertEqual(signup.status_code, 201, signup.text)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Meera General Store", "shop_type": "Grocery & Kirana"},
        )

        # Create a low-stock product (stock 2 <= threshold 5) and a healthy-stock product
        low_prod = self.client.post(
            "/api/products",
            headers=headers,
            json={
                "sku": "RICE-5K",
                "name": "Basmati Rice",
                "category": "Staples",
                "cost_price": 400.0,
                "selling_price": 500.0,
                "stock_qty": 2,
                "low_stock_threshold": 5,
            },
        ).json()
        ok_prod = self.client.post(
            "/api/products",
            headers=headers,
            json={
                "sku": "OIL-1L",
                "name": "Mustard Oil",
                "category": "Staples",
                "cost_price": 120.0,
                "selling_price": 160.0,
                "stock_qty": 20,
                "low_stock_threshold": 5,
            },
        ).json()

        # Verify auto-prepared reorder list contains low-stock item
        reorder = self.client.get("/api/products/reorder-list", headers=headers)
        self.assertEqual(reorder.status_code, 200, reorder.text)
        reorder_items = reorder.json()
        self.assertEqual(len(reorder_items), 1)
        self.assertEqual(reorder_items[0]["product_id"], low_prod["id"])

        # Edit and persist reorder draft + custom item
        saved_reorder = self.client.put(
            "/api/products/reorder-list",
            headers=headers,
            json={
                "items": [
                    {
                        "product_id": low_prod["id"],
                        "sku": low_prod["sku"],
                        "product_name": low_prod["name"],
                        "current_stock": low_prod["stock_qty"],
                        "order_qty": 25,
                        "unit": "pcs",
                        "note": "Urgent wholesaler call",
                    }
                ]
            },
        )
        self.assertEqual(saved_reorder.status_code, 200, saved_reorder.text)
        self.assertEqual(saved_reorder.json()[0]["order_qty"], 25)
        self.assertEqual(saved_reorder.json()[0]["note"], "Urgent wholesaler call")

        # Create two orders for same customer with phone -> auto-upserts customer
        o1 = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_name": "Kiran Patel",
                "customer_phone": "9876543210",
                "items": [{"product_id": ok_prod["id"], "quantity": 2}],
                "payment_mode": "UPI",
            },
        )
        self.assertEqual(o1.status_code, 201, o1.text)
        self.assertEqual(o1.json()["customer_phone"], "9876543210")

        o2 = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_name": "Kiran Patel",
                "customer_phone": "9876543210",
                "items": [
                    {"product_id": ok_prod["id"], "quantity": 1},
                    {"product_id": low_prod["id"], "quantity": 1},
                ],
                "payment_mode": "CASH",
            },
        )
        self.assertEqual(o2.status_code, 201, o2.text)

        # Customer list & insights (recurring products + monthly buying)
        customers_resp = self.client.get("/api/customers", headers=headers)
        self.assertEqual(customers_resp.status_code, 200, customers_resp.text)
        customers = customers_resp.json()
        self.assertEqual(len(customers), 1)
        cust = customers[0]
        self.assertEqual(cust["phone"], "9876543210")
        self.assertEqual(cust["total_orders"], 2)
        self.assertEqual(cust["total_spent"], 980.0)

        insights_resp = self.client.get(f"/api/customers/{cust['id']}/insights", headers=headers)
        self.assertEqual(insights_resp.status_code, 200, insights_resp.text)
        insights = insights_resp.json()
        self.assertEqual(insights["recurring_products"][0]["product_name"], "Mustard Oil")
        self.assertEqual(insights["recurring_products"][0]["times_ordered"], 2)
        self.assertEqual(insights["recurring_products"][0]["total_units"], 3)
        self.assertEqual(len(insights["monthly_buying"]), 1)
        self.assertEqual(insights["monthly_buying"][0]["total_spent"], 980.0)

        # Sale / offer notification campaign
        offer_resp = self.client.post(
            "/api/notifications",
            headers=headers,
            json={"title": "Festive Mega Sale", "message": "Flat 15% off on staples", "promo_code": "FEST15"},
        )
        self.assertEqual(offer_resp.status_code, 201, offer_resp.text)
        offer = offer_resp.json()
        self.assertEqual(offer["recipients_count"], 1)
        self.assertEqual(offer["recipients"][0]["phone"], "9876543210")

        all_offers = self.client.get("/api/notifications", headers=headers)
        self.assertEqual(all_offers.status_code, 200)
        self.assertEqual(len(all_offers.json()), 1)

    def test_khata_credit_partial_payments_and_reversals(self) -> None:
        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Kiran", "identifier": "9333444555", "password": "456789"},
        )
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers, json={"shop_name": "Kiran Store"})
        prod = self.client.post(
            "/api/products",
            headers=headers,
            json={"sku": "DAL-1", "name": "Toor Dal", "cost_price": 100, "selling_price": 150, "stock_qty": 20},
        ).json()

        # Walk-in credit bill must be rejected without restoring missing customer
        bad_credit = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_name": "Walk-in Customer",
                "items": [{"product_id": prod["id"], "quantity": 1}],
                "payment_mode": "CREDIT",
            },
        )
        self.assertEqual(bad_credit.status_code, 400)

        # Partial payment order: total 300, paid 100, due 200
        partial = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_name": "Ramesh Joshi",
                "customer_phone": "9822001122",
                "items": [{"product_id": prod["id"], "quantity": 2}],
                "payment_mode": "UPI",
                "paid_amount": 100.0,
            },
        )
        self.assertEqual(partial.status_code, 201, partial.text)
        p_order = partial.json()
        self.assertEqual(p_order["total_amount"], 300.0)
        self.assertEqual(p_order["paid_amount"], 100.0)
        self.assertEqual(p_order["due_amount"], 200.0)

        # Check customer khata balance == 200.0
        custs = self.client.get("/api/customers", headers=headers).json()
        self.assertEqual(len(custs), 1)
        cid = custs[0]["id"]
        self.assertEqual(custs[0]["khata_balance"], 200.0)

        # Record repayment of 75.0 -> balance becomes 125.0
        repay = self.client.post(
            f"/api/customers/{cid}/khata",
            headers=headers,
            json={"amount": 75.0, "entry_type": "PAYMENT", "payment_mode": "CASH", "note": "Cash jama"},
        )
        self.assertEqual(repay.status_code, 201, repay.text)
        self.assertEqual(repay.json()["khata_balance"], 125.0)
        self.assertEqual(len(repay.json()["khata_history"]), 2)

        # Cancel the partial order -> reverses the 200.0 credit bill -> balance -75.0 (advance)
        cancel = self.client.post(f"/api/orders/{p_order['id']}/cancel", headers=headers)
        self.assertEqual(cancel.status_code, 200)
        insights_after = self.client.get(f"/api/customers/{cid}/insights", headers=headers).json()
        self.assertEqual(insights_after["khata_balance"], -75.0)

        # Record a CREDIT bill linked directly via customer_id -> bill no & amount added to customer's Khata
        credit_by_id = self.client.post(
            "/api/orders",
            headers=headers,
            json={
                "customer_id": cid,
                "items": [{"product_id": prod["id"], "quantity": 1}],
                "payment_mode": "CREDIT",
            },
        )
        self.assertEqual(credit_by_id.status_code, 201, credit_by_id.text)
        credit_order = credit_by_id.json()
        self.assertEqual(credit_order["due_amount"], 150.0)
        insights_final = self.client.get(f"/api/customers/{cid}/insights", headers=headers).json()
        self.assertEqual(insights_final["khata_balance"], 75.0)
        self.assertEqual(insights_final["khata_history"][0]["invoice_number"], credit_order["invoice_number"])

    def test_sqlite_disk_persistence_survives_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = str(Path(tmpdir) / "persist.db")
            db1 = LocalSQLiteDatabase(db_file)
            app.dependency_overrides[get_database] = lambda: db1
            signup = self.client.post(
                "/api/auth/signup",
                json={"full_name": "Asha", "identifier": "9444555666", "password": "987654"},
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

    def test_postgres_sql_compiler_dsn_and_json_helpers(self) -> None:
        dsn, kw = _normalize_postgres_dsn("postgres://u:p@ep-abc.us-east-2.aws.neon.tech/sanchay?sslmode=require&channel_binding=require")
        self.assertTrue(dsn.startswith("postgresql://"))
        self.assertNotIn("channel_binding", dsn)
        self.assertEqual(kw.get("ssl"), "require")

        oid = ObjectId()
        # Round-trip ObjectId + datetime JSONB conversion
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        encoded = _to_json_value({"_id": oid, "created_at": now, "nested": [{"_id": oid}]})
        decoded = _from_json_value(encoded)
        self.assertEqual(decoded["_id"], oid)
        self.assertEqual(decoded["created_at"], now)
        self.assertEqual(decoded["nested"][0]["_id"], oid)

        # Verify SQL WHERE & ORDER BY compiler uses typed indexed columns safely
        params: list[Any] = []
        where_sql = _build_where(
            TABLE_SPECS["products"],
            {
                "shop_id": "shop123",
                "is_active": True,
                "stock_qty": {"$gte": 2},
                "$or": [{"name": {"$regex": "lip", "$options": "i"}}, {"sku": {"$regex": "lip", "$options": "i"}}],
            },
            params,
        )
        self.assertIn("shop_id = $1", where_sql)
        self.assertIn("is_active = $2", where_sql)
        self.assertIn("stock_qty >= $3", where_sql)
        self.assertIn("name ~* $4", where_sql)
        self.assertEqual(params, ["shop123", True, 2, "lip", "lip"])
        self.assertEqual(_build_order_by(TABLE_SPECS["orders"], [("created_at", -1)]), " ORDER BY created_at DESC")
        self.assertEqual(len(TABLE_SPECS), 13)
        self.assertIn("app_secrets", TABLE_SPECS)

    def test_ai_voice_assistant_stock_billing_khata_and_analytics(self) -> None:
        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Neha", "identifier": "9555666777", "password": "246810"},
        )
        self.assertEqual(signup.status_code, 201)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers, json={"shop_name": "Neha Beauty Hub", "invoice_prefix": "NBH"})

        prod = self.client.post(
            "/api/products",
            headers=headers,
            json={
                "sku": "LIP-01",
                "name": "Matte Lipstick",
                "brand": "Lakme",
                "cost_price": 180,
                "selling_price": 300,
                "stock_qty": 10,
                "low_stock_threshold": 5,
            },
        ).json()

        # 1. Restock via spoken/text instruction
        restock = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Add 15 Matte Lipstick to stock"},
        )
        self.assertEqual(restock.status_code, 200, restock.text)
        self.assertTrue(restock.json()["success"])
        self.assertTrue(restock.json()["mutated"])
        self.assertEqual(restock.json()["updated_product"]["stock_qty"], 25)

        # 2. Reduce stock via instruction
        reduce_resp = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Reduce 5 Matte Lipstick from stock"},
        )
        self.assertEqual(reduce_resp.status_code, 200)
        self.assertEqual(reduce_resp.json()["updated_product"]["stock_qty"], 20)

        # 3. Issue bill with customer & payment mode
        bill_resp = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Create bill for 2 Matte Lipstick for Priya via UPI"},
        )
        self.assertEqual(bill_resp.status_code, 200, bill_resp.text)
        b_data = bill_resp.json()
        self.assertTrue(b_data["success"])
        self.assertTrue(b_data["mutated"])
        self.assertEqual(b_data["order"]["total_amount"], 600.0)
        self.assertEqual(b_data["order"]["payment_mode"], "UPI")
        self.assertEqual(b_data["order"]["customer_name"], "Priya")

        # 4. Issue Khata credit bill and then record Khata payment via AI
        khata_bill = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Issue bill for 1 Matte Lipstick for Priya khata"},
        )
        self.assertEqual(khata_bill.status_code, 200, khata_bill.text)
        self.assertEqual(khata_bill.json()["order"]["due_amount"], 300.0)

        khata_pay = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Priya paid 100 khata"},
        )
        self.assertEqual(khata_pay.status_code, 200, khata_pay.text)
        self.assertTrue(khata_pay.json()["success"])
        self.assertIn("200", khata_pay.json()["reply"])

        # 5. Daily analytics command
        ana = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Show today's daily analytics and top demanding product"},
        )
        self.assertEqual(ana.status_code, 200, ana.text)
        a_data = ana.json()
        self.assertTrue(a_data["success"])
        self.assertEqual(a_data["navigate_tab"], "reports")
        self.assertEqual(a_data["analytics"]["daily_summary"]["total_orders"], 2)
        self.assertEqual(a_data["analytics"]["daily_summary"]["total_revenue"], 900.0)
        self.assertEqual(a_data["analytics"]["top_demanding_products"][0]["product_name"], "Matte Lipstick")
        self.assertEqual(prod["sku"], "LIP-01")

        # 6. Hindi Devanagari voice command: restock, bill & daily analytics
        hi_restock = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "२० मैट लिपस्टिक स्टॉक में जोड़ो", "language": "hi"},
        )
        self.assertEqual(hi_restock.status_code, 200, hi_restock.text)
        self.assertTrue(hi_restock.json()["success"])
        self.assertEqual(hi_restock.json()["updated_product"]["stock_qty"], 37)
        self.assertIn("स्टॉक", hi_restock.json()["reply"])

        hi_bill = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "प्रिया के लिए २ लिपस्टिक का बिल बनाओ", "language": "hi"},
        )
        self.assertEqual(hi_bill.status_code, 200, hi_bill.text)
        self.assertTrue(hi_bill.json()["success"])
        self.assertEqual(hi_bill.json()["order"]["total_amount"], 600.0)
        self.assertEqual(hi_bill.json()["order"]["customer_name"], "Priya")
        self.assertIn("बिल", hi_bill.json()["reply"])

        # 7. Marathi Devanagari voice command: restock & daily analytics
        mr_restock = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "१० मॅट लिपस्टिक स्टॉकमध्ये वाढवा", "language": "mr"},
        )
        self.assertEqual(mr_restock.status_code, 200, mr_restock.text)
        self.assertTrue(mr_restock.json()["success"])
        self.assertEqual(mr_restock.json()["updated_product"]["stock_qty"], 45)
        self.assertIn("स्टॉक", mr_restock.json()["reply"])

        mr_ana = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "आजची विक्री आणि नफा दाखवा", "language": "mr"},
        )
        self.assertEqual(mr_ana.status_code, 200, mr_ana.text)
        self.assertTrue(mr_ana.json()["success"])
        self.assertEqual(mr_ana.json()["navigate_tab"], "reports")
        self.assertIn("आजचा अहवाल", mr_ana.json()["reply"])

    def test_gst_expenses_galla_suppliers_health_and_csv(self) -> None:
        from datetime import datetime, timedelta, timezone

        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Vikram", "identifier": "9666777888", "password": "135790"},
        )
        self.assertEqual(signup.status_code, 201)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put(
            "/api/shop",
            headers=headers,
            json={"shop_name": "Vikram Mart", "gst_number": "27ABCDE1234F1Z5", "upi_id": "vikram@upi", "invoice_prefix": "VKM"},
        )

        soon_exp = (datetime.now(timezone.utc) + timedelta(days=20)).strftime("%Y-%m-%d")
        prod = self.client.post(
            "/api/products",
            headers=headers,
            json={
                "sku": "FACE-01",
                "name": "Sunscreen SPF50",
                "hsn_code": "3304",
                "gst_percent": 18.0,
                "expiry_date": soon_exp,
                "cost_price": 150,
                "selling_price": 200,
                "stock_qty": 10,
            },
        ).json()
        self.assertEqual(prod["gst_percent"], 18.0)

        # Dead stock item (never sold)
        self.client.post(
            "/api/products",
            headers=headers,
            json={"sku": "OLD-01", "name": "Old Gift Frame", "cost_price": 300, "selling_price": 450, "stock_qty": 4},
        )

        # Bill 2 units of 200 = 400 taxable + 18% GST (72 -> CGST 36 + SGST 36) = 472 total
        order = self.client.post(
            "/api/orders",
            headers=headers,
            json={"customer_name": "Sneha", "items": [{"product_id": prod["id"], "quantity": 2}], "payment_mode": "CASH"},
        ).json()
        self.assertEqual(order["subtotal"], 400.0)
        self.assertEqual(order["tax_amount"], 72.0)
        self.assertEqual(order["cgst_amount"], 36.0)
        self.assertEqual(order["sgst_amount"], 36.0)
        self.assertEqual(order["total_amount"], 472.0)

        # Supplier purchase restocks +5 units and tracks remaining supplier Udhar
        purchase = self.client.post(
            "/api/finance/purchases",
            headers=headers,
            json={
                "supplier_name": "Metro Distributors",
                "invoice_number": "MD-991",
                "product_id": prod["id"],
                "restock_qty": 5,
                "total_amount": 1000.0,
                "paid_amount": 400.0,
            },
        )
        self.assertEqual(purchase.status_code, 201, purchase.text)
        self.assertEqual(purchase.json()["due_amount"], 600.0)
        updated_prod = self.client.get(f"/api/products/{prod['id']}", headers=headers).json()
        self.assertEqual(updated_prod["stock_qty"], 13)  # 10 - 2 + 5

        settled = self.client.post(
            f"/api/finance/purchases/{purchase.json()['id']}/pay",
            headers=headers,
            json={"amount": 600.0, "payment_mode": "UPI"},
        )
        self.assertEqual(settled.status_code, 200)
        self.assertEqual(settled.json()["due_amount"], 0.0)

        # Log daily expense and verify Galla register & closing
        exp = self.client.post(
            "/api/finance/expenses",
            headers=headers,
            json={"title": "Shop Tea & Delivery", "category": "Tea & Snacks", "amount": 100.0, "payment_mode": "CASH"},
        )
        self.assertEqual(exp.status_code, 201)

        reg = self.client.get("/api/finance/register?opening_cash=500", headers=headers).json()
        self.assertEqual(reg["cash_sales"], 472.0)
        self.assertEqual(reg["total_expenses"], 100.0)
        self.assertEqual(reg["expected_cash_in_drawer"], 872.0)  # 500 + 472 - 100
        self.assertEqual(reg["net_profit"], 0.0)  # gross_profit (400-300=100) - 100 = 0

        closing = self.client.post(
            "/api/finance/register/close",
            headers=headers,
            json={"opening_cash": 500.0, "actual_cash_counted": 870.0, "note": "Night close"},
        )
        self.assertEqual(closing.status_code, 201)
        self.assertEqual(closing.json()["difference"], -2.0)

        # Inventory health (expiry & dead stock)
        health = self.client.get("/api/analytics/inventory-health", headers=headers).json()
        self.assertEqual(health["total_expiring_count"], 1)
        self.assertEqual(health["expiring_products"][0]["product"]["sku"], "FACE-01")
        self.assertGreaterEqual(health["total_dead_stock_count"], 1)

        # CSV Export for CA
        csv_resp = self.client.get("/api/analytics/export-csv?days=30", headers=headers)
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.headers.get("content-type", ""))
        self.assertIn("SALE_BILL", csv_resp.text)
        self.assertIn("EXPENSE", csv_resp.text)
        self.assertIn("36.00", csv_resp.text)

        # AI voice expense + galla command
        ai_exp = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Add 50 courier expense", "language": "en"},
        )
        self.assertEqual(ai_exp.status_code, 200)
        self.assertTrue(ai_exp.json()["mutated"])
        ai_galla = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Show galla register", "language": "en"},
        )
        self.assertEqual(ai_galla.status_code, 200)
        self.assertIn("Expected Cash in Drawer", ai_galla.json()["reply"])

        # Barcode lookup: shop SKU match, embedded QR payload, and mocked external catalog
        from unittest.mock import patch
        from urllib.parse import quote

        shop_lookup = self.client.get("/api/products/barcode-lookup?code=FACE-01", headers=headers)
        self.assertEqual(shop_lookup.status_code, 200)
        self.assertTrue(shop_lookup.json()["found"])
        self.assertEqual(shop_lookup.json()["source"], "shop_inventory")
        self.assertEqual(shop_lookup.json()["selling_price"], 200.0)

        qr_lookup = self.client.get(
            "/api/products/barcode-lookup?code=" + quote('{"name":"Herbal Shampoo","brand":"Biotique","price":249}'),
            headers=headers,
        )
        self.assertEqual(qr_lookup.status_code, 200)
        self.assertTrue(qr_lookup.json()["found"])
        self.assertEqual(qr_lookup.json()["source"], "qr_payload")
        self.assertEqual(qr_lookup.json()["name"], "Herbal Shampoo")
        self.assertEqual(qr_lookup.json()["selling_price"], 249.0)

        with patch(
            "app.routers.products._lookup_external_barcode_sync",
            return_value={
                "source": "openbeautyfacts",
                "name": "Moisturizing Lip Balm",
                "brand": "Nivea",
                "variant": "4.8g",
                "category_hint": "Lip care",
                "note": "Auto-filled from openbeautyfacts.",
            },
        ):
            ext_lookup = self.client.get("/api/products/barcode-lookup?code=8901030123456", headers=headers)
            self.assertEqual(ext_lookup.status_code, 200)
            self.assertTrue(ext_lookup.json()["found"])
            self.assertEqual(ext_lookup.json()["name"], "Moisturizing Lip Balm")
            self.assertEqual(ext_lookup.json()["brand"], "Nivea")

        with patch("app.routers.products._lookup_external_barcode_sync", return_value=None):
            in_prefix = self.client.get("/api/products/barcode-lookup?code=8901030999999", headers=headers)
            self.assertEqual(in_prefix.status_code, 200)
            self.assertFalse(in_prefix.json()["found"])
            self.assertIn("890", in_prefix.json()["note"])

    def test_ai_full_app_multilingual_and_gemini_planner(self) -> None:
        from unittest.mock import patch
        from app.config import settings

        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Meera", "identifier": "9444555666", "password": "135790"},
        )
        self.assertEqual(signup.status_code, 201)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers, json={"shop_name": "Meera Cosmetics", "invoice_prefix": "MCR"})
        self.client.post(
            "/api/products",
            headers=headers,
            json={"sku": "LIP-99", "name": "Matte Lipstick", "brand": "Lakme", "cost_price": 150, "selling_price": 300, "stock_qty": 20},
        )

        # 1. Create Product via Marathi Devanagari command
        p_mr = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "नवीन प्रॉडक्ट जोडा Rose Water किंमत १२० स्टॉक २०", "language": "mr"},
        )
        self.assertEqual(p_mr.status_code, 200, p_mr.text)
        self.assertTrue(p_mr.json()["success"], p_mr.text)
        self.assertEqual(p_mr.json()["intent"], "CREATE_PRODUCT")
        self.assertEqual(p_mr.json()["updated_product"]["selling_price"], 120.0)
        self.assertEqual(p_mr.json()["updated_product"]["stock_qty"], 20)

        # 2. Check Item Stock & Price in Marathi
        chk = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "लिपस्टिकचा भाव आणि स्टॉक सांग?", "language": "mr"},
        )
        self.assertEqual(chk.status_code, 200, chk.text)
        self.assertEqual(chk.json()["intent"], "CHECK_ITEM_STOCK")
        self.assertEqual(chk.json()["updated_product"]["selling_price"], 300.0)

        # 3. Multi-item Bill + Discount
        mbill = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Create bill for 2 Matte Lipstick and 1 Rose Water discount 50", "language": "en"},
        )
        self.assertEqual(mbill.status_code, 200, mbill.text)
        self.assertTrue(mbill.json()["success"], mbill.text)
        self.assertEqual(mbill.json()["order"]["total_amount"], 670.0)

        # 4. Cancel Last Bill via Marathi command & verify stock restored
        can_mr = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "शेवटचे बिल रद्द कर", "language": "mr"},
        )
        self.assertEqual(can_mr.status_code, 200, can_mr.text)
        self.assertTrue(can_mr.json()["success"], can_mr.text)
        self.assertEqual(can_mr.json()["order"]["status"], "CANCELLED")

        # 5. Add Customer -> Manual Udhar (Marathi compound number 'दोनशे पन्नास') -> WhatsApp Reminder
        ac = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Add customer Rohit Joshi phone 9876501234", "language": "en"},
        )
        self.assertEqual(ac.status_code, 200, ac.text)
        self.assertEqual(ac.json()["intent"], "ADD_CUSTOMER")

        udhar = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "रोहितच्या खात्यात दोनशे पन्नास रुपये उधार लिही", "language": "mr"},
        )
        self.assertEqual(udhar.status_code, 200, udhar.text)
        self.assertEqual(udhar.json()["intent"], "KHATA_UDHAR")
        self.assertIn("250", udhar.json()["reply"])

        rem = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "रोहित को व्हाट्सएप रिमाइंडर भेजो", "language": "hi"},
        )
        self.assertEqual(rem.status_code, 200, rem.text)
        self.assertEqual(rem.json()["intent"], "KHATA_REMINDER")
        self.assertEqual(rem.json()["client_action"]["type"], "open_whatsapp")
        self.assertEqual(rem.json()["client_action"]["amount"], 250.0)

        # 6. Offer Campaign, Marathi Expense (compound 'दोनशे'), Galla Close, CSV Export, Theme & Language
        off = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Create Diwali Sale offer 20% off code DIWALI20", "language": "en"},
        )
        self.assertEqual(off.status_code, 200, off.text)
        self.assertEqual(off.json()["intent"], "CREATE_OFFER")
        self.assertIn("DIWALI20", off.json()["reply"])

        exp = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "दोनशे रुपये चहा खर्च लिही", "language": "mr"},
        )
        self.assertEqual(exp.status_code, 200, exp.text)
        self.assertEqual(exp.json()["intent"], "ADD_EXPENSE")
        self.assertIn("200", exp.json()["reply"])

        gclose = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "गल्ला बंद कर ४५०० रुपये", "language": "mr"},
        )
        self.assertEqual(gclose.status_code, 200, gclose.text)
        self.assertEqual(gclose.json()["intent"], "CLOSE_GALLA")

        csv_ai = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "30 दिन की CSV रिपोर्ट डाउनलोड करो", "language": "hi"},
        )
        self.assertEqual(csv_ai.status_code, 200, csv_ai.text)
        self.assertEqual(csv_ai.json()["client_action"]["type"], "download_csv")
        self.assertEqual(csv_ai.json()["client_action"]["days"], 30)

        theme_ai = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Switch to dark mode", "language": "en"},
        )
        self.assertEqual(theme_ai.json()["client_action"], {"type": "set_theme", "dark": True})

        # 7. Mocked Gemini AI Planner handling unstructured colloquial Hindi
        with patch.object(settings, "gemini_api_key", "test-gemini-key"), patch(
            "app.routers.assistant._call_gemini_sync",
            return_value={
                "intent": "KHATA_PAYMENT",
                "args": {"customer_query": "Rohit Joshi", "amount": 100, "payment_mode": "UPI", "note": "Online Jama"},
            },
        ):
            gem = self.client.post(
                "/api/assistant/command",
                headers=headers,
                json={"command": "अरे भाई रोहित ने आज उधारी के सौ रुपये ऑनलाइन दिए वो जमा कर दो", "language": "hi"},
            )
            self.assertEqual(gem.status_code, 200, gem.text)
            self.assertTrue(gem.json()["success"], gem.text)
            self.assertEqual(gem.json()["intent"], "KHATA_PAYMENT")
            self.assertIn("150", gem.json()["reply"])

    def test_ai_unseen_natural_conversational_queries(self) -> None:
        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Kavita", "identifier": "9333444555", "password": "246813"},
        )
        self.assertEqual(signup.status_code, 201)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers, json={"shop_name": "Kavita Gift & Cosmetics", "invoice_prefix": "KGC"})
        self.client.post(
            "/api/products",
            headers=headers,
            json={"sku": "KAJ-01", "name": "Eye Kajal", "brand": "Lakme", "category": "Cosmetics", "cost_price": 80, "selling_price": 180, "stock_qty": 15},
        )

        # Unfed conversational phrasing: "add a new product called Face Mist for 199 rupees 15 pcs"
        r1 = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Please add a new product called Face Mist for 199 rupees 15 pcs", "language": "en"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["intent"], "CREATE_PRODUCT")
        self.assertEqual(r1.json()["updated_product"]["name"], "Face Mist")
        self.assertEqual(r1.json()["updated_product"]["selling_price"], 199.0)
        self.assertEqual(r1.json()["updated_product"]["stock_qty"], 15)

        # Natural spoken billing without the word 'bill': "Sneha bought 2 Eye Kajal"
        r2 = self.client.post(
            "/api/assistant/command",
            headers=headers,
            json={"command": "Sneha bought 2 Eye Kajal", "language": "en"},
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["intent"], "CREATE_BILL")
        self.assertEqual(r2.json()["order"]["customer_name"], "Sneha")
        self.assertEqual(r2.json()["order"]["total_amount"], 360.0)

        # Conversational earning question in Marathi / English
        for lang, cmd in (
            ("en", "How much money did I earn today?"),
            ("mr", "आज किती धंदा झाला?"),
            ("en", "Which product gives highest margin?"),
            ("en", "What products are under 190 rupees?"),
            ("en", "Show all Lakme items"),
            ("en", "Total inventory value in my shop"),
            ("en", "Who owes me money?"),
            ("en", "List all customers"),
            ("en", "Spent 120 on petrol"),
            ("mr", "विजेचे बिल ५०० भरले"),
            ("en", "Check Eye Kajal"),
            ("en", "Change color to ocean palette"),
            ("en", "Hello what can you do"),
        ):
            res = self.client.post("/api/assistant/command", headers=headers, json={"command": cmd, "language": lang})
            self.assertEqual(res.status_code, 200, res.text)
            self.assertTrue(res.json()["success"], f"Failed on '{cmd}': {res.text}")
            self.assertNotEqual(res.json()["intent"], "UNKNOWN", f"Returned UNKNOWN on '{cmd}'")

    def test_open_generative_llm_config_and_conversational_answer(self) -> None:
        from unittest.mock import patch

        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Ananya", "identifier": "9222333444", "password": "112233"},
        )
        self.assertEqual(signup.status_code, 201)
        headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
        self.client.put("/api/shop", headers=headers, json={"shop_name": "Ananya Gifts", "invoice_prefix": "ANG"})

        st0 = self.client.get("/api/assistant/status", headers=headers)
        self.assertEqual(st0.status_code, 200)
        self.assertFalse(st0.json()["generative_enabled"])
        self.assertEqual(st0.json()["provider"], "builtin")

        # Configure shop-level Open Generative LLM (Groq Llama 3.3 70B)
        cfg = self.client.put(
            "/api/assistant/config",
            headers=headers,
            json={"provider": "groq", "api_key": "gsk_test_dummy_key_12345"},
        )
        self.assertEqual(cfg.status_code, 200, cfg.text)
        self.assertTrue(cfg.json()["generative_enabled"])
        self.assertEqual(cfg.json()["provider"], "groq")
        self.assertTrue(cfg.json()["key_configured_in_shop"])
        self.assertNotIn("gsk_test_dummy_key_12345", cfg.text)

        with patch(
            "app.routers.assistant._call_openai_compat_sync",
            return_value={
                "intent": "CONVERSATIONAL_ANSWER",
                "args": {
                    "reply": "Diwali combo idea for Ananya Gifts: pair your Matte Lipstick with Rose Water at ₹399 for 15% extra festive margin!"
                },
            },
        ) as mock_llm:
            ans = self.client.post(
                "/api/assistant/command",
                headers=headers,
                json={"command": "Suggest a Diwali gift hamper combo from my shop items", "language": "en"},
            )
            self.assertEqual(ans.status_code, 200, ans.text)
            self.assertTrue(ans.json()["success"])
            self.assertEqual(ans.json()["intent"], "CONVERSATIONAL_ANSWER")
            self.assertIn("Diwali combo idea", ans.json()["reply"])
            mock_llm.assert_called_once()

        # Clear key cleanly back to builtin
        cleared = self.client.put(
            "/api/assistant/config",
            headers=headers,
            json={"provider": "builtin", "api_key": ""},
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["generative_enabled"])

    def test_security_headers_pin_lockout_encryption_ssrf_csv_and_redos(self) -> None:
        import base64
        import json
        from app.security import get_signing_secret, rate_limiter

        # 1. Runtime signing secret must never use the public repo default literal
        self.assertNotEqual(get_signing_secret(), "change-this-secret-key-in-production-sanchay")
        self.assertGreaterEqual(len(get_signing_secret()), 32)

        # 2. HTTP Security Headers on Web & API responses
        root_res = self.client.get("/")
        self.assertEqual(root_res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(root_res.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(root_res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("frame-ancestors 'none'", root_res.headers.get("Content-Security-Policy", ""))

        signup = self.client.post(
            "/api/auth/signup",
            json={"full_name": "Secure Owner", "identifier": "9111222333", "password": "654321"},
        )
        self.assertEqual(signup.status_code, 201)
        self.assertEqual(signup.headers.get("Cache-Control"), "no-store")
        token = signup.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Reject unsigned / alg=none forged JWT
        hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
        pld = token.split(".")[1]
        forged = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {hdr}.{pld}.fake"})
        self.assertEqual(forged.status_code, 401)

        # 3. Change PIN rotates session and invalidates old token
        ch = self.client.post(
            "/api/auth/change-pin",
            headers=headers,
            json={"current_pin": "654321", "new_pin": "789012"},
        )
        self.assertEqual(ch.status_code, 200, ch.text)
        new_headers = {"Authorization": f"Bearer {ch.json()['access_token']}"}
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=new_headers).status_code, 200)

        # 4. Brute-force PIN lockout after 5 wrong attempts (429 Too Many Requests)
        for _ in range(4):
            bad = self.client.post("/api/auth/login", json={"identifier": "9111222333", "password": "000000"})
            self.assertEqual(bad.status_code, 401)
        fifth = self.client.post("/api/auth/login", json={"identifier": "9111222333", "password": "000000"})
        self.assertEqual(fifth.status_code, 429)
        even_right = self.client.post("/api/auth/login", json={"identifier": "9111222333", "password": "789012"})
        self.assertEqual(even_right.status_code, 429)

        # 5. SSRF protection on Shop Logo URL and Custom LLM Base URL
        self.assertEqual(
            self.client.put(
                "/api/shop",
                headers=new_headers,
                json={"shop_name": "Secure Shop", "shop_logo": "http://169.254.169.254/latest/meta-data"},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.put(
                "/api/shop",
                headers=new_headers,
                json={"shop_name": "Secure Shop", "shop_logo": "http://127.0.0.1:8000/logo.png"},
            ).status_code,
            422,
        )
        ok_shop = self.client.put("/api/shop", headers=new_headers, json={"shop_name": "Secure Shop", "invoice_prefix": "SEC"})
        self.assertEqual(ok_shop.status_code, 200)

        ssrf_llm = self.client.put(
            "/api/assistant/config",
            headers=new_headers,
            json={"provider": "custom_llm", "api_key": "sk-123", "base_url": "https://127.0.0.1:11434/v1"},
        )
        self.assertEqual(ssrf_llm.status_code, 422)

        # 6. Shop AI API key encrypted at rest in DB
        cfg = self.client.put(
            "/api/assistant/config",
            headers=new_headers,
            json={"provider": "groq", "api_key": "gsk_super_secret_key_999"},
        )
        self.assertEqual(cfg.status_code, 200)
        stored_raw = self.fake_db.shops._docs[0]["ai_api_key"]
        self.assertTrue(stored_raw.startswith("enc$v1$"))
        self.assertNotIn("gsk_super_secret_key_999", stored_raw)

        # 7. ReDoS / invalid regex safety on product search
        weird_search = self.client.get("/api/products?search=[invalid((((a+)+)+", headers=new_headers)
        self.assertEqual(weird_search.status_code, 200)

        # 8. CSV Formula Injection neutralization
        self.client.post(
            "/api/finance/expenses",
            headers=new_headers,
            json={"title": "=CMD|'/C calc'!A0", "category": "+Formula", "amount": 50},
        )
        csv_res = self.client.get("/api/analytics/export-csv?days=30", headers=new_headers)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("'=CMD|'/C calc'!A0", csv_res.text)
        self.assertIn("'+Formula", csv_res.text)
        self.assertIn("-50.00", csv_res.text)

        # 9. Sliding-window rate limiter check
        rate_limiter.reset()
        for _ in range(30):
            r = self.client.post("/api/auth/login", json={"identifier": "9999999999", "password": "123456"})
            self.assertEqual(r.status_code, 401)
        throttled = self.client.post("/api/auth/login", json={"identifier": "9999999999", "password": "123456"})
        self.assertEqual(throttled.status_code, 429)


if __name__ == "__main__":
    unittest.main()
