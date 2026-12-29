from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
from app.models.accounting import Expense, ExpenseCategory
from app.models.hr import Department
from app.schemas.expenses import (
    ExpenseApprovalRequest,
    ExpenseCategoryCreateRequest,
    ExpenseCategoryResponse,
    ExpenseCreateRequest,
    ExpensePayRequest,
    ExpenseUpdateRequest,
)
from app.services.expense_service import (
    approve_or_reject_expense,
    create_expense_entry,
    generate_due_recurring_expenses,
    get_expense_reports,
    mark_expense_paid,
    update_expense_entry,
)
from app.utils.excel import build_excel_response
from app.utils.files import resolve_safe_upload, save_validated_document

settings = get_settings()
router = APIRouter(prefix="/expenses", tags=["Expenses"])


@router.get("/categories", response_model=list[ExpenseCategoryResponse])
def list_expense_categories(
    ctx: AuthContext = Depends(require_permission("expenses", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(ExpenseCategory)
            .where(ExpenseCategory.company_id == ctx.company_id, ExpenseCategory.deleted_at.is_(None))
            .order_by(ExpenseCategory.name.asc())
        ).all()
    )


@router.post("/categories", response_model=ExpenseCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_expense_category(
    payload: ExpenseCategoryCreateRequest,
    ctx: AuthContext = Depends(require_permission("expenses", "create")),
    db: Session = Depends(get_db),
):
    dup = db.scalar(
        select(ExpenseCategory).where(
            ExpenseCategory.company_id == ctx.company_id, ExpenseCategory.code == payload.code.upper()
        )
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category code already exists")
    cat = ExpenseCategory(
        company_id=ctx.company_id,
        code=payload.code.upper(),
        name=payload.name.strip(),
        default_account_id=payload.default_account_id,
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.get("/reports")
def expense_reports(
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("expenses", "view")),
    db: Session = Depends(get_db),
):
    return get_expense_reports(db, company_id=ctx.company_id, start_date=start_date, end_date=end_date)


@router.get("/export")
def export_expenses_excel(
    ctx: AuthContext = Depends(require_permission("expenses", "export")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Expense, ExpenseCategory.name, Department.name)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .outerjoin(Department, Department.id == Expense.department_id)
        .where(Expense.company_id == ctx.company_id, Expense.deleted_at.is_(None))
        .order_by(Expense.expense_date.desc())
    ).all()
    return build_excel_response(
        filename="expenses.xlsx",
        sheet_title="Expenses",
        headers=["Number", "Date", "Category", "Department", "Vendor", "Amount", "GST", "Total", "Status"],
        rows=[
            [
                e.expense_number,
                e.expense_date,
                cname,
                dname or "Unassigned",
                e.vendor_name or "",
                e.amount,
                e.gst_amount,
                e.total_amount,
                e.status,
            ]
            for e, cname, dname in rows
        ],
    )


@router.get("/attachments/{filename}")
def get_expense_attachment(filename: str):
    return FileResponse(resolve_safe_upload("expenses", filename))


@router.post("/recurring/generate")
def run_recurring_expenses(
    as_of_date: date = Query(default_factory=date.today),
    ctx: AuthContext = Depends(require_permission("expenses", "create")),
    db: Session = Depends(get_db),
):
    created = generate_due_recurring_expenses(
        db, company_id=ctx.company_id, user_id=ctx.user.id, as_of_date=as_of_date
    )
    return {
        "generated_count": len(created),
        "expense_numbers": [c.expense_number for c in created],
    }


@router.get("")
def list_expenses(
    search: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    is_recurring: Optional[bool] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("expenses", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Expense, ExpenseCategory.name, Department.name)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .outerjoin(Department, Department.id == Expense.department_id)
        .where(Expense.company_id == ctx.company_id, Expense.deleted_at.is_(None))
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Expense.expense_number.ilike(like), Expense.vendor_name.ilike(like), Expense.notes.ilike(like)))
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    if department_id:
        stmt = stmt.where(Expense.department_id == department_id)
    if status_filter:
        stmt = stmt.where(Expense.status == status_filter)
    if is_recurring is not None:
        stmt = stmt.where(Expense.is_recurring.is_(is_recurring))

    rows = db.execute(stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())).all()
    return [
        {
            "id": e.id,
            "expense_number": e.expense_number,
            "expense_date": e.expense_date,
            "category_id": e.category_id,
            "category_name": cname,
            "department_id": e.department_id,
            "department_name": dname,
            "vendor_name": e.vendor_name,
            "amount": e.amount,
            "gst_amount": e.gst_amount,
            "total_amount": e.total_amount,
            "payment_method": e.payment_method,
            "is_recurring": e.is_recurring,
            "recurring_frequency": e.recurring_frequency,
            "next_due_date": e.next_due_date,
            "status": e.status,
            "attachment_url": e.attachment_url,
            "notes": e.notes,
            "journal_entry_id": e.journal_entry_id,
        }
        for e, cname, dname in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreateRequest,
    ctx: AuthContext = Depends(require_permission("expenses", "create")),
    db: Session = Depends(get_db),
):
    exp = create_expense_entry(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": exp.id,
        "expense_number": exp.expense_number,
        "total_amount": exp.total_amount,
        "status": exp.status,
        "next_due_date": exp.next_due_date,
    }


@router.put("/{expense_id}")
def update_expense(
    expense_id: int,
    payload: ExpenseUpdateRequest,
    ctx: AuthContext = Depends(require_permission("expenses", "edit")),
    db: Session = Depends(get_db),
):
    exp = update_expense_entry(db, company_id=ctx.company_id, expense_id=expense_id, payload=payload)
    return {"id": exp.id, "total_amount": exp.total_amount, "status": exp.status}


@router.post("/{expense_id}/approve")
def approve_expense(
    expense_id: int,
    payload: ExpenseApprovalRequest,
    ctx: AuthContext = Depends(require_permission("expenses", "approve")),
    db: Session = Depends(get_db),
):
    exp = approve_or_reject_expense(
        db, company_id=ctx.company_id, user_id=ctx.user.id, expense_id=expense_id, approve=payload.approve
    )
    return {"id": exp.id, "expense_number": exp.expense_number, "status": exp.status}


@router.post("/{expense_id}/pay")
def pay_expense(
    expense_id: int,
    payload: ExpensePayRequest,
    ctx: AuthContext = Depends(require_permission("expenses", "approve")),
    db: Session = Depends(get_db),
):
    exp = mark_expense_paid(db, company_id=ctx.company_id, user_id=ctx.user.id, expense_id=expense_id, payload=payload)
    return {"id": exp.id, "status": exp.status, "journal_entry_id": exp.journal_entry_id}


@router.post("/{expense_id}/attachment")
async def upload_expense_attachment(
    expense_id: int,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission("expenses", "edit")),
    db: Session = Depends(get_db),
):
    exp = db.scalar(
        select(Expense).where(
            Expense.id == expense_id, Expense.company_id == ctx.company_id, Expense.deleted_at.is_(None)
        )
    )
    if not exp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    filename = await save_validated_document(file, "expenses")
    exp.attachment_url = f"{settings.API_V1_PREFIX}/expenses/attachments/{filename}"
    db.commit()
    return {"success": True, "attachment_url": exp.attachment_url}


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: int,
    ctx: AuthContext = Depends(require_permission("expenses", "delete")),
    db: Session = Depends(get_db),
):
    exp = db.scalar(
        select(Expense).where(
            Expense.id == expense_id, Expense.company_id == ctx.company_id, Expense.deleted_at.is_(None)
        )
    )
    if not exp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    if exp.status == "PAID":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete paid expense")
    exp.deleted_at = utcnow_naive()
    db.commit()
    return {"success": True}
