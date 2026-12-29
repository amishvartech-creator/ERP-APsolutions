from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.accounting import Account, BankReconciliation, JournalEntry
from app.schemas.accounting import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
    BankReconciliationCreateRequest,
    JournalEntryCreateRequest,
)
from app.services.accounting_service import (
    create_manual_voucher,
    generate_balance_sheet,
    generate_cash_flow_statement,
    generate_profit_and_loss,
    generate_trial_balance,
    get_account_ledger,
    get_outstanding_ar_ap,
    reconcile_bank_statement,
    reverse_journal_entry,
)
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/accounting", tags=["Accounting & Finance"])


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(
    account_type: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    stmt = select(Account).where(Account.company_id == ctx.company_id)
    if account_type:
        stmt = stmt.where(Account.account_type == account_type)
    return list(db.scalars(stmt.order_by(Account.code.asc())).all())


@router.post("/accounts", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreateRequest,
    ctx: AuthContext = Depends(require_permission("accounting", "create")),
    db: Session = Depends(get_db),
):
    dup = db.scalar(
        select(Account).where(Account.company_id == ctx.company_id, Account.code == payload.code.strip())
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account code already exists")

    default_norm = "DEBIT" if payload.account_type in {"ASSET", "EXPENSE"} else "CREDIT"
    acc = Account(
        company_id=ctx.company_id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        account_type=payload.account_type,
        sub_type=payload.sub_type,
        parent_id=payload.parent_id,
        normal_balance=payload.normal_balance or default_norm,
        is_system=False,
        is_active=True,
        opening_balance=payload.opening_balance,
        current_balance=payload.opening_balance,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return acc


@router.put("/accounts/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: int,
    payload: AccountUpdateRequest,
    ctx: AuthContext = Depends(require_permission("accounting", "edit")),
    db: Session = Depends(get_db),
):
    acc = db.scalar(select(Account).where(Account.id == account_id, Account.company_id == ctx.company_id))
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    acc.name = payload.name.strip()
    acc.sub_type = payload.sub_type
    acc.is_active = payload.is_active
    db.commit()
    db.refresh(acc)
    return acc


@router.get("/journals")
def list_journal_entries(
    voucher_type: Optional[str] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    stmt = select(JournalEntry).where(JournalEntry.company_id == ctx.company_id)
    if voucher_type:
        stmt = stmt.where(JournalEntry.voucher_type == voucher_type)
    if start_date:
        stmt = stmt.where(JournalEntry.entry_date >= start_date)
    if end_date:
        stmt = stmt.where(JournalEntry.entry_date <= end_date)
    entries = db.scalars(stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc()).limit(200)).all()
    acct_map = {
        a.id: f"{a.code} - {a.name}"
        for a in db.scalars(select(Account).where(Account.company_id == ctx.company_id)).all()
    }
    return [
        {
            "id": j.id,
            "entry_number": j.entry_number,
            "entry_date": j.entry_date,
            "voucher_type": j.voucher_type,
            "narration": j.narration,
            "total_debit": j.total_debit,
            "total_credit": j.total_credit,
            "status": j.status,
            "is_reconciled": j.is_reconciled,
            "lines": [
                {
                    "id": ln.id,
                    "account_id": ln.account_id,
                    "account_label": acct_map.get(ln.account_id, str(ln.account_id)),
                    "debit_amount": ln.debit_amount,
                    "credit_amount": ln.credit_amount,
                    "description": ln.description,
                }
                for ln in j.lines
            ],
        }
        for j in entries
    ]


@router.post("/journals", status_code=status.HTTP_201_CREATED)
def create_voucher(
    payload: JournalEntryCreateRequest,
    ctx: AuthContext = Depends(require_permission("accounting", "create")),
    db: Session = Depends(get_db),
):
    je = create_manual_voucher(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": je.id,
        "entry_number": je.entry_number,
        "voucher_type": je.voucher_type,
        "total_debit": je.total_debit,
        "total_credit": je.total_credit,
    }


@router.post("/journals/{journal_id}/reverse", status_code=status.HTTP_201_CREATED)
def reverse_voucher(
    journal_id: int,
    ctx: AuthContext = Depends(require_permission("accounting", "approve")),
    db: Session = Depends(get_db),
):
    rev = reverse_journal_entry(db, company_id=ctx.company_id, user_id=ctx.user.id, journal_id=journal_id)
    return {"id": rev.id, "entry_number": rev.entry_number}


@router.get("/general-ledger")
def general_ledger(
    account_id: Optional[int] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return get_account_ledger(
        db, company_id=ctx.company_id, account_id=account_id, start_date=start_date, end_date=end_date
    )


@router.get("/cash-book")
def cash_book(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return get_account_ledger(
        db, company_id=ctx.company_id, sub_types=["CASH"], start_date=start_date, end_date=end_date
    )


@router.get("/bank-book")
def bank_book(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return get_account_ledger(
        db, company_id=ctx.company_id, sub_types=["BANK"], start_date=start_date, end_date=end_date
    )


@router.get("/receivables-payables")
def receivables_and_payables(
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return get_outstanding_ar_ap(db, company_id=ctx.company_id)


@router.get("/bank-reconciliation")
def get_bank_reconciliations(
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    reconciliations = list(
        db.scalars(
            select(BankReconciliation)
            .where(BankReconciliation.company_id == ctx.company_id)
            .order_by(BankReconciliation.id.desc())
        ).all()
    )
    unreconciled = list(
        db.scalars(
            select(JournalEntry)
            .where(
                JournalEntry.company_id == ctx.company_id,
                JournalEntry.is_reconciled.is_(False),
                JournalEntry.voucher_type.in_(["PAYMENT", "RECEIPT", "CONTRA"]),
            )
            .order_by(JournalEntry.entry_date.desc())
        ).all()
    )
    return {
        "history": [
            {
                "id": r.id,
                "bank_account_id": r.bank_account_id,
                "statement_date": r.statement_date,
                "statement_balance": r.statement_balance,
                "book_balance": r.book_balance,
                "difference_amount": r.difference_amount,
                "status": r.status,
            }
            for r in reconciliations
        ],
        "unreconciled_entries": [
            {
                "id": j.id,
                "entry_number": j.entry_number,
                "entry_date": j.entry_date,
                "voucher_type": j.voucher_type,
                "narration": j.narration,
                "amount": j.total_debit,
            }
            for j in unreconciled
        ],
    }


@router.post("/bank-reconciliation", status_code=status.HTTP_201_CREATED)
def submit_bank_reconciliation(
    payload: BankReconciliationCreateRequest,
    ctx: AuthContext = Depends(require_permission("accounting", "create")),
    db: Session = Depends(get_db),
):
    rec = reconcile_bank_statement(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": rec.id,
        "statement_balance": rec.statement_balance,
        "book_balance": rec.book_balance,
        "difference_amount": rec.difference_amount,
        "status": rec.status,
    }


@router.get("/reports/trial-balance")
def trial_balance(
    as_of_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return generate_trial_balance(db, company_id=ctx.company_id, as_of_date=as_of_date)


@router.get("/reports/trial-balance/export")
def export_trial_balance_excel(
    as_of_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("accounting", "export")),
    db: Session = Depends(get_db),
):
    tb = generate_trial_balance(db, company_id=ctx.company_id, as_of_date=as_of_date)
    return build_excel_response(
        filename=f"trial_balance_{as_of_date}.xlsx",
        sheet_title="Trial Balance",
        headers=["Code", "Account Name", "Type", "Debit", "Credit"],
        rows=[
            [r["code"], r["name"], r["account_type"], r["debit"], r["credit"]] for r in tb["rows"]
        ]
        + [["", "TOTAL", "", tb["total_debit"], tb["total_credit"]]],
    )


@router.get("/reports/profit-loss")
def profit_and_loss(
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return generate_profit_and_loss(db, company_id=ctx.company_id, start_date=start_date, end_date=end_date)


@router.get("/reports/balance-sheet")
def balance_sheet(
    as_of_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return generate_balance_sheet(db, company_id=ctx.company_id, as_of_date=as_of_date)


@router.get("/reports/cash-flow")
def cash_flow(
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("accounting", "view")),
    db: Session = Depends(get_db),
):
    return generate_cash_flow_statement(db, company_id=ctx.company_id, start_date=start_date, end_date=end_date)
