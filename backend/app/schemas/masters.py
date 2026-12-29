from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------- Company Schemas ----------------
class CompanyCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=191)
    gst_number: Optional[str] = Field(default=None, max_length=32)
    pan_number: Optional[str] = Field(default=None, max_length=32)
    email: Optional[EmailStr] = None
    contact_number: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    state_code: Optional[str] = Field(default=None, max_length=10)
    country: str = Field(default="India", max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    financial_year: str = Field(default="2026-27", max_length=20)
    currency: str = Field(default="INR", max_length=10)
    currency_symbol: str = Field(default="₹", max_length=8)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    invoice_prefix: str = Field(default="INV", max_length=16)
    is_active: bool = True


class CompanyUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=191)
    gst_number: Optional[str] = Field(default=None, max_length=32)
    pan_number: Optional[str] = Field(default=None, max_length=32)
    email: Optional[EmailStr] = None
    contact_number: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    state_code: Optional[str] = Field(default=None, max_length=10)
    country: str = Field(default="India", max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    financial_year: str = Field(default="2026-27", max_length=20)
    currency: str = Field(default="INR", max_length=10)
    currency_symbol: str = Field(default="₹", max_length=8)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    invoice_prefix: str = Field(default="INV", max_length=16)
    is_active: bool = True


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    logo_url: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    email: Optional[str] = None
    contact_number: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    state_code: Optional[str] = None
    country: str
    postal_code: Optional[str] = None
    financial_year: str
    currency: str
    currency_symbol: str
    timezone: str
    invoice_prefix: str
    is_active: bool
    created_at: datetime


# ---------------- Customer Schemas ----------------
class CustomerCreateRequest(BaseModel):
    customer_code: Optional[str] = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=191)
    contact_person: Optional[str] = Field(default=None, max_length=150)
    mobile: Optional[str] = Field(default=None, max_length=32)
    email: Optional[EmailStr] = None
    gst_number: Optional[str] = Field(default=None, max_length=32)
    pan_number: Optional[str] = Field(default=None, max_length=32)
    billing_address: Optional[str] = None
    shipping_address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    state_code: Optional[str] = Field(default=None, max_length=10)
    country: str = Field(default="India", max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    credit_limit: Decimal = Field(default=Decimal("0.00"), ge=0)
    opening_balance: Decimal = Field(default=Decimal("0.00"))
    status: str = Field(default="ACTIVE", max_length=32)


class CustomerUpdateRequest(CustomerCreateRequest):
    pass


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    customer_code: str
    name: str
    contact_person: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    billing_address: Optional[str] = None
    shipping_address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    state_code: Optional[str] = None
    country: str
    postal_code: Optional[str] = None
    credit_limit: Decimal
    opening_balance: Decimal
    current_balance: Decimal
    status: str
    created_at: datetime


# ---------------- Supplier Schemas ----------------
class SupplierCreateRequest(BaseModel):
    supplier_code: Optional[str] = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=191)
    contact_person: Optional[str] = Field(default=None, max_length=150)
    mobile: Optional[str] = Field(default=None, max_length=32)
    email: Optional[EmailStr] = None
    gst_number: Optional[str] = Field(default=None, max_length=32)
    pan_number: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    state_code: Optional[str] = Field(default=None, max_length=10)
    country: str = Field(default="India", max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    opening_balance: Decimal = Field(default=Decimal("0.00"))
    payment_terms: str = Field(default="Net 30", max_length=64)
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    status: str = Field(default="ACTIVE", max_length=32)


class SupplierUpdateRequest(SupplierCreateRequest):
    pass


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    supplier_code: str
    name: str
    contact_person: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    state_code: Optional[str] = None
    country: str
    postal_code: Optional[str] = None
    opening_balance: Decimal
    current_balance: Decimal
    payment_terms: str
    payment_terms_days: int
    status: str
    created_at: datetime


class PartyLedgerEntry(BaseModel):
    entry_date: Optional[date] = None
    voucher_type: str
    reference: str
    description: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


# ---------------- Category, Unit & Product Schemas ----------------
class CategoryCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    parent_id: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = True


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    parent_id: Optional[int] = None
    code: str
    name: str
    description: Optional[str] = None
    is_active: bool


class UnitCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    short_name: str = Field(min_length=1, max_length=16)
    allow_decimal: bool = True


class UnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    short_name: str
    allow_decimal: bool


class WarehouseSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    city: Optional[str] = None
    is_default: bool


class ProductCreateRequest(BaseModel):
    product_code: Optional[str] = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=191)
    sku: str = Field(min_length=1, max_length=64)
    barcode: Optional[str] = Field(default=None, max_length=64)
    hsn_sac_code: Optional[str] = Field(default=None, max_length=20)
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    brand: Optional[str] = Field(default=None, max_length=100)
    unit_id: Optional[int] = None
    default_warehouse_id: Optional[int] = None
    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    gst_rate: Decimal = Field(default=Decimal("18.00"), ge=0, le=100)
    tax_inclusive: bool = False
    opening_stock: Decimal = Field(default=Decimal("0.0000"), ge=0)
    min_stock_level: Decimal = Field(default=Decimal("0.0000"), ge=0)
    track_batch: bool = False
    track_expiry: bool = False
    description: Optional[str] = None
    status: str = Field(default="ACTIVE", max_length=32)


class ProductUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=191)
    sku: str = Field(min_length=1, max_length=64)
    barcode: Optional[str] = Field(default=None, max_length=64)
    hsn_sac_code: Optional[str] = Field(default=None, max_length=20)
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    brand: Optional[str] = Field(default=None, max_length=100)
    unit_id: Optional[int] = None
    default_warehouse_id: Optional[int] = None
    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    gst_rate: Decimal = Field(default=Decimal("18.00"), ge=0, le=100)
    tax_inclusive: bool = False
    min_stock_level: Decimal = Field(default=Decimal("0.0000"), ge=0)
    track_batch: bool = False
    track_expiry: bool = False
    description: Optional[str] = None
    status: str = Field(default="ACTIVE", max_length=32)


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    product_code: str
    name: str
    sku: str
    barcode: Optional[str] = None
    hsn_sac_code: Optional[str] = None
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    brand: Optional[str] = None
    unit_id: Optional[int] = None
    default_warehouse_id: Optional[int] = None
    purchase_price: Decimal
    selling_price: Decimal
    gst_rate: Decimal
    tax_inclusive: bool
    opening_stock: Decimal
    min_stock_level: Decimal
    current_stock: Decimal = Decimal("0.0000")
    track_batch: bool
    track_expiry: bool
    description: Optional[str] = None
    image_url: Optional[str] = None
    status: str
    created_at: datetime
