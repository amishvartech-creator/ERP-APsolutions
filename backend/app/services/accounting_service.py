from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Account, BankReconciliation, JournalEntry, JournalEntryLine
from app.models.parties import Customer, Supplier
from app.models.purchases import PurchaseInvoice
from app.models.sales import Invoice
from app.schemas.accounting import (
    BankReconciliationCreateRequest,
    JournalEntryCreateRequest,
)
from app.services.accounting_helper import post_balanced_journal_entry
from app.services.audit_service import record_audit_log


def create_manual_voucher(
    db: Session, *, company_id: int, user_id: int, payload: JournalEntryCreateRequest
) -> JournalEntry:
    if payload.voucher_type == "CONTRA":
        acct_ids = [ln.account_id for ln in payload.lines]
        accts = list(
            db.scalars(
                select(Account).where(Account.company_id == company_id, Account.id.in_(acct_ids))
            ).all()
        )
        if len(accts) != len(set(acct_ids)) or any(a.sub_type not in {"CASH", "BANK"} for a in accts):
            raise AppException(
                "Contra vouchers may only transfer between Cash and Bank accounts",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_CONTRA_ACCOUNTS",
            )

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.entry_date,
        voucher_type=payload.voucher_type,
        narration=payload.narration.strip(),
        reference_type="MANUAL_VOUCHER",
        created_by=user_id,
        lines=[
            {
                "account_id": ln.account_id,
                "debit": ln.debit_amount,
                "credit": ln.credit_amount,
                "description": ln.description,
            }
            for ln in payload.lines
        ],
    )
    record_audit_log(
        db,
        action="CREATE",
        module="accounting",
        user_id=user_id,
        company_id=company_id,
        record_id=je.id,
        new_values={"entry_number": je.entry_number, "voucher_type": je.voucher_type, "amount": str(je.total_debit)},
    )
    db.commit()
    db.refresh(je)
    return je


def reverse_journal_entry(
    db: Session, *, company_id: int, user_id: int, journal_id: int
) -> JournalEntry:
    orig = db.scalar(
        select(JournalEntry)
        .where(JournalEntry.id == journal_id, JournalEntry.company_id == company_id)
        .with_for_update()
    )
    if not orig:
        raise AppException("Journal entry not found", status_code=status.HTTP_404_NOT_FOUND)
    if orig.status == "REVERSED":
        raise AppException("Journal entry is already reversed", status_code=status.HTTP_400_BAD_REQUEST)

    orig.status = "REVERSED"
    rev_lines = [
        {
            "account_id": ln.account_id,
            "debit": ln.credit_amount,
            "credit": ln.debit_amount,
            "party_type": ln.party_type,
            "party_id": ln.party_id,
            "description": f"Reversal of {orig.entry_number}",
        }
        for ln in orig.lines
    ]
    rev_je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=date.today(),
        voucher_type="JOURNAL",
        narration=f"Reversal of {orig.entry_number}: {orig.narration or ''}",
        reference_type="REVERSAL",
        reference_id=orig.id,
        created_by=user_id,
        lines=rev_lines,
    )
    db.commit()
    db.refresh(rev_je)
    return rev_je


