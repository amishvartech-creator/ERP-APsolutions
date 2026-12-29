import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Account, Expense, ExpenseCategory
from app.models.core import Notification
from app.models.hr import Department
from app.schemas.expenses import (
    ExpenseCreateRequest,
    ExpensePayRequest,
    ExpenseUpdateRequest,
)
from app.services.accounting_helper import get_account_by_code, post_balanced_journal_entry
from app.services.audit_service import record_audit_log
from app.utils.sequences import next_document_number


def _advance_due_date(base_date: date, freq: Optional[str]) -> date:
    if freq == "DAILY":
        return base_date + timedelta(days=1)
    if freq == "WEEKLY":
        return base_date + timedelta(days=7)
    if freq == "QUARTERLY":
        months_ahead = 3
    elif freq == "YEARLY":
        months_ahead = 12
    else:
        months_ahead = 1

    month = base_date.month - 1 + months_ahead
    year = base_date.year + month // 12
    month = month % 12 + 1
    day = min(base_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def create_expense_entry(
    db: Session, *, company_id: int, user_id: int, payload: ExpenseCreateRequest
) -> Expense:
    cat = db.scalar(
        select(ExpenseCategory).where(
            ExpenseCategory.id == payload.category_id,
            ExpenseCategory.company_id == company_id,
            ExpenseCategory.deleted_at.is_(None),
        )
    )
    if not cat:
        raise AppException("Expense category not found", status_code=status.HTTP_404_NOT_FOUND)

    if payload.department_id:
        dept = db.scalar(
            select(Department).where(
                Department.id == payload.department_id,
                Department.company_id == company_id,
                Department.deleted_at.is_(None),
            )
        )
        if not dept:
            raise AppException("Department not found", status_code=status.HTTP_404_NOT_FOUND)

    exp_num = next_document_number(db, company_id=company_id, doc_type="EXPENSE", prefix="EXP")
    total_amt = (Decimal(str(payload.amount)) + Decimal(str(payload.gst_amount))).quantize(Decimal("0.01"))
    next_due = None
    if payload.is_recurring:
        freq = payload.recurring_frequency or "MONTHLY"
        next_due = payload.next_due_date or _advance_due_date(payload.expense_date, freq)

    exp = Expense(
        company_id=company_id,
        expense_number=exp_num,
        expense_date=payload.expense_date,
        category_id=cat.id,
        department_id=payload.department_id,
        vendor_name=payload.vendor_name,
        paid_from_account_id=payload.paid_from_account_id,
        amount=payload.amount,
        gst_amount=payload.gst_amount,
        total_amount=total_amt,
        payment_method=payload.payment_method,
        is_recurring=payload.is_recurring,
        recurring_frequency=payload.recurring_frequency if payload.is_recurring else None,
        next_due_date=next_due,
        status="PENDING_APPROVAL",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(exp)
    db.flush()

    db.add(
        Notification(
            company_id=company_id,
            category="APPROVAL",
            title=f"Expense Pending Approval: {exp_num}",
            message=f"{cat.name} expense of {total_amt} awaits approval.",
            reference_type="EXPENSE",
            reference_id=exp.id,
        )
    )
    record_audit_log(
        db,
        action="CREATE",
        module="expenses",
        user_id=user_id,
        company_id=company_id,
        record_id=exp.id,
        new_values={"expense_number": exp_num, "total_amount": str(total_amt)},
    )
    db.commit()
    db.refresh(exp)
    return exp


def update_expense_entry(
    db: Session, *, company_id: int, expense_id: int, payload: ExpenseUpdateRequest
) -> Expense:
    exp = db.scalar(
        select(Expense).where(
            Expense.id == expense_id,
            Expense.company_id == company_id,
            Expense.deleted_at.is_(None),
        )
    )
    if not exp:
        raise AppException("Expense not found", status_code=status.HTTP_404_NOT_FOUND)
    if exp.status not in {"DRAFT", "PENDING_APPROVAL"}:
        raise AppException("Only pending or draft expenses may be edited", status_code=status.HTTP_400_BAD_REQUEST)

    exp.expense_date = payload.expense_date
    exp.category_id = payload.category_id
    exp.department_id = payload.department_id
    exp.vendor_name = payload.vendor_name
    exp.paid_from_account_id = payload.paid_from_account_id
    exp.amount = payload.amount
    exp.gst_amount = payload.gst_amount
    exp.total_amount = (Decimal(str(payload.amount)) + Decimal(str(payload.gst_amount))).quantize(Decimal("0.01"))
    exp.payment_method = payload.payment_method
    exp.is_recurring = payload.is_recurring
    exp.recurring_frequency = payload.recurring_frequency if payload.is_recurring else None
    exp.next_due_date = payload.next_due_date
    exp.notes = payload.notes
    db.commit()
    db.refresh(exp)
    return exp


def approve_or_reject_expense(
    db: Session, *, company_id: int, user_id: int, expense_id: int, approve: bool
) -> Expense:
    exp = db.scalar(
        select(Expense)
        .where(Expense.id == expense_id, Expense.company_id == company_id, Expense.deleted_at.is_(None))
        .with_for_update()
    )
    if not exp:
        raise AppException("Expense not found", status_code=status.HTTP_404_NOT_FOUND)
    if exp.status not in {"DRAFT", "PENDING_APPROVAL"}:
        raise AppException(f"Cannot change approval on status {exp.status}", status_code=status.HTTP_400_BAD_REQUEST)

    exp.status = "APPROVED" if approve else "REJECTED"
    exp.approved_by = user_id
    exp.approved_at = utcnow_naive()
    record_audit_log(
        db,
        action="APPROVE" if approve else "REJECT",
        module="expenses",
        user_id=user_id,
        company_id=company_id,
        record_id=exp.id,
        new_values={"expense_number": exp.expense_number, "status": exp.status},
    )
    db.commit()
    db.refresh(exp)
    return exp


def mark_expense_paid(
    db: Session, *, company_id: int, user_id: int, expense_id: int, payload: ExpensePayRequest
) -> Expense:
    exp = db.scalar(
        select(Expense)
        .where(Expense.id == expense_id, Expense.company_id == company_id, Expense.deleted_at.is_(None))
        .with_for_update()
    )
    if not exp:
        raise AppException("Expense not found", status_code=status.HTTP_404_NOT_FOUND)
    if exp.status != "APPROVED":
        raise AppException("Expense must be APPROVED before payment", status_code=status.HTTP_400_BAD_REQUEST)

    cat = db.scalar(select(ExpenseCategory).where(ExpenseCategory.id == exp.category_id))
    exp_acc_id = cat.default_account_id if cat and cat.default_account_id else get_account_by_code(db, company_id, "5200").id

    if payload.paid_from_account_id or exp.paid_from_account_id:
        pay_acc_id = payload.paid_from_account_id or exp.paid_from_account_id
        pay_acc = db.scalar(select(Account).where(Account.id == pay_acc_id, Account.company_id == company_id))
        if not pay_acc:
            raise AppException("Payment account not found", status_code=status.HTTP_404_NOT_FOUND)
    else:
        pay_acc = get_account_by_code(db, company_id, "1001" if payload.payment_method == "CASH" else "1010")

    lines = [
        {"account_id": exp_acc_id, "debit": exp.amount, "credit": Decimal("0.00"), "description": exp.expense_number},
        {"account_id": pay_acc.id, "debit": Decimal("0.00"), "credit": exp.total_amount, "description": exp.expense_number},
    ]
    if Decimal(str(exp.gst_amount)) > 0:
        cgst_in = (Decimal(str(exp.gst_amount)) / Decimal("2")).quantize(Decimal("0.01"))
        sgst_in = (Decimal(str(exp.gst_amount)) - cgst_in).quantize(Decimal("0.01"))
        lines.append({"account_id": get_account_by_code(db, company_id, "1300").id, "debit": cgst_in, "credit": Decimal("0.00")})
        if sgst_in > 0:
            lines.append({"account_id": get_account_by_code(db, company_id, "1310").id, "debit": sgst_in, "credit": Decimal("0.00")})

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.payment_date or exp.expense_date,
        voucher_type="EXPENSE",
        narration=f"Expense Paid {exp.expense_number} ({cat.name if cat else 'Expense'})",
        reference_type="EXPENSE",
        reference_id=exp.id,
        created_by=user_id,
        lines=lines,
    )

    exp.status = "PAID"
    exp.payment_method = payload.payment_method
    exp.paid_from_account_id = pay_acc.id
    exp.journal_entry_id = je.id
    record_audit_log(
        db,
        action="PAY",
        module="expenses",
        user_id=user_id,
        company_id=company_id,
        record_id=exp.id,
        new_values={"expense_number": exp.expense_number, "journal_entry_id": je.id},
    )
    db.commit()
    db.refresh(exp)
    return exp


def generate_due_recurring_expenses(
    db: Session, *, company_id: int, user_id: int, as_of_date: date
) -> list[Expense]:
    templates = list(
        db.scalars(
            select(Expense)
            .where(
                Expense.company_id == company_id,
                Expense.deleted_at.is_(None),
                Expense.is_recurring.is_(True),
                Expense.next_due_date.is_not(None),
                Expense.next_due_date <= as_of_date,
            )
            .with_for_update()
        ).all()
    )
    created: list[Expense] = []
    for tmpl in templates:
        due_dt = tmpl.next_due_date
        exp_num = next_document_number(db, company_id=company_id, doc_type="EXPENSE", prefix="EXP")
        child = Expense(
            company_id=company_id,
            expense_number=exp_num,
            expense_date=due_dt,
            category_id=tmpl.category_id,
            department_id=tmpl.department_id,
            vendor_name=tmpl.vendor_name,
            paid_from_account_id=tmpl.paid_from_account_id,
            amount=tmpl.amount,
            gst_amount=tmpl.gst_amount,
            total_amount=tmpl.total_amount,
            payment_method=tmpl.payment_method,
            is_recurring=False,
            status="PENDING_APPROVAL",
            notes=f"Auto-generated recurring expense from {tmpl.expense_number}",
            created_by=user_id,
        )
        db.add(child)
        tmpl.next_due_date = _advance_due_date(due_dt, tmpl.recurring_frequency)
        created.append(child)

    db.commit()
    return created


def get_expense_reports(
    db: Session, *, company_id: int, start_date: date, end_date: date
) -> dict:
    base_filter = [
        Expense.company_id == company_id,
        Expense.deleted_at.is_(None),
        Expense.status.in_(["APPROVED", "PAID"]),
        Expense.expense_date >= start_date,
        Expense.expense_date <= end_date,
    ]

    daily_rows = db.execute(
        select(Expense.expense_date, func.coalesce(func.sum(Expense.total_amount), 0))
        .where(*base_filter)
        .group_by(Expense.expense_date)
        .order_by(Expense.expense_date.asc())
    ).all()

    monthly_rows = db.execute(
        select(
            func.year(Expense.expense_date),
            func.month(Expense.expense_date),
            func.coalesce(func.sum(Expense.total_amount), 0),
        )
        .where(*base_filter)
        .group_by(func.year(Expense.expense_date), func.month(Expense.expense_date))
        .order_by(func.year(Expense.expense_date), func.month(Expense.expense_date))
    ).all()

    cat_rows = db.execute(
        select(ExpenseCategory.name, func.coalesce(func.sum(Expense.total_amount), 0))
        .select_from(Expense)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .where(*base_filter)
        .group_by(ExpenseCategory.name)
        .order_by(func.sum(Expense.total_amount).desc())
    ).all()

    dept_rows = db.execute(
        select(
            func.coalesce(Department.name, "Unassigned"),
            func.coalesce(func.sum(Expense.total_amount), 0),
        )
        .select_from(Expense)
        .outerjoin(Department, Department.id == Expense.department_id)
        .where(*base_filter)
        .group_by(Department.name)
        .order_by(func.sum(Expense.total_amount).desc())
    ).all()

    return {
        "start_date": start_date,
        "end_date": end_date,
        "daily_expenses": [
            {"date": dt.isoformat(), "amount": str(Decimal(str(amt)).quantize(Decimal("0.01")))}
            for dt, amt in daily_rows
        ],
        "monthly_expenses": [
            {
                "month": f"{int(y)}-{int(m):02d}",
                "amount": str(Decimal(str(amt)).quantize(Decimal("0.01"))),
            }
            for y, m, amt in monthly_rows
        ],
        "category_wise": [
            {"category": name, "amount": str(Decimal(str(amt)).quantize(Decimal("0.01")))}
            for name, amt in cat_rows
        ],
        "department_wise": [
            {"department": name, "amount": str(Decimal(str(amt)).quantize(Decimal("0.01")))}
            for name, amt in dept_rows
        ],
    }
