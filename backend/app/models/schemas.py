import ipaddress
import re
import socket
from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


def validate_safe_public_url(url: str, *, allow_http: bool = False) -> str:
    """Reject non-public, loopback, link-local, or cloud metadata URLs to block SSRF."""
    parsed = urlparse(url.strip())
    allowed_schemes = ("https", "http") if allow_http else ("https",)
    if parsed.scheme.lower() not in allowed_schemes or not parsed.hostname:
        raise ValueError("URL must use HTTPS with a valid public hostname.")
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Local or internal hostnames are not allowed.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global:
            raise ValueError("Private, loopback, or reserved IP addresses are not allowed.")
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
        # Best-effort DNS resolution guard without blocking valid external hosts offline
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                ip_str = info[4][0].split("%")[0]
                ip_obj = ipaddress.ip_address(ip_str)
                if not ip_obj.is_global:
                    raise ValueError("Hostname resolves to a private or internal IP address.")
        except socket.gaierror:
            pass
    return url.strip()


class MovementType(str, Enum):
    RESTOCK = "RESTOCK"
    SALE = "SALE"
    DAMAGE = "DAMAGE"
    RETURN = "RETURN"
    ADJUSTMENT = "ADJUSTMENT"


class PaymentMode(str, Enum):
    CASH = "CASH"
    UPI = "UPI"
    CARD = "CARD"
    CREDIT = "CREDIT"


class OrderStatus(str, Enum):
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


PHONE_RE = re.compile(r"^\d{10}$")
PIN_RE = re.compile(r"^\d{6}$")


def _normalize_contact_number(value: str) -> str:
    raw = value.strip()
    if "@" in raw or not re.fullmatch(r"[\d\s\-()+]+", raw):
        raise ValueError("Mobile number must be exactly 10 digits (numbers 0-9 only).")
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("91") and len(digits) == 12 and raw.startswith("+91"):
        digits = digits[2:]
    if not PHONE_RE.match(digits):
        raise ValueError("Mobile number must be exactly 10 digits.")
    return digits


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    identifier: str = Field(..., min_length=10, max_length=20, description="Compulsory 10-digit contact number")
    password: str = Field(..., min_length=6, max_length=6, description="Compulsory 6-digit numeric PIN")

    @field_validator("identifier")
    @classmethod
    def validate_identifier(cls, v: str) -> str:
        return _normalize_contact_number(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        cleaned = v.strip()
        if not PIN_RE.match(cleaned):
            raise ValueError("PIN must be a compulsory 6-digit number (digits 0-9 only).")
        return cleaned


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=10, max_length=20, description="10-digit contact number")
    password: str = Field(..., min_length=6, max_length=6, description="Compulsory 6-digit numeric PIN")

    @field_validator("identifier")
    @classmethod
    def validate_login_identifier(cls, v: str) -> str:
        return _normalize_contact_number(v)

    @field_validator("password")
    @classmethod
    def validate_login_pin(cls, v: str) -> str:
        cleaned = v.strip()
        if not PIN_RE.match(cleaned):
            raise ValueError("PIN must be a compulsory 6-digit number (digits 0-9 only).")
        return cleaned


class UserOut(BaseModel):
    id: str
    full_name: str
    identifier: str
    created_at: datetime