def get_account_ledger(
    db: Session,
    *,
    company_id: int,
    account_id: Optional[int] = None,
    sub_types: Optional[list[str]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    acct_stmt = select(Account).where(Account.company_id == company_id)
    if account_id:
        acct_stmt = acct_stmt.where(Account.id == account_id)
    elif sub_types:
        acct_stmt = acct_stmt.where(Account.sub_type.in_(sub_types))
    accounts = list(db.scalars(acct_stmt.order_by(Account.code.asc())).all())
    if not accounts:
        return {"accounts": [], "opening_balance": Decimal("0.00"), "closing_balance": Decimal("0.00"), "entries": []}

    target_ids = [a.id for a in accounts]
    base_opening = sum((Decimal(str(a.opening_balance)) for a in accounts), Decimal("0.00"))

    # Movements prior to start_date
    prior_delta = Decimal("0.00")
    if start_date:
        prior_rows = db.execute(
            select(Account.normal_balance, JournalEntryLine.debit_amount, JournalEntryLine.credit_amount)
            .select_from(JournalEntryLine)
            .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
            .join(Account, Account.id == JournalEntryLine.account_id)
            .where(
                JournalEntry.company_id == company_id,
                JournalEntryLine.account_id.in_(target_ids),
                JournalEntry.entry_date < start_date,
            )
        ).all()
        for norm, dr, cr in prior_rows:
            d = Decimal(str(dr))
            c = Decimal(str(cr))
            prior_delta += (d - c) if norm == "DEBIT" else (c - d)

    opening = (base_opening + prior_delta).quantize(Decimal("0.01"))

    stmt = (
        select(JournalEntry, JournalEntryLine, Account)
        .select_from(JournalEntryLine)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .join(Account, Account.id == JournalEntryLine.account_id)
        .where(
            JournalEntry.company_id == company_id,
            JournalEntryLine.account_id.in_(target_ids),
        )
    )
    if start_date:
        stmt = stmt.where(JournalEntry.entry_date >= start_date)
    if end_date:
        stmt = stmt.where(JournalEntry.entry_date <= end_date)

    rows = db.execute(stmt.order_by(JournalEntry.entry_date.asc(), JournalEntry.id.asc(), JournalEntryLine.id.asc())).all()

    running = opening
    entries = []
    for je, ln, acc in rows:
        dr = Decimal(str(ln.debit_amount))
        cr = Decimal(str(ln.credit_amount))
        running += (dr - cr) if acc.normal_balance == "DEBIT" else (cr - dr)
        running = running.quantize(Decimal("0.01"))
        entries.append(
            {
                "journal_id": je.id,
                "entry_number": je.entry_number,
                "entry_date": je.entry_date,
                "voucher_type": je.voucher_type,
                "account_code": acc.code,
                "account_name": acc.name,
                "narration": ln.description or je.narration or "",
                "debit": dr,
                "credit": cr,
                "running_balance": running,
                "is_reconciled": je.is_reconciled,
            }
        )

    return {
        "accounts": [{"id": a.id, "code": a.code, "name": a.name} for a in accounts],
        "opening_balance": opening,
        "closing_balance": running,
        "entries": entries,
    }


def reconcile_bank_statement(
    db: Session, *, company_id: int, user_id: int, payload: BankReconciliationCreateRequest
) -> BankReconciliation:
    bank_acc = db.scalar(
        select(Account).where(
            Account.id == payload.bank_account_id,
            Account.company_id == company_id,
            Account.sub_type.in_(["BANK", "CASH"]),
        )
    )
    if not bank_acc:
        raise AppException("Bank/Cash account not found", status_code=status.HTTP_404_NOT_FOUND)

    now = utcnow_naive()
    if payload.reconciled_journal_ids:
        entries = db.scalars(
            select(JournalEntry).where(
                JournalEntry.company_id == company_id,
                JournalEntry.id.in_(payload.reconciled_journal_ids),
            )
        ).all()
        for je in entries:
            je.is_reconciled = True
            je.reconciled_at = now

    dr_sum, cr_sum = db.execute(
        select(
            func.coalesce(func.sum(JournalEntryLine.debit_amount), 0),
            func.coalesce(func.sum(JournalEntryLine.credit_amount), 0),
        )
        .select_from(JournalEntryLine)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .where(
            JournalEntry.company_id == company_id,
            JournalEntryLine.account_id == bank_acc.id,
            JournalEntry.entry_date <= payload.statement_date,
        )
    ).one()

    book_balance = (
        Decimal(str(bank_acc.opening_balance)) + Decimal(str(dr_sum)) - Decimal(str(cr_sum))
    ).quantize(Decimal("0.01"))
    diff = (payload.statement_balance - book_balance).quantize(Decimal("0.01"))

    rec = BankReconciliation(
        company_id=company_id,
        bank_account_id=bank_acc.id,
        statement_date=payload.statement_date,
        statement_balance=payload.statement_balance,
        book_balance=book_balance,
        difference_amount=diff,
        status="COMPLETED" if diff == 0 else "DISCREPANCY",
        notes=payload.notes,
        reconciled_by=user_id,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def _account_movements_map(
    db: Session,
    company_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[int, tuple[Decimal, Decimal]]:
    conds = [JournalEntry.company_id == company_id]
    if start_date:
        conds.append(JournalEntry.entry_date >= start_date)
    if end_date:
        conds.append(JournalEntry.entry_date <= end_date)

    rows = db.execute(
        select(
            JournalEntryLine.account_id,
            func.coalesce(func.sum(JournalEntryLine.debit_amount), 0),
            func.coalesce(func.sum(JournalEntryLine.credit_amount), 0),
        )
        .select_from(JournalEntryLine)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .where(and_(*conds))
        .group_by(JournalEntryLine.account_id)
    ).all()
    return {
        aid: (Decimal(str(dr)).quantize(Decimal("0.01")), Decimal(str(cr)).quantize(Decimal("0.01")))
        for aid, dr, cr in rows
    }


def generate_trial_balance(db: Session, *, company_id: int, as_of_date: date) -> dict:
    accounts = list(
        db.scalars(select(Account).where(Account.company_id == company_id).order_by(Account.code.asc())).all()
    )
    mv = _account_movements_map(db, company_id, end_date=as_of_date)

    rows = []
    total_dr = Decimal("0.00")
    total_cr = Decimal("0.00")

    for acc in accounts:
        dr_mv, cr_mv = mv.get(acc.id, (Decimal("0.00"), Decimal("0.00")))
        op = Decimal(str(acc.opening_balance))
        signed_bal = (op + dr_mv - cr_mv) if acc.normal_balance == "DEBIT" else (op + cr_mv - dr_mv)

        if signed_bal == 0 and dr_mv == 0 and cr_mv == 0:
            continue

        if acc.normal_balance == "DEBIT":
            debit_col = signed_bal if signed_bal >= 0 else Decimal("0.00")
            credit_col = abs(signed_bal) if signed_bal < 0 else Decimal("0.00")
        else:
            credit_col = signed_bal if signed_bal >= 0 else Decimal("0.00")
            debit_col = abs(signed_bal) if signed_bal < 0 else Decimal("0.00")

        debit_col = debit_col.quantize(Decimal("0.01"))
        credit_col = credit_col.quantize(Decimal("0.01"))
        total_dr += debit_col
        total_cr += credit_col
        rows.append(
            {
                "account_id": acc.id,
                "code": acc.code,
                "name": acc.name,
                "account_type": acc.account_type,
                "debit": debit_col,
                "credit": credit_col,
            }
        )

    return {
        "as_of_date": as_of_date,
        "rows": rows,
        "total_debit": total_dr.quantize(Decimal("0.01")),
        "total_credit": total_cr.quantize(Decimal("0.01")),
        "is_balanced": total_dr.quantize(Decimal("0.01")) == total_cr.quantize(Decimal("0.01")),
    }


def generate_profit_and_loss(
    db: Session, *, company_id: int, start_date: date, end_date: date
) -> dict:
    accounts = list(
        db.scalars(
            select(Account)
            .where(Account.company_id == company_id, Account.account_type.in_(["INCOME", "EXPENSE"]))
            .order_by(Account.code.asc())
        ).all()
    )
    mv = _account_movements_map(db, company_id, start_date=start_date, end_date=end_date)

    income_items = []
    expense_items = []
    total_income = Decimal("0.00")
    total_expenses = Decimal("0.00")

    for acc in accounts:
        dr_mv, cr_mv = mv.get(acc.id, (Decimal("0.00"), Decimal("0.00")))
        if acc.account_type == "INCOME":
            net = (cr_mv - dr_mv).quantize(Decimal("0.01"))
            if net != 0:
                income_items.append({"code": acc.code, "name": acc.name, "amount": net})
                total_income += net
        else:
            net = (dr_mv - cr_mv).quantize(Decimal("0.01"))
            if net != 0:
                expense_items.append({"code": acc.code, "name": acc.name, "amount": net})
                total_expenses += net

    net_profit = (total_income - total_expenses).quantize(Decimal("0.01"))
    return {
        "start_date": start_date,
        "end_date": end_date,
        "income_items": income_items,
        "expense_items": expense_items,
        "total_income": total_income.quantize(Decimal("0.01")),
        "total_expenses": total_expenses.quantize(Decimal("0.01")),
        "net_profit": net_profit,
    }


def generate_balance_sheet(db: Session, *, company_id: int, as_of_date: date) -> dict:
    accounts = list(
        db.scalars(select(Account).where(Account.company_id == company_id).order_by(Account.code.asc())).all()
    )
    mv = _account_movements_map(db, company_id, end_date=as_of_date)

    assets = []
    liabilities = []
    equity = []
    total_assets = Decimal("0.00")
    total_liabilities = Decimal("0.00")
    total_equity = Decimal("0.00")
    cumulative_income = Decimal("0.00")
    cumulative_expense = Decimal("0.00")

    for acc in accounts:
        dr_mv, cr_mv = mv.get(acc.id, (Decimal("0.00"), Decimal("0.00")))
        op = Decimal(str(acc.opening_balance))

        if acc.account_type == "ASSET":
            bal = (op + dr_mv - cr_mv).quantize(Decimal("0.01"))
            if bal != 0:
                assets.append({"code": acc.code, "name": acc.name, "amount": bal})
                total_assets += bal
        elif acc.account_type == "LIABILITY":
            bal = (op + cr_mv - dr_mv).quantize(Decimal("0.01"))
            if bal != 0:
                liabilities.append({"code": acc.code, "name": acc.name, "amount": bal})
                total_liabilities += bal
        elif acc.account_type == "EQUITY":
            bal = (op + cr_mv - dr_mv).quantize(Decimal("0.01"))
            if bal != 0:
                equity.append({"code": acc.code, "name": acc.name, "amount": bal})
                total_equity += bal
        elif acc.account_type == "INCOME":
            cumulative_income += (op + cr_mv - dr_mv) if acc.normal_balance == "CREDIT" else (cr_mv - dr_mv - op)
        elif acc.account_type == "EXPENSE":
            cumulative_expense += (op + dr_mv - cr_mv) if acc.normal_balance == "DEBIT" else (dr_mv - cr_mv - op)

    retained_earnings = (cumulative_income - cumulative_expense).quantize(Decimal("0.01"))
    if retained_earnings != 0:
        equity.append({"code": "RE", "name": "Current Period Retained Earnings (Net Profit)", "amount": retained_earnings})
        total_equity += retained_earnings

    total_assets = total_assets.quantize(Decimal("0.01"))
    total_liabilities = total_liabilities.quantize(Decimal("0.01"))
    total_equity = total_equity.quantize(Decimal("0.01"))
    liab_plus_eq = (total_liabilities + total_equity).quantize(Decimal("0.01"))

    return {
        "as_of_date": as_of_date,
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "total_liabilities_and_equity": liab_plus_eq,
        "is_balanced": total_assets == liab_plus_eq,
    }


def generate_cash_flow_statement(
    db: Session, *, company_id: int, start_date: date, end_date: date
) -> dict:
    cash_ledger = get_account_ledger(
        db, company_id=company_id, sub_types=["CASH", "BANK"], start_date=start_date, end_date=end_date
    )
    operating_in = Decimal("0.00")
    operating_out = Decimal("0.00")
    financing_investing = Decimal("0.00")

    for row in cash_ledger["entries"]:
        net = row["debit"] - row["credit"]
        if row["voucher_type"] in {"RECEIPT", "PAYMENT", "SALES", "PURCHASE", "EXPENSE", "PAYROLL"}:
            if net >= 0:
                operating_in += net
            else:
                operating_out += abs(net)
        else:
            financing_investing += net

    operating_net = (operating_in - operating_out).quantize(Decimal("0.01"))
    financing_investing = financing_investing.quantize(Decimal("0.01"))
    net_change = (operating_net + financing_investing).quantize(Decimal("0.01"))

    return {
        "start_date": start_date,
        "end_date": end_date,
        "opening_cash": cash_ledger["opening_balance"],
        "operating_inflows": operating_in.quantize(Decimal("0.01")),
        "operating_outflows": operating_out.quantize(Decimal("0.01")),
        "net_operating_cash": operating_net,
        "investing_and_financing_cash": financing_investing,
        "net_change_in_cash": net_change,
        "closing_cash": cash_ledger["closing_balance"],
    }


def get_outstanding_ar_ap(db: Session, *, company_id: int) -> dict:
    inv_rows = db.execute(
        select(Invoice.id, Invoice.invoice_number, Invoice.invoice_date, Invoice.due_date, Customer.name, Invoice.grand_total, Invoice.balance_due, Invoice.payment_status)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(
            Invoice.company_id == company_id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "POSTED",
            Invoice.balance_due > 0,
        )
        .order_by(Invoice.due_date.asc())
    ).all()

    bill_rows = db.execute(
        select(PurchaseInvoice.id, PurchaseInvoice.bill_number, PurchaseInvoice.bill_date, PurchaseInvoice.due_date, Supplier.name, PurchaseInvoice.grand_total, PurchaseInvoice.balance_due, PurchaseInvoice.payment_status)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(
            PurchaseInvoice.company_id == company_id,
            PurchaseInvoice.deleted_at.is_(None),
            PurchaseInvoice.status == "POSTED",
            PurchaseInvoice.balance_due > 0,
        )
        .order_by(PurchaseInvoice.due_date.asc())
    ).all()

    receivables = [
        {
            "id": r.id,
            "number": r.invoice_number,
            "date": r.invoice_date,
            "due_date": r.due_date,
            "party_name": r.name,
            "grand_total": r.grand_total,
            "balance_due": r.balance_due,
            "status": r.payment_status,
        }
        for r in inv_rows
    ]
    payables = [
        {
            "id": r.id,
            "number": r.bill_number,
            "date": r.bill_date,
            "due_date": r.due_date,
            "party_name": r.name,
            "grand_total": r.grand_total,
            "balance_due": r.balance_due,
            "status": r.payment_status,
        }
        for r in bill_rows
    ]
    return {
        "total_receivables": sum((Decimal(str(r["balance_due"])) for r in receivables), Decimal("0.00")),
        "total_payables": sum((Decimal(str(p["balance_due"])) for p in payables), Decimal("0.00")),
        "receivables": receivables,
        "payables": payables,
    }
