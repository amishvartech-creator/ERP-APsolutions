from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class WarehouseCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=128)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    is_default: bool = False
    is_active: bool = True


class WarehouseUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    is_default: bool = False
    is_active: bool = True


class WarehouseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    code: str
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    is_default: bool
    is_active: bool
    created_at: datetime


class StockMovementRequest(BaseModel):
    product_id: int
    warehouse_id: int
    quantity: Decimal = Field(gt=0)
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    batch_number: Optional[str] = Field(default=None, max_length=64)
    manufacture_date: Optional[date] = None
    expiry_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=255)


class TransferItemInput(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0)
    batch_id: Optional[int] = None


class StockTransferCreateRequest(BaseModel):
    transfer_date: date
    from_warehouse_id: int
    to_warehouse_id: int
    notes: Optional[str] = None
    items: list[TransferItemInput] = Field(min_length=1)


class AdjustmentItemInput(BaseModel):
    product_id: int
    quantity_change: Decimal
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    batch_number: Optional[str] = Field(default=None, max_length=64)

    @field_validator("quantity_change")
    @classmethod
    def check_non_zero(cls, v: Decimal) -> Decimal:
        if v == 0:
            raise ValueError("quantity_change cannot be zero")
        return v


class StockAdjustmentCreateRequest(BaseModel):
    adjustment_date: date
    warehouse_id: int
    reason: str = Field(min_length=2, max_length=128)
    notes: Optional[str] = None
    items: list[AdjustmentItemInput] = Field(min_length=1)


class StockLevelItemResponse(BaseModel):
    product_id: int
    product_code: str
    product_name: str
    sku: str
    barcode: Optional[str] = None
    warehouse_id: int
    warehouse_name: str
    quantity_on_hand: Decimal
    reserved_quantity: Decimal
    available_quantity: Decimal
    average_cost: Decimal
    stock_value: Decimal
    min_stock_level: Decimal
    is_low_stock: bool


class InventoryTransactionResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    sku: str
    warehouse_id: int
    warehouse_name: str
    batch_number: Optional[str] = None
    transaction_type: str
    reference_type: Optional[str] = None
    reference_number: Optional[str] = None
    quantity_change: Decimal
    unit_cost: Decimal
    total_value: Decimal
    balance_after: Decimal
    notes: Optional[str] = None
    created_at: datetime


class BatchResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    sku: str
    warehouse_id: int
    warehouse_name: str
    batch_number: str
    manufacture_date: Optional[date] = None
    expiry_date: Optional[date] = None
    days_to_expiry: Optional[int] = None
    expiry_status: str
    quantity: Decimal
    cost_price: Decimal
