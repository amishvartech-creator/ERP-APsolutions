from datetime import date
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


NotificationCategory = Literal[
    "LOW_STOCK",
    "SALES_ORDER",
    "PURCHASE_ORDER",
    "APPROVAL",
    "PAYMENT_DUE",
    "OVERDUE_INVOICE",
    "LEAVE",
    "PAYROLL",
    "SYSTEM",
]

SettingGroup = Literal["tax_gst", "invoice", "currency", "email", "security"]


class NotificationCreateRequest(BaseModel):
    category: NotificationCategory = "SYSTEM"
    title: str = Field(min_length=2, max_length=191)
    message: str = Field(min_length=2)
    user_id: Optional[int] = None


class NotificationReadToggleRequest(BaseModel):
    is_read: bool = True


class SystemSettingUpdateRequest(BaseModel):
    values: dict[str, Any]


class FinancialYearCreateRequest(BaseModel):
    name: str = Field(min_length=4, max_length=32)
    start_date: date
    end_date: date
    is_current: bool = False


class FinancialYearResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    start_date: date
    end_date: date
    is_current: bool
    is_closed: bool


class DocumentSequenceUpdateRequest(BaseModel):
    prefix: str = Field(min_length=1, max_length=32)
    padding_length: int = Field(default=4, ge=2, le=8)
    current_number: Optional[int] = Field(default=None, ge=0)


class BackupCreateRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=255)
