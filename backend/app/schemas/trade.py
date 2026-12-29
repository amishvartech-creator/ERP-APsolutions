from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


# ---------------- Purchase Schemas ----------------
class PurchaseRequisitionItemInput(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0)
    estimated_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: Optional[str] = Field(default=None, max_length=255)


class PurchaseRequisitionCreateRequest(BaseModel):
    requisition_date: date
    required_by_date: Optional[date] = None
    department_id: Optional[int] = None
    notes: Optional[str] = None
    items: list[PurchaseRequisitionItemInput] = Field(min_length=1)


class TradeLineItemInput(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    discount_percent: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    gst_rate: Optional[Decimal] = Field(default=None, ge=0, le=100)


class PurchaseOrderCreateRequest(BaseModel):
    po_date: date
    expected_date: Optional[date] = None
    supplier_id: int
    warehouse_id: int
    requisition_id: Optional[int] = None
    notes: Optional[str] = None
    items: list[TradeLineItemInput] = Field(min_length=1)


class GrnItemInput(BaseModel):
    purchase_item_id: int
    received_quantity: Decimal = Field(gt=0)
    batch_number: Optional[str] = Field(default=None, max_length=64)
    expiry_date: Optional[date] = None


class GrnCreateRequest(BaseModel):
    receipt_date: date
    purchase_order_id: int
    notes: Optional[str] = None
    items: list[GrnItemInput] = Field(min_length=1)


class PurchaseInvoiceCreateRequest(BaseModel):
    bill_date: date
    due_date: Optional[date] = None
    supplier_id: int
    warehouse_id: int
    supplier_invoice_no: Optional[str] = Field(default=None, max_length=64)
    purchase_order_id: Optional[int] = None
    goods_receipt_id: Optional[int] = None
    receive_stock: bool = True
    notes: Optional[str] = None
    items: list[TradeLineItemInput] = Field(min_length=1)


class ReturnLineInput(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    gst_rate: Decimal = Field(default=Decimal("18.00"), ge=0, le=100)


class PurchaseReturnCreateRequest(BaseModel):
    return_date: date
    supplier_id: int
    warehouse_id: int
    purchase_invoice_id: Optional[int] = None
    reason: Optional[str] = Field(default=None, max_length=255)
    items: list[ReturnLineInput] = Field(min_length=1)


class SupplierPaymentCreateRequest(BaseModel):
    payment_date: date
    supplier_id: int
    purchase_invoice_id: Optional[int] = None
    bank_account_id: Optional[int] = None
    payment_method: str = Field(default="BANK_TRANSFER", max_length=32)
    reference_number: Optional[str] = Field(default=None, max_length=64)
    amount: Decimal = Field(gt=0)
    notes: Optional[str] = None


# ---------------- Sales Schemas ----------------
class SalesQuotationCreateRequest(BaseModel):
    quotation_date: date
    valid_until: Optional[date] = None
    customer_id: int
    notes: Optional[str] = None
    items: list[TradeLineItemInput] = Field(min_length=1)


class SalesOrderCreateRequest(BaseModel):
    order_date: date
    delivery_date: Optional[date] = None
    customer_id: int
    warehouse_id: int
    quotation_id: Optional[int] = None
    notes: Optional[str] = None
    items: list[TradeLineItemInput] = Field(min_length=1)


class DeliveryChallanItemInput(BaseModel):
    sales_item_id: int
    quantity: Decimal = Field(gt=0)


class DeliveryChallanCreateRequest(BaseModel):
    challan_date: date
    sales_order_id: int
    notes: Optional[str] = None
    items: list[DeliveryChallanItemInput] = Field(min_length=1)


class SalesInvoiceCreateRequest(BaseModel):
    invoice_date: date
    due_date: Optional[date] = None
    customer_id: int
    warehouse_id: int
    sales_order_id: Optional[int] = None
    deduct_stock: bool = True
    payment_method: Optional[str] = Field(default="CREDIT", max_length=32)
    notes: Optional[str] = None
    items: list[TradeLineItemInput] = Field(min_length=1)


class SalesReturnCreateRequest(BaseModel):
    return_date: date
    customer_id: int
    warehouse_id: int
    invoice_id: Optional[int] = None
    reason: Optional[str] = Field(default=None, max_length=255)
    items: list[ReturnLineInput] = Field(min_length=1)


class CustomerPaymentCreateRequest(BaseModel):
    payment_date: date
    customer_id: int
    invoice_id: Optional[int] = None
    bank_account_id: Optional[int] = None
    payment_method: str = Field(default="BANK_TRANSFER", max_length=32)
    reference_number: Optional[str] = Field(default=None, max_length=64)
    amount: Decimal = Field(gt=0)
    notes: Optional[str] = None


class NoteCreateRequest(BaseModel):
    note_date: date
    party_id: int
    invoice_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=2, max_length=255)
