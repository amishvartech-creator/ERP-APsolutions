from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.parties import Customer, Supplier
from app.models.sales import (
    CreditNote,
    DebitNote,
    DeliveryChallan,
    Invoice,
    Payment,
    SalesOrder,
    SalesQuotation,
    SalesReturn,
)
from app.schemas.trade import (
    CustomerPaymentCreateRequest,
    DeliveryChallanCreateRequest,
    NoteCreateRequest,
    SalesInvoiceCreateRequest,
    SalesOrderCreateRequest,
    SalesQuotationCreateRequest,
    SalesReturnCreateRequest,
)
from app.services.sales_service import (
    build_invoice_pdf_bytes,
    confirm_sales_order,
    create_delivery_challan,
    create_sales_invoice,
    create_sales_order,
    create_sales_quotation,
    create_sales_return,
    create_standalone_credit_note,
    create_standalone_debit_note,
    record_customer_payment,
    send_invoice_email,
)

router = APIRouter(prefix="/sales", tags=["Sales & Billing"])


@router.get("/quotations")
def list_quotations(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(SalesQuotation, Customer.name)
        .join(Customer, Customer.id == SalesQuotation.customer_id)
        .where(SalesQuotation.company_id == ctx.company_id, SalesQuotation.deleted_at.is_(None))
        .order_by(SalesQuotation.id.desc())
    ).all()
    return [
        {
            "id": q.id,
            "quotation_number": q.quotation_number,
            "quotation_date": q.quotation_date,
            "valid_until": q.valid_until,
            "customer_id": q.customer_id,
            "customer_name": cname,
            "status": q.status,
            "total_amount": q.total_amount,
        }
        for q, cname in rows
    ]


