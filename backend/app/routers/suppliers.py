from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
from app.models.parties import Supplier
from app.models.purchases import PurchaseInvoice
from app.models.sales import DebitNote, Payment
from app.schemas.masters import (
    PartyLedgerEntry,
    SupplierCreateRequest,
    SupplierResponse,
    SupplierUpdateRequest,
)
from app.services.audit_service import record_audit_log
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


def _next_supplier_code(db: Session, company_id: int) -> str:
    count = db.scalar(select(func.count(Supplier.id)).where(Supplier.company_id == company_id)) or 0
    return f"SUPP-{count + 1:04d}"


@router.get("")
def list_suppliers(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    state: Optional[str] = Query(default=None),
    sort_by: str = Query(default="id"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("suppliers", "view")),
    db: Session = Depends(get_db),
):
    stmt = select(Supplier).where(
        Supplier.company_id == ctx.company_id, Supplier.deleted_at.is_(None)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Supplier.name.ilike(like),
                Supplier.supplier_code.ilike(like),
                Supplier.email.ilike(like),
                Supplier.mobile.ilike(like),
                Supplier.gst_number.ilike(like),
                Supplier.city.ilike(like),
                Supplier.state.ilike(like),
            )
        )
    if status_filter:
        stmt = stmt.where(Supplier.status == status_filter)
    if state:
        stmt = stmt.where(Supplier.state == state)

    sort_col = {
        "name": Supplier.name,
        "supplier_code": Supplier.supplier_code,
        "current_balance": Supplier.current_balance,
        "created_at": Supplier.created_at,
    }.get(sort_by, Supplier.id)
    stmt = stmt.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all())
    return {
        "items": [SupplierResponse.model_validate(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/export")
def export_suppliers_excel(
    ctx: AuthContext = Depends(require_permission("suppliers", "export")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(Supplier)
            .where(Supplier.company_id == ctx.company_id, Supplier.deleted_at.is_(None))
            .order_by(Supplier.name.asc())
        ).all()
    )
    return build_excel_response(
        filename="suppliers.xlsx",
        sheet_title="Suppliers",
        headers=[
            "Code",
            "Supplier Name",
            "Contact Person",
            "Mobile",
            "Email",
            "GSTIN",
            "City",
            "State",
            "Payment Terms",
            "Payable Balance",
            "Status",
        ],
        rows=[
            [
                s.supplier_code,
                s.name,
                s.contact_person or "",
                s.mobile or "",
                s.email or "",
                s.gst_number or "",
                s.city or "",
                s.state or "",
                s.payment_terms,
                s.current_balance,
                s.status,
            ]
            for s in rows
        ],
    )


@router.get("/reports/purchases")
def supplier_purchases_report(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("suppliers", "view")),
    db: Session = Depends(get_db),
):
    join_conds = [
        PurchaseInvoice.supplier_id == Supplier.id,
        PurchaseInvoice.deleted_at.is_(None),
        PurchaseInvoice.status == "POSTED",
    ]
    if start_date:
        join_conds.append(PurchaseInvoice.bill_date >= start_date)
    if end_date:
        join_conds.append(PurchaseInvoice.bill_date <= end_date)

    stmt = (
        select(
            Supplier.id,
            Supplier.supplier_code,
            Supplier.name,
            func.count(PurchaseInvoice.id).label("bill_count"),
            func.coalesce(func.sum(PurchaseInvoice.grand_total), 0).label("total_purchases"),
            func.coalesce(func.sum(PurchaseInvoice.paid_amount), 0).label("total_paid"),
            func.coalesce(func.sum(PurchaseInvoice.balance_due), 0).label("outstanding_payables"),
        )
        .outerjoin(PurchaseInvoice, and_(*join_conds))
        .where(Supplier.company_id == ctx.company_id, Supplier.deleted_at.is_(None))
        .group_by(Supplier.id, Supplier.supplier_code, Supplier.name)
        .order_by(func.coalesce(func.sum(PurchaseInvoice.grand_total), 0).desc())
    )
    rows = db.execute(stmt).all()
    return [
        {
            "supplier_id": r.id,
            "supplier_code": r.supplier_code,
            "supplier_name": r.name,
            "bill_count": int(r.bill_count),
            "total_purchases": str(Decimal(str(r.total_purchases)).quantize(Decimal("0.01"))),
            "total_paid": str(Decimal(str(r.total_paid)).quantize(Decimal("0.01"))),
            "outstanding_payables": str(
                Decimal(str(r.outstanding_payables)).quantize(Decimal("0.01"))
            ),
        }
        for r in rows
    ]


@router.post("", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreateRequest,
    ctx: AuthContext = Depends(require_permission("suppliers", "create")),
    db: Session = Depends(get_db),
):
    code = (payload.supplier_code or _next_supplier_code(db, ctx.company_id)).strip().upper()
    dup = db.scalar(
        select(Supplier).where(Supplier.company_id == ctx.company_id, Supplier.supplier_code == code)
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier code already exists")

    supplier = Supplier(
        company_id=ctx.company_id,
        supplier_code=code,
        name=payload.name.strip(),
        contact_person=payload.contact_person,
        mobile=payload.mobile,
        email=str(payload.email) if payload.email else None,
        gst_number=payload.gst_number,
        pan_number=payload.pan_number,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        state_code=payload.state_code,
        country=payload.country,
        postal_code=payload.postal_code,
        opening_balance=payload.opening_balance,
        current_balance=payload.opening_balance,
        payment_terms=payload.payment_terms,
        payment_terms_days=payload.payment_terms_days,
        status=payload.status,
        created_by=ctx.user.id,
    )
    db.add(supplier)
    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="suppliers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=supplier.id,
        new_values={"code": supplier.supplier_code, "name": supplier.name},
    )
    db.commit()
    db.refresh(supplier)
    return supplier


@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(
    supplier_id: int,
    ctx: AuthContext = Depends(require_permission("suppliers", "view")),
    db: Session = Depends(get_db),
):
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.company_id == ctx.company_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    return supplier


@router.put("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdateRequest,
    ctx: AuthContext = Depends(require_permission("suppliers", "edit")),
    db: Session = Depends(get_db),
):
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.company_id == ctx.company_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")

    data = payload.model_dump(exclude={"supplier_code", "opening_balance"})
    for field, val in data.items():
        if field == "email" and val is not None:
            val = str(val)
        setattr(supplier, field, val)

    record_audit_log(
        db,
        action="UPDATE",
        module="suppliers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=supplier.id,
        new_values={"name": supplier.name, "status": supplier.status},
    )
    db.commit()
    db.refresh(supplier)
    return supplier


@router.delete("/{supplier_id}")
def delete_supplier(
    supplier_id: int,
    ctx: AuthContext = Depends(require_permission("suppliers", "delete")),
    db: Session = Depends(get_db),
):
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.company_id == ctx.company_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")

    has_bills = db.scalar(
        select(func.count(PurchaseInvoice.id)).where(
            PurchaseInvoice.supplier_id == supplier.id,
            PurchaseInvoice.company_id == ctx.company_id,
            PurchaseInvoice.deleted_at.is_(None),
        )
    ) or 0
    if has_bills > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete supplier with purchase bills. Mark as INACTIVE instead.",
        )

    supplier.deleted_at = utcnow_naive()
    supplier.status = "INACTIVE"
    record_audit_log(
        db,
        action="DELETE",
        module="suppliers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=supplier.id,
    )
    db.commit()
    return {"success": True}


@router.get("/{supplier_id}/ledger")
def get_supplier_ledger(
    supplier_id: int,
    ctx: AuthContext = Depends(require_permission("suppliers", "view")),
    db: Session = Depends(get_db),
):
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.company_id == ctx.company_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")

    raw_events: list[tuple[date, int, str, str, str, Decimal, Decimal]] = []
    bills = db.scalars(
        select(PurchaseInvoice).where(
            PurchaseInvoice.company_id == ctx.company_id,
            PurchaseInvoice.supplier_id == supplier.id,
            PurchaseInvoice.deleted_at.is_(None),
            PurchaseInvoice.status == "POSTED",
        )
    ).all()
    for bill in bills:
        raw_events.append(
            (bill.bill_date, 1, "Purchase Bill", bill.bill_number, "Supplier purchase bill", Decimal("0.00"), bill.grand_total)
        )

    payments = db.scalars(
        select(Payment).where(
            Payment.company_id == ctx.company_id,
            Payment.supplier_id == supplier.id,
            Payment.status == "POSTED",
        )
    ).all()
    for pay in payments:
        raw_events.append(
            (pay.payment_date, 2, "Payment", pay.payment_number, f"Payment ({pay.payment_method})", pay.amount, Decimal("0.00"))
        )

    notes = db.scalars(
        select(DebitNote).where(
            DebitNote.company_id == ctx.company_id,
            DebitNote.supplier_id == supplier.id,
            DebitNote.status == "POSTED",
        )
    ).all()
    for dn in notes:
        raw_events.append(
            (dn.note_date, 3, "Debit Note", dn.note_number, dn.reason or "Debit note", dn.amount, Decimal("0.00"))
        )

    raw_events.sort(key=lambda x: (x[0], x[1]))

    running = supplier.opening_balance
    ledger: list[PartyLedgerEntry] = [
        PartyLedgerEntry(
            entry_date=None,
            voucher_type="Opening",
            reference="OPENING",
            description="Opening payable balance",
            debit=Decimal("0.00"),
            credit=supplier.opening_balance if supplier.opening_balance >= 0 else Decimal("0.00"),
            running_balance=running,
        )
    ]

    for dt, _, vtype, ref, desc, dr, cr in raw_events:
        running = (running + cr - dr).quantize(Decimal("0.01"))
        ledger.append(
            PartyLedgerEntry(
                entry_date=dt,
                voucher_type=vtype,
                reference=ref,
                description=desc,
                debit=dr,
                credit=cr,
                running_balance=running,
            )
        )

    return {
        "supplier": SupplierResponse.model_validate(supplier),
        "closing_balance": running,
        "entries": ledger,
    }
