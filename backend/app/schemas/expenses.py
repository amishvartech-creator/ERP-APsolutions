from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


RecurringFreq = Literal["DAILY", "WEEKLY", "MONTHLY", "QUARTERLY", "YEARLY"]


class ExpenseCategoryCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=128)
    default_account_id: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = True


class ExpenseCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    code: str
    name: str
    default_account_id: Optional[int] = None
    description: Optional[str] = None
    is_active: bool


class ExpenseCreateRequest(BaseModel):
    expense_date: date
    category_id: int
    department_id: Optional[int] = None
    vendor_name: Optional[str] = Field(default=None, max_length=150)
    paid_from_account_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    gst_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    payment_method: str = Field(default="BANK_TRANSFER", max_length=32)
    is_recurring: bool = False
    recurring_frequency: Optional[RecurringFreq] = None
    next_due_date: Optional[date] = None
    notes: Optional[str] = None


class ExpenseUpdateRequest(ExpenseCreateRequest):
    pass


class ExpenseApprovalRequest(BaseModel):
    approve: bool = True


class ExpensePayRequest(BaseModel):
    payment_date: Optional[date] = None
    paid_from_account_id: Optional[int] = None
    payment_method: str = Field(default="BANK_TRANSFER", max_length=32)
