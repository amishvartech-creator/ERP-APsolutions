from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
from app.models.parties import Customer
from app.models.sales import CreditNote, Invoice, Payment
from app.schemas.masters import (
    CustomerCreateRequest,
    CustomerResponse,
    CustomerUpdateRequest,
    PartyLedgerEntry,
)
from app.services.audit_service import record_audit_log
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/customers", tags=["Customers"])


def _next_customer_code(db: Session, company_id: int) -> str:
    count = db.scalar(select(func.count(Customer.id)).where(Customer.company_id == company_id)) or 0
    return f"CUST-{count + 1:04d}"


@router.get("")
def list_customers(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    state: Optional[str] = Query(default=None),
    sort_by: str = Query(default="id"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("customers", "view")),
    db: Session = Depends(get_db),
):
    stmt = select(Customer).where(
        Customer.company_id == ctx.company_id, Customer.deleted_at.is_(None)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.name.ilike(like),
                Customer.customer_code.ilike(like),
                Customer.email.ilike(like),
                Customer.mobile.ilike(like),
                Customer.gst_number.ilike(like),
                Customer.city.ilike(like),
                Customer.state.ilike(like),
            )
        )
    if status_filter:
        stmt = stmt.where(Customer.status == status_filter)
    if state:
        stmt = stmt.where(Customer.state == state)

    sort_col = {
        "name": Customer.name,
        "customer_code": Customer.customer_code,
        "current_balance": Customer.current_balance,
        "created_at": Customer.created_at,
    }.get(sort_by, Customer.id)
    stmt = stmt.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all())
    return {
        "items": [CustomerResponse.model_validate(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/export")
def export_customers_excel(
    ctx: AuthContext = Depends(require_permission("customers", "export")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(Customer)
            .where(Customer.company_id == ctx.company_id, Customer.deleted_at.is_(None))
            .order_by(Customer.name.asc())
        ).all()
    )
    return build_excel_response(
        filename="customers.xlsx",
        sheet_title="Customers",
        headers=[
            "Code",
            "Customer Name",
            "Contact Person",
            "Mobile",
            "Email",
            "GSTIN",
            "City",
            "State",
            "Credit Limit",
            "Current Balance",
            "Status",
        ],
        rows=[
            [
                c.customer_code,
                c.name,
                c.contact_person or "",
                c.mobile or "",
                c.email or "",
                c.gst_number or "",
                c.city or "",
                c.state or "",
                c.credit_limit,
                c.current_balance,
                c.status,
            ]
            for c in rows
        ],
    )


@router.get("/reports/sales")
def customer_sales_report(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("customers", "view")),
    db: Session = Depends(get_db),
):
    join_conds = [
        Invoice.customer_id == Customer.id,
        Invoice.deleted_at.is_(None),
        Invoice.status == "POSTED",
    ]
    if start_date:
        join_conds.append(Invoice.invoice_date >= start_date)
    if end_date:
        join_conds.append(Invoice.invoice_date <= end_date)

    stmt = (
        select(
            Customer.id,
            Customer.customer_code,
            Customer.name,
            func.count(Invoice.id).label("invoice_count"),
            func.coalesce(func.sum(Invoice.grand_total), 0).label("total_sales"),
            func.coalesce(func.sum(Invoice.paid_amount), 0).label("total_paid"),
            func.coalesce(func.sum(Invoice.balance_due), 0).label("outstanding_due"),
        )
        .outerjoin(Invoice, and_(*join_conds))
        .where(Customer.company_id == ctx.company_id, Customer.deleted_at.is_(None))
        .group_by(Customer.id, Customer.customer_code, Customer.name)
        .order_by(func.coalesce(func.sum(Invoice.grand_total), 0).desc())
    )
    rows = db.execute(stmt).all()
    return [
        {
            "customer_id": r.id,
            "customer_code": r.customer_code,
            "customer_name": r.name,
            "invoice_count": int(r.invoice_count),
            "total_sales": str(Decimal(str(r.total_sales)).quantize(Decimal("0.01"))),
            "total_paid": str(Decimal(str(r.total_paid)).quantize(Decimal("0.01"))),
            "outstanding_due": str(Decimal(str(r.outstanding_due)).quantize(Decimal("0.01"))),
        }
        for r in rows
    ]


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreateRequest,
    ctx: AuthContext = Depends(require_permission("customers", "create")),
    db: Session = Depends(get_db),
):
    code = (payload.customer_code or _next_customer_code(db, ctx.company_id)).strip().upper()
    dup = db.scalar(
        select(Customer).where(Customer.company_id == ctx.company_id, Customer.customer_code == code)
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Customer code already exists")

    customer = Customer(
        company_id=ctx.company_id,
        customer_code=code,
        name=payload.name.strip(),
        contact_person=payload.contact_person,
        mobile=payload.mobile,
        email=str(payload.email) if payload.email else None,
        gst_number=payload.gst_number,
        pan_number=payload.pan_number,
        billing_address=payload.billing_address,
        shipping_address=payload.shipping_address,
        city=payload.city,
        state=payload.state,
        state_code=payload.state_code,
        country=payload.country,
        postal_code=payload.postal_code,
        credit_limit=payload.credit_limit,
        opening_balance=payload.opening_balance,
        current_balance=payload.opening_balance,
        status=payload.status,
        created_by=ctx.user.id,
    )
    db.add(customer)
    db.flush()
    record_audit_log(
        db,
        action="CREATE",
        module="customers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=customer.id,
        new_values={"code": customer.customer_code, "name": customer.name},
    )
    db.commit()
    db.refresh(customer)
    return customer


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    ctx: AuthContext = Depends(require_permission("customers", "view")),
    db: Session = Depends(get_db),
):
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.company_id == ctx.company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return customer


@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int,
    payload: CustomerUpdateRequest,
    ctx: AuthContext = Depends(require_permission("customers", "edit")),
    db: Session = Depends(get_db),
):
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.company_id == ctx.company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    data = payload.model_dump(exclude={"customer_code", "opening_balance"})
    for field, val in data.items():
        if field == "email" and val is not None:
            val = str(val)
        setattr(customer, field, val)

    record_audit_log(
        db,
        action="UPDATE",
        module="customers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=customer.id,
        new_values={"name": customer.name, "status": customer.status},
    )
    db.commit()
    db.refresh(customer)
    return customer