class ShopUpsertRequest(BaseModel):
    shop_name: str = Field(..., min_length=2, max_length=120)
    owner_name: str = Field(default="", max_length=120)
    shop_type: str = Field(default="General, Cosmetic & Gift Shoppee", max_length=80)
    phone: str = Field(default="", max_length=24)
    email: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=250)
    city: str = Field(default="", max_length=80)
    pincode: str = Field(default="", max_length=16)
    gst_number: str = Field(default="", max_length=32)
    upi_id: str = Field(default="", max_length=100)
    currency_symbol: str = Field(default="₹", max_length=8)
    default_tax_percent: float = Field(default=0.0, ge=0, le=100)
    gift_wrap_fee: float = Field(default=20.0, ge=0)
    invoice_prefix: str = Field(default="SNC", min_length=1, max_length=12)
    theme_palette: str = Field(default="rose", max_length=32)
    shop_logo: str = Field(default="", max_length=650000)

    @field_validator("shop_logo")
    @classmethod
    def validate_shop_logo(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        if cleaned.startswith(("https://", "http://")):
            return validate_safe_public_url(cleaned, allow_http=True)
        if re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$", cleaned, re.IGNORECASE):
            return cleaned
        raise ValueError("Shop logo must be an image file upload or a public HTTP/HTTPS image URL.")

    @field_validator("phone")
    @classmethod
    def validate_shop_phone(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        digits = re.sub(r"[\s\-()]+", "", cleaned)
        if digits.startswith("+91") and len(digits) == 13:
            digits = digits[3:]
        if not PHONE_RE.match(digits):
            raise ValueError("Shop phone must be a valid 10-digit mobile number.")
        return digits


class ShopOut(BaseModel):
    id: str
    owner_id: str
    shop_name: str
    owner_name: str
    shop_type: str
    phone: str
    email: str
    address: str
    city: str
    pincode: str
    gst_number: str
    upi_id: str
    currency_symbol: str
    default_tax_percent: float
    gift_wrap_fee: float
    invoice_prefix: str
    theme_palette: str = "rose"
    shop_logo: str = ""
    created_at: datetime
    updated_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    shop: Optional[ShopOut] = None


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    brand: str = Field(default="", max_length=80)
    variant: str = Field(default="", max_length=80)
    category: str = Field(default="Cosmetics", max_length=80)
    unit: str = Field(default="pcs", max_length=24)
    expiry_date: Optional[str] = Field(default=None, max_length=20)
    hsn_code: str = Field(default="", max_length=20)
    gst_percent: float = Field(default=0.0, ge=0, le=28)
    cost_price: float = Field(..., ge=0)
    selling_price: float = Field(..., ge=0)
    stock_qty: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    brand: Optional[str] = Field(default=None, max_length=80)
    variant: Optional[str] = Field(default=None, max_length=80)
    category: Optional[str] = Field(default=None, max_length=80)
    unit: Optional[str] = Field(default=None, max_length=24)
    expiry_date: Optional[str] = Field(default=None, max_length=20)
    hsn_code: Optional[str] = Field(default=None, max_length=20)
    gst_percent: Optional[float] = Field(default=None, ge=0, le=28)
    cost_price: Optional[float] = Field(default=None, ge=0)
    selling_price: Optional[float] = Field(default=None, ge=0)
    low_stock_threshold: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


class ProductOut(BaseModel):
    id: str
    shop_id: str
    sku: str
    name: str
    brand: str
    variant: str
    category: str
    unit: str
    expiry_date: Optional[str] = None
    hsn_code: str = ""
    gst_percent: float = 0.0
    cost_price: float
    selling_price: float
    stock_qty: int
    low_stock_threshold: int
    is_low_stock: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class StockAdjustmentCreate(BaseModel):
    change_qty: int = Field(..., description="Positive to increase stock, negative to reduce stock")
    movement_type: MovementType = MovementType.ADJUSTMENT
    note: str = Field(default="", max_length=250)


class StockMovementOut(BaseModel):
    id: str
    shop_id: str
    product_id: str
    product_name: str
    sku: str
    change_qty: int
    previous_stock: int
    new_stock: int
    movement_type: MovementType
    note: str
    order_id: Optional[str] = None
    created_at: datetime


class OrderItemIn(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0)


class OrderCreate(BaseModel):
    customer_id: Optional[str] = Field(default=None, max_length=64)
    customer_name: str = Field(default="Walk-in Customer", max_length=120)
    customer_phone: str = Field(default="", max_length=24)
    items: list[OrderItemIn] = Field(..., min_length=1)
    gift_wrap_charge: float = Field(default=0.0, ge=0)
    discount_amount: float = Field(default=0.0, ge=0)
    tax_percent: Optional[float] = Field(default=None, ge=0, le=100)
    payment_mode: PaymentMode = PaymentMode.CASH
    paid_amount: Optional[float] = Field(default=None, ge=0)

    @field_validator("customer_phone")
    @classmethod
    def validate_order_phone(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        digits = re.sub(r"[\s\-()]+", "", cleaned)
        if digits.startswith("+91") and len(digits) == 13:
            digits = digits[3:]
        if not PHONE_RE.match(digits):
            raise ValueError("Customer phone must be a valid 10-digit mobile number.")
        return digits


class OrderItemOut(BaseModel):
    product_id: str
    sku: str
    product_name: str
    hsn_code: str = ""
    gst_percent: float = 0.0
    tax_amount: float = 0.0
    quantity: int
    unit_price: float
    cost_price: float
    line_total: float


class OrderOut(BaseModel):
    id: str
    shop_id: str
    invoice_number: str
    customer_name: str
    customer_phone: str
    items: list[OrderItemOut]
    subtotal: float
    gift_wrap_charge: float
    discount_amount: float
    tax_amount: float
    cgst_amount: float = 0.0
    sgst_amount: float = 0.0
    total_amount: float
    paid_amount: float = 0.0
    due_amount: float = 0.0
    estimated_profit: float
    payment_mode: PaymentMode
    status: OrderStatus
    created_at: datetime


class DailySummaryOut(BaseModel):
    date: str
    total_orders: int
    total_revenue: float
    estimated_profit: float
    total_units_sold: int
    stock_increased_units: int
    stock_reduced_units: int
    low_stock_products_count: int


class ProductDemandOut(BaseModel):
    product_id: str
    sku: str
    product_name: str
    category: str
    units_sold: int
    revenue_generated: float
    orders_count: int
    current_stock: int


class RevenueTrendPoint(BaseModel):
    date: str
    orders_count: int
    revenue: float


class AnalyticsDashboardOut(BaseModel):
    daily_summary: DailySummaryOut
    top_demanding_products: list[ProductDemandOut]
    low_stock_products: list[ProductOut]
    revenue_trend: list[RevenueTrendPoint]


class ReorderItemIn(BaseModel):
    product_id: str
    sku: str = ""
    product_name: str
    current_stock: int = 0
    order_qty: int = Field(..., ge=1)
    unit: str = "pcs"
    note: str = ""


class ReorderListSaveRequest(BaseModel):
    items: list[ReorderItemIn]


class ReorderItemOut(BaseModel):
    product_id: str
    sku: str
    product_name: str
    brand: str = ""
    current_stock: int
    low_stock_threshold: int
    order_qty: int
    unit: str
    estimated_cost: float
    note: str = ""


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(default="", max_length=24)
    notes: str = Field(default="", max_length=250)

    @field_validator("phone")
    @classmethod
    def validate_cust_phone(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        digits = re.sub(r"[\s\-()]+", "", cleaned)
        if digits.startswith("+91") and len(digits) == 13:
            digits = digits[3:]
        if not PHONE_RE.match(digits):
            raise ValueError("Customer phone must be a valid 10-digit mobile number.")
        return digits


class CustomerOut(BaseModel):
    id: str
    shop_id: str
    name: str
    phone: str
    notes: str
    total_orders: int
    total_spent: float
    this_month_spent: float
    khata_balance: float = 0.0
    last_order_at: Optional[datetime] = None
    created_at: datetime


class KhataEntryType(str, Enum):
    CREDIT_BILL = "CREDIT_BILL"
    PAYMENT = "PAYMENT"
    MANUAL_UDHAR = "MANUAL_UDHAR"
    CANCEL_REVERSAL = "CANCEL_REVERSAL"


class KhataEntryCreate(BaseModel):
    amount: float = Field(..., gt=0)
    entry_type: Literal["PAYMENT", "MANUAL_UDHAR"] = "PAYMENT"
    payment_mode: PaymentMode = PaymentMode.CASH
    note: str = Field(default="", max_length=250)


class KhataTransactionOut(BaseModel):
    id: str
    shop_id: str
    customer_id: str
    order_id: Optional[str] = None
    invoice_number: str = ""
    entry_type: KhataEntryType
    amount: float
    signed_delta: float
    payment_mode: PaymentMode = PaymentMode.CASH
    note: str = ""
    created_at: datetime


class RecurringProductOut(BaseModel):
    product_id: str
    sku: str
    product_name: str
    times_ordered: int
    total_units: int
    total_spent: float
    last_bought_at: datetime


class MonthlySpendPoint(BaseModel):
    month: str
    orders_count: int
    total_spent: float


class CustomerInsightsOut(BaseModel):
    customer: CustomerOut
    recurring_products: list[RecurringProductOut]
    monthly_buying: list[MonthlySpendPoint]
    khata_balance: float = 0.0
    khata_history: list[KhataTransactionOut] = []


class CampaignCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    message: str = Field(..., min_length=4, max_length=600)
    promo_code: str = Field(default="", max_length=32)


class CampaignRecipientOut(BaseModel):
    customer_id: str
    name: str
    phone: str


class CampaignOut(BaseModel):
    id: str
    shop_id: str
    title: str
    message: str
    promo_code: str
    recipients_count: int
    recipients: list[CampaignRecipientOut]
    created_at: datetime


class AssistantCommandRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=600)
    language: Literal["en", "hi", "mr"] = "en"


class AssistantCommandOut(BaseModel):
    intent: str
    success: bool = True
    reply: str
    spoken_reply: str = ""
    navigate_tab: Optional[str] = None
    mutated: bool = False
    order: Optional[OrderOut] = None
    updated_product: Optional[ProductOut] = None
    analytics: Optional[AnalyticsDashboardOut] = None
    suggestions: list[str] = []
    client_action: Optional[dict[str, Any]] = None


class AssistantLlmConfigRequest(BaseModel):
    provider: Literal["builtin", "groq", "openrouter", "gemini", "custom_llm"] = "groq"
    api_key: str = Field(default="", max_length=300)
    base_url: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=120)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        return validate_safe_public_url(cleaned, allow_http=False)


class ChangePinRequest(BaseModel):
    current_pin: str = Field(..., min_length=6, max_length=6)
    new_pin: str = Field(..., min_length=6, max_length=6)

    @field_validator("current_pin", "new_pin")
    @classmethod
    def validate_pins(cls, v: str) -> str:
        cleaned = v.strip()
        if not PIN_RE.match(cleaned):
            raise ValueError("PIN must be a compulsory 6-digit number (digits 0-9 only).")
        return cleaned


class AssistantStatusOut(BaseModel):
    generative_enabled: bool = False
    provider: str = "builtin"
    model: str = "sanchay-semantic-v2"
    key_configured_in_shop: bool = False


class ExpenseCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    category: str = Field(default="Shop Expense", max_length=60)
    amount: float = Field(..., gt=0)
    payment_mode: PaymentMode = PaymentMode.CASH
    note: str = Field(default="", max_length=250)


class ExpenseOut(BaseModel):
    id: str
    shop_id: str
    title: str
    category: str
    amount: float
    payment_mode: PaymentMode
    note: str
    created_at: datetime


class CashClosingCreate(BaseModel):
    opening_cash: float = Field(default=0.0, ge=0)
    actual_cash_counted: float = Field(..., ge=0)
    note: str = Field(default="", max_length=250)


class CashClosingOut(BaseModel):
    id: str
    shop_id: str
    date: str
    opening_cash: float
    cash_sales: float
    khata_cash_received: float
    cash_expenses: float
    expected_cash: float
    actual_cash_counted: float
    difference: float
    note: str
    created_at: datetime


class CashRegisterSummaryOut(BaseModel):
    date: str
    opening_cash: float
    cash_sales: float
    upi_sales: float
    card_sales: float
    credit_sales: float
    khata_cash_received: float
    khata_upi_received: float
    total_expenses: float
    cash_expenses: float
    gross_profit: float
    net_profit: float
    expected_cash_in_drawer: float
    today_closing: Optional[CashClosingOut] = None


class PurchaseCreate(BaseModel):
    supplier_name: str = Field(..., min_length=2, max_length=120)
    supplier_phone: str = Field(default="", max_length=24)
    invoice_number: str = Field(default="", max_length=64)
    product_id: Optional[str] = Field(default=None, max_length=64)
    restock_qty: int = Field(default=0, ge=0)
    items_summary: str = Field(default="", max_length=300)
    total_amount: float = Field(..., gt=0)
    paid_amount: float = Field(default=0.0, ge=0)
    payment_mode: PaymentMode = PaymentMode.CASH
    note: str = Field(default="", max_length=250)


class PurchasePaymentCreate(BaseModel):
    amount: float = Field(..., gt=0)
    payment_mode: PaymentMode = PaymentMode.CASH
    note: str = Field(default="", max_length=200)


class PurchaseOut(BaseModel):
    id: str
    shop_id: str
    supplier_name: str
    supplier_phone: str
    invoice_number: str
    product_id: Optional[str] = None
    restock_qty: int = 0
    items_summary: str
    total_amount: float
    paid_amount: float
    due_amount: float
    payment_mode: PaymentMode
    note: str
    created_at: datetime


class ExpiryProductOut(BaseModel):
    product: ProductOut
    days_left: int
    status: Literal["EXPIRED", "EXPIRING_SOON"]


class DeadStockProductOut(BaseModel):
    product: ProductOut
    days_since_sale: int
    tied_capital: float


class InventoryHealthOut(BaseModel):
    expiring_products: list[ExpiryProductOut]
    dead_stock_products: list[DeadStockProductOut]
    total_expiring_count: int
    total_dead_stock_count: int
    total_dead_capital: float


class BarcodeLookupOut(BaseModel):
    found: bool
    code: str
    source: str = ""
    name: str = ""
    brand: str = ""
    variant: str = ""
    category_hint: str = ""
    unit: str = "pcs"
    selling_price: Optional[float] = None
    cost_price: Optional[float] = None
    hsn_code: str = ""
    gst_percent: float = 0.0
    note: str = ""
