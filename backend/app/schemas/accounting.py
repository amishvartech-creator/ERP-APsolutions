from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


AccountType = Literal["ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE"]
NormalBalance = Literal["DEBIT", "CREDIT"]
VoucherType = Literal[
    "JOURNAL",
    "PAYMENT",
    "RECEIPT",
    "CONTRA",
    "CREDIT_NOTE",
    "DEBIT_NOTE",
]


class AccountCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=150)
    account_type: AccountType
    sub_type: Optional[str] = Field(default=None, max_length=48)
    parent_id: Optional[int] = None
    normal_balance: Optional[NormalBalance] = None
    opening_balance: Decimal = Field(default=Decimal("0.00"))


class AccountUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    sub_type: Optional[str] = Field(default=None, max_length=48)
    is_active: bool = True


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    code: str
    name: str
    account_type: str
    sub_type: Optional[str] = None
    parent_id: Optional[int] = None
    normal_balance: str
    is_system: bool
    is_active: bool
    opening_balance: Decimal
    current_balance: Decimal


class JournalLineInput(BaseModel):
    account_id: int
    debit_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    credit_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    description: Optional[str] = Field(default=None, max_length=255)


class JournalEntryCreateRequest(BaseModel):
    entry_date: date
    voucher_type: VoucherType = "JOURNAL"
    narration: str = Field(min_length=2, max_length=500)
    lines: list[JournalLineInput] = Field(min_length=2)


class BankReconciliationCreateRequest(BaseModel):
    bank_account_id: int
    statement_date: date
    statement_balance: Decimal
    reconciled_journal_ids: list[int] = []
    notes: Optional[str] = None
