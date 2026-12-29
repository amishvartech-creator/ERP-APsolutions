from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.parties import Supplier
from app.models.purchases import (
    GoodsReceipt,
    PurchaseInvoice,
    PurchaseOrder,
    PurchaseRequisition,
    PurchaseReturn,
)
from app.models.sales import Payment
from app.schemas.trade import (
    GrnCreateRequest,
    PurchaseInvoiceCreateRequest,
    PurchaseOrderCreateRequest,
    PurchaseRequisitionCreateRequest,
    PurchaseReturnCreateRequest,
    SupplierPaymentCreateRequest,
)
from app.services.purchase_service import (
    approve_purchase_order,
    approve_purchase_requisition,
    create_goods_receipt,
    create_purchase_invoice,
    create_purchase_order,
    create_purchase_requisition,
    create_purchase_return,
    record_supplier_payment,
)

router = APIRouter(prefix="/purchases", tags=["Purchases"])


@router.get("/requisitions")
def list_requisitions(
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PurchaseRequisition)
        .where(PurchaseRequisition.company_id == ctx.company_id, PurchaseRequisition.deleted_at.is_(None))
        .order_by(PurchaseRequisition.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "requisition_number": r.requisition_number,
            "requisition_date": r.requisition_date,
            "required_by_date": r.required_by_date,
            "status": r.status,
            "notes": r.notes,
            "items": [
                {"id": i.id, "product_id": i.product_id, "quantity": i.quantity, "estimated_price": i.estimated_price}
                for i in r.items
            ],
        }
        for r in rows
    ]


@router.post("/requisitions", status_code=status.HTTP_201_CREATED)
def create_requisition(
    payload: PurchaseRequisitionCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    pr = create_purchase_requisition(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": pr.id, "requisition_number": pr.requisition_number, "status": pr.status}


@router.post("/requisitions/{req_id}/approve")
def approve_requisition(
    req_id: int,
    ctx: AuthContext = Depends(require_permission("purchases", "approve")),
    db: Session = Depends(get_db),
):
    pr = approve_purchase_requisition(db, company_id=ctx.company_id, user_id=ctx.user.id, req_id=req_id)
    return {"id": pr.id, "status": pr.status}


@router.get("/orders")
def list_purchase_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(PurchaseOrder, Supplier.name)
        .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
        .where(PurchaseOrder.company_id == ctx.company_id, PurchaseOrder.deleted_at.is_(None))
    )
    if status_filter:
        stmt = stmt.where(PurchaseOrder.status == status_filter)
    rows = db.execute(stmt.order_by(PurchaseOrder.id.desc())).all()
    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "po_date": po.po_date,
            "expected_date": po.expected_date,
            "supplier_id": po.supplier_id,
            "supplier_name": sname,
            "warehouse_id": po.warehouse_id,
            "supply_type": po.supply_type,
            "status": po.status,
            "subtotal": po.subtotal,
            "total_amount": po.total_amount,
            "items": [
                {
                    "id": it.id,
                    "product_id": it.product_id,
                    "quantity": it.quantity,
                    "received_quantity": it.received_quantity,
                    "unit_price": it.unit_price,
                    "gst_rate": it.gst_rate,
                    "line_total": it.line_total,
                }
                for it in po.items
            ],
        }
        for po, sname in rows
    ]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    payload: PurchaseOrderCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    po = create_purchase_order(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": po.id,
        "po_number": po.po_number,
        "status": po.status,
        "total_amount": po.total_amount,
        "items": [{"id": i.id, "product_id": i.product_id, "quantity": i.quantity} for i in po.items],
    }


@router.post("/orders/{po_id}/approve")
def approve_order(
    po_id: int,
    ctx: AuthContext = Depends(require_permission("purchases", "approve")),
    db: Session = Depends(get_db),
):
    po = approve_purchase_order(db, company_id=ctx.company_id, user_id=ctx.user.id, po_id=po_id)
    return {"id": po.id, "po_number": po.po_number, "status": po.status}


