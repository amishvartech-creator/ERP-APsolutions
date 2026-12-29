from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class SalaryStructureCreateRequest(BaseModel):
    employee_id: int
    basic_salary: Decimal = Field(gt=0)
    hra: Decimal = Field(default=Decimal("0.00"), ge=0)
    conveyance_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    special_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    pf_deduction: Decimal = Field(default=Decimal("0.00"), ge=0)
    tax_deduction: Decimal = Field(default=Decimal("0.00"), ge=0)
    professional_tax: Decimal = Field(default=Decimal("0.00"), ge=0)
    overtime_rate_per_hour: Decimal = Field(default=Decimal("0.00"), ge=0)
    effective_from: date
    is_active: bool = True


class PayrollProcessRequest(BaseModel):
    pay_month: int = Field(ge=1, le=12)
    pay_year: int = Field(ge=2000, le=2100)
    working_days: Decimal = Field(default=Decimal("26.00"), gt=0, le=31)
    employee_ids: Optional[list[int]] = None
    bonus_map: dict[str, Decimal] = Field(default_factory=dict)


class PayrollPayRequest(BaseModel):
    payment_date: Optional[date] = None
    paid_from_account_id: Optional[int] = None
    payment_method: str = Field(default="BANK_TRANSFER", max_length=32)
