from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.accounting import Account, JournalEntry, JournalEntryLine
from app.utils.sequences import next_document_number


def get_account_by_code(db: Session, company_id: int, code: str) -> Account:
    account = db.scalar(
        select(Account).where(Account.company_id == company_id, Account.code == code)
    )
    if not account:
        raise AppException(
            f"System Chart of Accounts missing account code '{code}'",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="MISSING_GL_ACCOUNT",
        )
    return account


def post_balanced_journal_entry(
    db: Session,
    *,
    company_id: int,
    entry_date: date,
    voucher_type: str,
    narration: str,
    lines: list[dict],
    reference_type: Optional[str] = None,
    reference_id: Optional[int] = None,
    created_by: Optional[int] = None,
) -> JournalEntry:
    """
    Create a strictly balanced double-entry JournalEntry (SUM(debit) == SUM(credit))
    and update each referenced Account's current_balance inside the active DB transaction.
    """
    cleaned_lines = [
        ln
        for ln in lines
        if Decimal(str(ln.get("debit", 0))) > 0 or Decimal(str(ln.get("credit", 0))) > 0
    ]
    if len(cleaned_lines) < 2:
        raise AppException(
            "A valid double-entry journal requires at least two non-zero lines",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_JOURNAL_LINES",
        )

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for ln in cleaned_lines:
        dr = Decimal(str(ln.get("debit", "0.00"))).quantize(Decimal("0.01"))
        cr = Decimal(str(ln.get("credit", "0.00"))).quantize(Decimal("0.01"))
        if dr > 0 and cr > 0:
            raise AppException(
                "Journal line cannot carry both debit and credit amounts",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        total_debit += dr
        total_credit += cr

    if total_debit != total_credit or total_debit <= 0:
        raise AppException(
            f"Unbalanced journal entry: debit={total_debit}, credit={total_credit}",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="UNBALANCED_JOURNAL",
        )

    entry_number = next_document_number(db, company_id=company_id, doc_type="JOURNAL_ENTRY", prefix="JV")
    je = JournalEntry(
        company_id=company_id,
        entry_number=entry_number,
        entry_date=entry_date,
        voucher_type=voucher_type,
        reference_type=reference_type,
        reference_id=reference_id,
        narration=narration,
        total_debit=total_debit,
        total_credit=total_credit,
        status="POSTED",
        posted_by=created_by,
        created_by=created_by,
    )
    db.add(je)
    db.flush()

    for ln in cleaned_lines:
        account_id = ln["account_id"]
        account = db.scalar(
            select(Account)
            .where(Account.id == account_id, Account.company_id == company_id)
            .with_for_update()
        )
        if not account:
            raise AppException("Invalid GL account reference", status_code=status.HTTP_404_NOT_FOUND)

        dr = Decimal(str(ln.get("debit", "0.00"))).quantize(Decimal("0.01"))
        cr = Decimal(str(ln.get("credit", "0.00"))).quantize(Decimal("0.01"))

        db.add(
            JournalEntryLine(
                journal_entry_id=je.id,
                account_id=account.id,
                debit_amount=dr,
                credit_amount=cr,
                party_type=ln.get("party_type"),
                party_id=ln.get("party_id"),
                description=ln.get("description"),
            )
        )

        if account.normal_balance == "DEBIT":
            account.current_balance = (Decimal(str(account.current_balance)) + dr - cr).quantize(Decimal("0.01"))
        else:
            account.current_balance = (Decimal(str(account.current_balance)) + cr - dr).quantize(Decimal("0.01"))

    db.flush()
    return je