@router.get("/grns")
def list_grns(
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(GoodsReceipt, Supplier.name, PurchaseOrder.po_number)
        .join(Supplier, Supplier.id == GoodsReceipt.supplier_id)
        .join(PurchaseOrder, PurchaseOrder.id == GoodsReceipt.purchase_order_id)
        .where(GoodsReceipt.company_id == ctx.company_id)
        .order_by(GoodsReceipt.id.desc())
    ).all()
    return [
        {
            "id": g.id,
            "grn_number": g.grn_number,
            "receipt_date": g.receipt_date,
            "po_number": po_num,
            "supplier_id": g.supplier_id,
            "supplier_name": sname,
            "warehouse_id": g.warehouse_id,
            "status": g.status,
            "journal_entry_id": g.journal_entry_id,
        }
        for g, sname, po_num in rows
    ]


@router.post("/grns", status_code=status.HTTP_201_CREATED)
def create_grn(
    payload: GrnCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    grn = create_goods_receipt(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": grn.id, "grn_number": grn.grn_number, "status": grn.status, "journal_entry_id": grn.journal_entry_id}


@router.get("/invoices")
def list_purchase_invoices(
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(PurchaseInvoice, Supplier.name)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(PurchaseInvoice.company_id == ctx.company_id, PurchaseInvoice.deleted_at.is_(None))
        .order_by(PurchaseInvoice.id.desc())
    ).all()
    return [
        {
            "id": b.id,
            "bill_number": b.bill_number,
            "bill_date": b.bill_date,
            "due_date": b.due_date,
            "supplier_id": b.supplier_id,
            "supplier_name": sname,
            "subtotal": b.subtotal,
            "cgst_amount": b.cgst_amount,
            "sgst_amount": b.sgst_amount,
            "igst_amount": b.igst_amount,
            "grand_total": b.grand_total,
            "paid_amount": b.paid_amount,
            "balance_due": b.balance_due,
            "payment_status": b.payment_status,
            "journal_entry_id": b.journal_entry_id,
        }
        for b, sname in rows
    ]


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_bill(
    payload: PurchaseInvoiceCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    bill = create_purchase_invoice(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": bill.id,
        "bill_number": bill.bill_number,
        "grand_total": bill.grand_total,
        "balance_due": bill.balance_due,
        "payment_status": bill.payment_status,
        "journal_entry_id": bill.journal_entry_id,
    }


@router.get("/returns")
def list_purchase_returns(
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(PurchaseReturn, Supplier.name)
        .join(Supplier, Supplier.id == PurchaseReturn.supplier_id)
        .where(PurchaseReturn.company_id == ctx.company_id)
        .order_by(PurchaseReturn.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "return_number": r.return_number,
            "return_date": r.return_date,
            "supplier_name": sname,
            "total_amount": r.total_amount,
            "reason": r.reason,
            "status": r.status,
        }
        for r, sname in rows
    ]


@router.post("/returns", status_code=status.HTTP_201_CREATED)
def create_return(
    payload: PurchaseReturnCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    pr = create_purchase_return(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {"id": pr.id, "return_number": pr.return_number, "total_amount": pr.total_amount}


@router.get("/payments")
def list_supplier_payments(
    ctx: AuthContext = Depends(require_permission("purchases", "view")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Payment, Supplier.name)
        .join(Supplier, Supplier.id == Payment.supplier_id)
        .where(Payment.company_id == ctx.company_id, Payment.party_type == "SUPPLIER")
        .order_by(Payment.id.desc())
    ).all()
    return [
        {
            "id": p.id,
            "payment_number": p.payment_number,
            "payment_date": p.payment_date,
            "supplier_name": sname,
            "payment_method": p.payment_method,
            "reference_number": p.reference_number,
            "amount": p.amount,
            "status": p.status,
        }
        for p, sname in rows
    ]


@router.post("/payments", status_code=status.HTTP_201_CREATED)
def create_payment(
    payload: SupplierPaymentCreateRequest,
    ctx: AuthContext = Depends(require_permission("purchases", "create")),
    db: Session = Depends(get_db),
):
    pay = record_supplier_payment(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": pay.id,
        "payment_number": pay.payment_number,
        "amount": pay.amount,
        "journal_entry_id": pay.journal_entry_id,
    }