@router.delete("/{customer_id}")
def delete_customer(
    customer_id: int,
    ctx: AuthContext = Depends(require_permission("customers", "delete")),
    db: Session = Depends(get_db),
):
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.company_id == ctx.company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    has_invoices = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.customer_id == customer.id,
            Invoice.company_id == ctx.company_id,
            Invoice.deleted_at.is_(None),
        )
    ) or 0
    if has_invoices > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete customer with existing invoices. Mark as INACTIVE instead.",
        )

    customer.deleted_at = utcnow_naive()
    customer.status = "INACTIVE"
    record_audit_log(
        db,
        action="DELETE",
        module="customers",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=customer.id,
    )
    db.commit()
    return {"success": True}


@router.get("/{customer_id}/ledger")
def get_customer_ledger(
    customer_id: int,
    ctx: AuthContext = Depends(require_permission("customers", "view")),
    db: Session = Depends(get_db),
):
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.company_id == ctx.company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    raw_events: list[tuple[date, int, str, str, str, Decimal, Decimal]] = []
    invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company_id,
            Invoice.customer_id == customer.id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "POSTED",
        )
    ).all()
    for inv in invoices:
        raw_events.append(
            (inv.invoice_date, 1, "Sales Invoice", inv.invoice_number, "Sales invoice billed", inv.grand_total, Decimal("0.00"))
        )

    payments = db.scalars(
        select(Payment).where(
            Payment.company_id == ctx.company_id,
            Payment.customer_id == customer.id,
            Payment.status == "POSTED",
        )
    ).all()
    for pay in payments:
        raw_events.append(
            (pay.payment_date, 2, "Receipt", pay.payment_number, f"Payment ({pay.payment_method})", Decimal("0.00"), pay.amount)
        )

    notes = db.scalars(
        select(CreditNote).where(
            CreditNote.company_id == ctx.company_id,
            CreditNote.customer_id == customer.id,
            CreditNote.status == "POSTED",
        )
    ).all()
    for cn in notes:
        raw_events.append(
            (cn.note_date, 3, "Credit Note", cn.note_number, cn.reason or "Credit note", Decimal("0.00"), cn.amount)
        )

    raw_events.sort(key=lambda x: (x[0], x[1]))

    running = customer.opening_balance
    ledger: list[PartyLedgerEntry] = [
        PartyLedgerEntry(
            entry_date=None,
            voucher_type="Opening",
            reference="OPENING",
            description="Opening balance",
            debit=customer.opening_balance if customer.opening_balance >= 0 else Decimal("0.00"),
            credit=abs(customer.opening_balance) if customer.opening_balance < 0 else Decimal("0.00"),
            running_balance=running,
        )
    ]

    for dt, _, vtype, ref, desc, dr, cr in raw_events:
        running = (running + dr - cr).quantize(Decimal("0.01"))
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
        "customer": CustomerResponse.model_validate(customer),
        "closing_balance": running,
        "entries": ledger,
    }