@router.post("/quotations", status_code=status.HTTP_201_CREATED)
def create_quotation(
    payload: SalesQuotationCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    sq = create_sales_quotation(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": sq.id, "quotation_number": sq.quotation_number, "total_amount": sq.total_amount}


@router.get("/orders")
def list_sales_orders(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(SalesOrder, Customer.name)
        .join(Customer, Customer.id == SalesOrder.customer_id)
        .where(SalesOrder.company_id == ctx.company_id, SalesOrder.deleted_at.is_(None))
        .order_by(SalesOrder.id.desc())
    ).all()
    return [
        {
            "id": so.id,
            "so_number": so.so_number,
            "order_date": so.order_date,
            "customer_id": so.customer_id,
            "customer_name": cname,
            "warehouse_id": so.warehouse_id,
            "status": so.status,
            "total_amount": so.total_amount,
            "items": [
                {
                    "id": it.id,
                    "product_id": it.product_id,
                    "quantity": it.quantity,
                    "delivered_quantity": it.delivered_quantity,
                    "unit_price": it.unit_price,
                    "gst_rate": it.gst_rate,
                }
                for it in so.items
            ],
        }
        for so, cname in rows
    ]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    payload: SalesOrderCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    so = create_sales_order(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": so.id,
        "so_number": so.so_number,
        "status": so.status,
        "total_amount": so.total_amount,
        "items": [{"id": i.id, "product_id": i.product_id, "quantity": i.quantity} for i in so.items],
    }


@router.post("/orders/{so_id}/confirm")
def confirm_order(
    so_id: int,
    ctx: AuthContext = Depends(require_permission("sales", "edit")),
    db: Session = Depends(get_db),
):
    so = confirm_sales_order(db, company_id=ctx.company_id, user_id=ctx.user.id, so_id=so_id)
    return {"id": so.id, "so_number": so.so_number, "status": so.status}


@router.get("/challans")
def list_challans(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(DeliveryChallan, Customer.name, SalesOrder.so_number)
        .join(Customer, Customer.id == DeliveryChallan.customer_id)
        .join(SalesOrder, SalesOrder.id == DeliveryChallan.sales_order_id)
        .where(DeliveryChallan.company_id == ctx.company_id)
        .order_by(DeliveryChallan.id.desc())
    ).all()
    return [
        {
            "id": dc.id,
            "challan_number": dc.challan_number,
            "challan_date": dc.challan_date,
            "so_number": so_num,
            "customer_name": cname,
            "status": dc.status,
        }
        for dc, cname, so_num in rows
    ]


@router.post("/challans", status_code=status.HTTP_201_CREATED)
def create_challan(
    payload: DeliveryChallanCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    dc = create_delivery_challan(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": dc.id, "challan_number": dc.challan_number, "status": dc.status}


@router.get("/invoices")
def list_invoices(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Invoice, Customer.name)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(Invoice.company_id == ctx.company_id, Invoice.deleted_at.is_(None))
        .order_by(Invoice.id.desc())
    ).all()
    return [
        {
            "id": inv.id,
            "invoice_number": inv.invoice_number,
            "invoice_date": inv.invoice_date,
            "due_date": inv.due_date,
            "customer_id": inv.customer_id,
            "customer_name": cname,
            "supply_type": inv.supply_type,
            "subtotal": inv.subtotal,
            "cgst_amount": inv.cgst_amount,
            "sgst_amount": inv.sgst_amount,
            "igst_amount": inv.igst_amount,
            "grand_total": inv.grand_total,
            "paid_amount": inv.paid_amount,
            "balance_due": inv.balance_due,
            "payment_method": inv.payment_method,
            "payment_status": inv.payment_status,
            "journal_entry_id": inv.journal_entry_id,
        }
        for inv, cname in rows
    ]


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: SalesInvoiceCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    inv = create_sales_invoice(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "supply_type": inv.supply_type,
        "subtotal": inv.subtotal,
        "cgst_amount": inv.cgst_amount,
        "sgst_amount": inv.sgst_amount,
        "igst_amount": inv.igst_amount,
        "grand_total": inv.grand_total,
        "balance_due": inv.balance_due,
        "payment_status": inv.payment_status,
        "journal_entry_id": inv.journal_entry_id,
    }


@router.get("/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: int,
    ctx: AuthContext = Depends(require_permission("sales", "print")),
    db: Session = Depends(get_db),
):
    inv, _, pdf_bytes = build_invoice_pdf_bytes(db, company_id=ctx.company_id, invoice_id=invoice_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{inv.invoice_number}.pdf"'},
    )


@router.post("/invoices/{invoice_id}/email")
def email_invoice(
    invoice_id: int,
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    return send_invoice_email(db, company_id=ctx.company_id, user_id=ctx.user.id, invoice_id=invoice_id)


@router.get("/returns")
def list_sales_returns(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(SalesReturn, Customer.name)
        .join(Customer, Customer.id == SalesReturn.customer_id)
        .where(SalesReturn.company_id == ctx.company_id)
        .order_by(SalesReturn.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "return_number": r.return_number,
            "return_date": r.return_date,
            "customer_name": cname,
            "total_amount": r.total_amount,
            "reason": r.reason,
            "status": r.status,
        }
        for r, cname in rows
    ]


@router.post("/returns", status_code=status.HTTP_201_CREATED)
def create_return(
    payload: SalesReturnCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    sr = create_sales_return(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": sr.id, "return_number": sr.return_number, "total_amount": sr.total_amount}


@router.get("/payments")
def list_customer_payments(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Payment, Customer.name)
        .join(Customer, Customer.id == Payment.customer_id)
        .where(Payment.company_id == ctx.company_id, Payment.party_type == "CUSTOMER")
        .order_by(Payment.id.desc())
    ).all()
    return [
        {
            "id": p.id,
            "payment_number": p.payment_number,
            "payment_date": p.payment_date,
            "customer_name": cname,
            "payment_method": p.payment_method,
            "reference_number": p.reference_number,
            "amount": p.amount,
            "status": p.status,
        }
        for p, cname in rows
    ]


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def create_receipt(
    payload: CustomerPaymentCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    pay = record_customer_payment(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": pay.id, "payment_number": pay.payment_number, "amount": pay.amount}


@router.get("/credit-notes")
def list_credit_notes(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(CreditNote, Customer.name)
        .join(Customer, Customer.id == CreditNote.customer_id)
        .where(CreditNote.company_id == ctx.company_id)
        .order_by(CreditNote.id.desc())
    ).all()
    return [
        {"id": c.id, "note_number": c.note_number, "note_date": c.note_date, "party_name": cname, "amount": c.amount, "reason": c.reason}
        for c, cname in rows
    ]


@router.post("/credit-notes", status_code=status.HTTP_201_CREATED)
def create_credit_note(
    payload: NoteCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    cn = create_standalone_credit_note(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": cn.id, "note_number": cn.note_number, "amount": cn.amount}


@router.get("/debit-notes")
def list_debit_notes(
    ctx: AuthContext = Depends(require_permission("sales", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(DebitNote, Supplier.name)
        .join(Supplier, Supplier.id == DebitNote.supplier_id)
        .where(DebitNote.company_id == ctx.company_id)
        .order_by(DebitNote.id.desc())
    ).all()
    return [
        {"id": d.id, "note_number": d.note_number, "note_date": d.note_date, "party_name": sname, "amount": d.amount, "reason": d.reason}
        for d, sname in rows
    ]


@router.post("/debit-notes", status_code=status.HTTP_201_CREATED)
def create_debit_note(
    payload: NoteCreateRequest,
    ctx: AuthContext = Depends(require_permission("sales", "create")),
    db: Session = Depends(get_db),
):
    dn = create_standalone_debit_note(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": dn.id, "note_number": dn.note_number, "amount": dn.amount}
