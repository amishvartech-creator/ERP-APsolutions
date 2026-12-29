from datetime import timedelta
from decimal import Decimal
import smtplib
from email.message import EmailMessage
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Account
from app.models.core import Company, Notification
from app.models.inventory import Product, Warehouse
from app.models.parties import Supplier
from app.models.purchases import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseInvoice,
    PurchaseInvoiceItem,
    PurchaseItem,
    PurchaseOrder,
    PurchaseRequisition,
    PurchaseRequisitionItem,
    PurchaseReturn,
    PurchaseReturnItem,
)
from app.models.sales import DebitNote, Payment
from app.schemas.trade import (
    GrnCreateRequest,
    PurchaseInvoiceCreateRequest,
    PurchaseOrderCreateRequest,
    PurchaseRequisitionCreateRequest,
    PurchaseReturnCreateRequest,
    SupplierPaymentCreateRequest,
)
from app.services.accounting_helper import get_account_by_code, post_balanced_journal_entry
from app.services.audit_service import record_audit_log
from app.services.inventory_service import apply_stock_movement
from app.utils.gst import calculate_gst_line, resolve_supply_type
from app.utils.sequences import next_document_number


def create_purchase_requisition(
    db: Session, *, company_id: int, user_id: int, payload: PurchaseRequisitionCreateRequest
) -> PurchaseRequisition:
    req_num = next_document_number(db, company_id=company_id, doc_type="PURCHASE_REQ", prefix="PR")
    pr = PurchaseRequisition(
        company_id=company_id,
        requisition_number=req_num,
        requisition_date=payload.requisition_date,
        required_by_date=payload.required_by_date,
        department_id=payload.department_id,
        status="PENDING_APPROVAL",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(pr)
    db.flush()
    for item in payload.items:
        db.add(
            PurchaseRequisitionItem(
                requisition_id=pr.id,
                product_id=item.product_id,
                quantity=item.quantity,
                estimated_price=item.estimated_price,
                notes=item.notes,
            )
        )
    db.commit()
    db.refresh(pr)
    return pr


def approve_purchase_requisition(
    db: Session, *, company_id: int, user_id: int, req_id: int, approve: bool = True
) -> PurchaseRequisition:
    pr = db.scalar(
        select(PurchaseRequisition).where(
            PurchaseRequisition.id == req_id,
            PurchaseRequisition.company_id == company_id,
            PurchaseRequisition.deleted_at.is_(None),
        )
    )
    if not pr:
        raise AppException("Purchase requisition not found", status_code=status.HTTP_404_NOT_FOUND)
    pr.status = "APPROVED" if approve else "REJECTED"
    pr.approved_by = user_id
    pr.approved_at = utcnow_naive()
    db.commit()
    db.refresh(pr)
    return pr


def create_purchase_order(
    db: Session, *, company_id: int, user_id: int, payload: PurchaseOrderCreateRequest
) -> PurchaseOrder:
    company = db.scalar(select(Company).where(Company.id == company_id))
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == payload.supplier_id,
            Supplier.company_id == company_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise AppException("Supplier not found", status_code=status.HTTP_404_NOT_FOUND)

    wh = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.warehouse_id,
            Warehouse.company_id == company_id,
            Warehouse.deleted_at.is_(None),
        )
    )
    if not wh:
        raise AppException("Warehouse not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, supplier.state_code)
    po_num = next_document_number(db, company_id=company_id, doc_type="PURCHASE_ORDER", prefix="PO")

    subtotal = Decimal("0.00")
    disc_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")

    po = PurchaseOrder(
        company_id=company_id,
        po_number=po_num,
        po_date=payload.po_date,
        expected_date=payload.expected_date,
        supplier_id=supplier.id,
        warehouse_id=wh.id,
        requisition_id=payload.requisition_id,
        supply_type=supply_type,
        status="PENDING_APPROVAL",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(po)
    db.flush()

    for line in payload.items:
        product = db.scalar(
            select(Product).where(
                Product.id == line.product_id,
                Product.company_id == company_id,
                Product.deleted_at.is_(None),
            )
        )
        if not product:
            raise AppException(f"Product #{line.product_id} not found", status_code=status.HTTP_404_NOT_FOUND)
        gst_rate = line.gst_rate if line.gst_rate is not None else product.gst_rate
        calc = calculate_gst_line(
            quantity=line.quantity,
            unit_price=line.unit_price,
            discount_percent=line.discount_percent,
            gst_rate=gst_rate,
            supply_type=supply_type,
        )
        db.add(
            PurchaseItem(
                purchase_order_id=po.id,
                product_id=product.id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_percent=line.discount_percent,
                discount_amount=calc.discount_amount,
                gst_rate=gst_rate,
                cgst_amount=calc.cgst_amount,
                sgst_amount=calc.sgst_amount,
                igst_amount=calc.igst_amount,
                line_total=calc.line_total,
            )
        )
        subtotal += (calc.taxable_amount + calc.discount_amount)
        disc_total += calc.discount_amount
        cgst_total += calc.cgst_amount
        sgst_total += calc.sgst_amount
        igst_total += calc.igst_amount
        grand_total += calc.line_total

    po.subtotal = subtotal.quantize(Decimal("0.01"))
    po.discount_amount = disc_total.quantize(Decimal("0.01"))
    po.cgst_amount = cgst_total.quantize(Decimal("0.01"))
    po.sgst_amount = sgst_total.quantize(Decimal("0.01"))
    po.igst_amount = igst_total.quantize(Decimal("0.01"))
    po.total_amount = grand_total.quantize(Decimal("0.01"))

    if payload.requisition_id:
        pr = db.scalar(
            select(PurchaseRequisition).where(
                PurchaseRequisition.id == payload.requisition_id,
                PurchaseRequisition.company_id == company_id,
            )
        )
        if pr:
            pr.status = "CONVERTED"

    db.add(
        Notification(
            company_id=company_id,
            category="PURCHASE_ORDER",
            title=f"Purchase Order Pending Approval: {po_num}",
            message=f"PO {po_num} for {supplier.name} totaling {po.total_amount} awaits approval.",
            reference_type="PURCHASE_ORDER",
            reference_id=po.id,
        )
    )
    record_audit_log(
        db,
        action="CREATE",
        module="purchases",
        user_id=user_id,
        company_id=company_id,
        record_id=po.id,
        new_values={"po_number": po_num, "total_amount": str(po.total_amount)},
    )
    db.commit()
    db.refresh(po)
    return po


def approve_purchase_order(db: Session, *, company_id: int, user_id: int, po_id: int) -> PurchaseOrder:
    po = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.id == po_id,
            PurchaseOrder.company_id == company_id,
            PurchaseOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not po:
        raise AppException("Purchase order not found", status_code=status.HTTP_404_NOT_FOUND)
    if po.status not in {"DRAFT", "PENDING_APPROVAL"}:
        raise AppException(f"Cannot approve PO in status {po.status}", status_code=status.HTTP_400_BAD_REQUEST)
    po.status = "APPROVED"
    po.approved_by = user_id
    po.approved_at = utcnow_naive()
    record_audit_log(
        db,
        action="APPROVE",
        module="purchases",
        user_id=user_id,
        company_id=company_id,
        record_id=po.id,
        new_values={"po_number": po.po_number, "status": "APPROVED"},
    )
    db.commit()
    db.refresh(po)
    return po


def create_goods_receipt(
    db: Session, *, company_id: int, user_id: int, payload: GrnCreateRequest
) -> GoodsReceipt:
    po = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.id == payload.purchase_order_id,
            PurchaseOrder.company_id == company_id,
            PurchaseOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not po:
        raise AppException("Purchase order not found", status_code=status.HTTP_404_NOT_FOUND)
    if po.status not in {"APPROVED", "PARTIALLY_RECEIVED"}:
        raise AppException(
            "Purchase order must be APPROVED before receiving goods",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="PO_NOT_APPROVED",
        )

    po_items_by_id = {item.id: item for item in po.items}
    grn_num = next_document_number(db, company_id=company_id, doc_type="GOODS_RECEIPT", prefix="GRN")

    grn = GoodsReceipt(
        company_id=company_id,
        grn_number=grn_num,
        receipt_date=payload.receipt_date,
        purchase_order_id=po.id,
        supplier_id=po.supplier_id,
        warehouse_id=po.warehouse_id,
        status="CONFIRMED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(grn)
    db.flush()

    total_inventory_value = Decimal("0.00")
    for line in payload.items:
        po_item = po_items_by_id.get(line.purchase_item_id)
        if not po_item:
            raise AppException(
                f"Purchase item #{line.purchase_item_id} does not belong to PO {po.po_number}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        remaining = Decimal(str(po_item.quantity)) - Decimal(str(po_item.received_quantity))
        if line.received_quantity > remaining:
            raise AppException(
                f"Received quantity {line.received_quantity} exceeds remaining PO quantity {remaining}",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="OVER_RECEIPT",
            )

        net_unit_cost = (
            Decimal(str(po_item.unit_price)) * (Decimal("1") - Decimal(str(po_item.discount_percent)) / Decimal("100"))
        ).quantize(Decimal("0.01"))

        po_item.received_quantity = (Decimal(str(po_item.received_quantity)) + line.received_quantity).quantize(
            Decimal("0.0001")
        )
        db.add(
            GoodsReceiptItem(
                goods_receipt_id=grn.id,
                purchase_item_id=po_item.id,
                product_id=po_item.product_id,
                batch_number=line.batch_number,
                expiry_date=line.expiry_date,
                received_quantity=line.received_quantity,
                unit_cost=net_unit_cost,
            )
        )

        tx = apply_stock_movement(
            db,
            company_id=company_id,
            product_id=po_item.product_id,
            warehouse_id=po.warehouse_id,
            quantity_change=line.received_quantity,
            transaction_type="PURCHASE_IN",
            unit_cost=net_unit_cost,
            batch_number=line.batch_number,
            expiry_date=line.expiry_date,
            reference_type="GOODS_RECEIPT",
            reference_id=grn.id,
            reference_number=grn_num,
            notes=f"GRN against {po.po_number}",
            created_by=user_id,
        )
        total_inventory_value += tx.total_value

    all_received = all(Decimal(str(i.received_quantity)) >= Decimal(str(i.quantity)) for i in po.items)
    po.status = "RECEIVED" if all_received else "PARTIALLY_RECEIVED"

    if total_inventory_value > 0:
        inv_acc = get_account_by_code(db, company_id, "1200")
        grni_acc = get_account_by_code(db, company_id, "2050")
        je = post_balanced_journal_entry(
            db,
            company_id=company_id,
            entry_date=payload.receipt_date,
            voucher_type="PURCHASE",
            narration=f"Inventory received via {grn_num} (PO {po.po_number})",
            reference_type="GOODS_RECEIPT",
            reference_id=grn.id,
            created_by=user_id,
            lines=[
                {"account_id": inv_acc.id, "debit": total_inventory_value, "credit": Decimal("0.00"), "description": grn_num},
                {"account_id": grni_acc.id, "debit": Decimal("0.00"), "credit": total_inventory_value, "description": grn_num},
            ],
        )
        grn.journal_entry_id = je.id

    record_audit_log(
        db,
        action="CREATE_GRN",
        module="purchases",
        user_id=user_id,
        company_id=company_id,
        record_id=grn.id,
        new_values={"grn_number": grn_num, "po_number": po.po_number, "value": str(total_inventory_value)},
    )
    db.commit()
    db.refresh(grn)
    return grn


def create_purchase_invoice(
    db: Session, *, company_id: int, user_id: int, payload: PurchaseInvoiceCreateRequest
) -> PurchaseInvoice:
    company = db.scalar(select(Company).where(Company.id == company_id))
    supplier = db.scalar(
        select(Supplier)
        .where(
            Supplier.id == payload.supplier_id,
            Supplier.company_id == company_id,
            Supplier.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not supplier:
        raise AppException("Supplier not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, supplier.state_code)
    bill_num = next_document_number(db, company_id=company_id, doc_type="PURCHASE_INVOICE", prefix="BILL")
    due_date = payload.due_date or (payload.bill_date + timedelta(days=supplier.payment_terms_days or 30))

    bill = PurchaseInvoice(
        company_id=company_id,
        bill_number=bill_num,
        supplier_invoice_no=payload.supplier_invoice_no,
        bill_date=payload.bill_date,
        due_date=due_date,
        supplier_id=supplier.id,
        purchase_order_id=payload.purchase_order_id,
        goods_receipt_id=payload.goods_receipt_id,
        warehouse_id=payload.warehouse_id,
        supply_type=supply_type,
        payment_status="UNPAID",
        status="POSTED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(bill)
    db.flush()

    taxable_total = Decimal("0.00")
    disc_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")

    should_receive_stock = payload.receive_stock and payload.goods_receipt_id is None

    for line in payload.items:
        product = db.scalar(
            select(Product).where(
                Product.id == line.product_id,
                Product.company_id == company_id,
                Product.deleted_at.is_(None),
            )
        )
        if not product:
            raise AppException(f"Product #{line.product_id} not found", status_code=status.HTTP_404_NOT_FOUND)
        gst_rate = line.gst_rate if line.gst_rate is not None else product.gst_rate
        calc = calculate_gst_line(
            quantity=line.quantity,
            unit_price=line.unit_price,
            discount_percent=line.discount_percent,
            gst_rate=gst_rate,
            supply_type=supply_type,
        )
        db.add(
            PurchaseInvoiceItem(
                purchase_invoice_id=bill.id,
                product_id=product.id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_amount=calc.discount_amount,
                taxable_amount=calc.taxable_amount,
                gst_rate=gst_rate,
                cgst_amount=calc.cgst_amount,
                sgst_amount=calc.sgst_amount,
                igst_amount=calc.igst_amount,
                line_total=calc.line_total,
            )
        )
        taxable_total += calc.taxable_amount
        disc_total += calc.discount_amount
        cgst_total += calc.cgst_amount
        sgst_total += calc.sgst_amount
        igst_total += calc.igst_amount
        grand_total += calc.line_total

        if should_receive_stock:
            net_unit_cost = (calc.taxable_amount / Decimal(str(line.quantity))).quantize(Decimal("0.01"))
            apply_stock_movement(
                db,
                company_id=company_id,
                product_id=product.id,
                warehouse_id=payload.warehouse_id,
                quantity_change=line.quantity,
                transaction_type="PURCHASE_IN",
                unit_cost=net_unit_cost,
                reference_type="PURCHASE_INVOICE",
                reference_id=bill.id,
                reference_number=bill_num,
                notes=f"Direct purchase bill {bill_num}",
                created_by=user_id,
            )

    bill.subtotal = taxable_total.quantize(Decimal("0.01"))
    bill.discount_amount = disc_total.quantize(Decimal("0.01"))
    bill.cgst_amount = cgst_total.quantize(Decimal("0.01"))
    bill.sgst_amount = sgst_total.quantize(Decimal("0.01"))
    bill.igst_amount = igst_total.quantize(Decimal("0.01"))
    bill.grand_total = grand_total.quantize(Decimal("0.01"))
    bill.balance_due = bill.grand_total

    supplier.current_balance = (Decimal(str(supplier.current_balance)) + bill.grand_total).quantize(Decimal("0.01"))

    debit_acc = get_account_by_code(db, company_id, "2050" if payload.goods_receipt_id else "1200")
    ap_acc = get_account_by_code(db, company_id, "2000")
    lines = [
        {"account_id": debit_acc.id, "debit": bill.subtotal, "credit": Decimal("0.00"), "description": bill_num},
        {"account_id": ap_acc.id, "debit": Decimal("0.00"), "credit": bill.grand_total, "party_type": "SUPPLIER", "party_id": supplier.id, "description": bill_num},
    ]
    if bill.cgst_amount > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1300").id, "debit": bill.cgst_amount, "credit": Decimal("0.00")})
    if bill.sgst_amount > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1310").id, "debit": bill.sgst_amount, "credit": Decimal("0.00")})
    if bill.igst_amount > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1320").id, "debit": bill.igst_amount, "credit": Decimal("0.00")})

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.bill_date,
        voucher_type="PURCHASE",
        narration=f"Purchase Bill {bill_num} from {supplier.name}",
        reference_type="PURCHASE_INVOICE",
        reference_id=bill.id,
        created_by=user_id,
        lines=lines,
    )
    bill.journal_entry_id = je.id

    record_audit_log(
        db,
        action="CREATE",
        module="purchases",
        user_id=user_id,
        company_id=company_id,
        record_id=bill.id,
        new_values={"bill_number": bill_num, "grand_total": str(bill.grand_total)},
    )
    db.commit()
    db.refresh(bill)
    return bill


def create_purchase_return(
    db: Session, *, company_id: int, user_id: int, payload: PurchaseReturnCreateRequest
) -> PurchaseReturn:
    company = db.scalar(select(Company).where(Company.id == company_id))
    supplier = db.scalar(
        select(Supplier)
        .where(Supplier.id == payload.supplier_id, Supplier.company_id == company_id)
        .with_for_update()
    )
    if not supplier:
        raise AppException("Supplier not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, supplier.state_code)
    ret_num = next_document_number(db, company_id=company_id, doc_type="PURCHASE_RETURN", prefix="PRET")

    pr = PurchaseReturn(
        company_id=company_id,
        return_number=ret_num,
        return_date=payload.return_date,
        supplier_id=supplier.id,
        purchase_invoice_id=payload.purchase_invoice_id,
        warehouse_id=payload.warehouse_id,
        reason=payload.reason,
        status="POSTED",
        created_by=user_id,
    )
    db.add(pr)
    db.flush()

    taxable_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")

    for line in payload.items:
        calc = calculate_gst_line(
            quantity=line.quantity,
            unit_price=line.unit_price,
            gst_rate=line.gst_rate,
            supply_type=supply_type,
        )
        db.add(
            PurchaseReturnItem(
                purchase_return_id=pr.id,
                product_id=line.product_id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                gst_rate=line.gst_rate,
                line_total=calc.line_total,
            )
        )
        apply_stock_movement(
            db,
            company_id=company_id,
            product_id=line.product_id,
            warehouse_id=payload.warehouse_id,
            quantity_change=-line.quantity,
            transaction_type="PURCHASE_RETURN",
            reference_type="PURCHASE_RETURN",
            reference_id=pr.id,
            reference_number=ret_num,
            notes=payload.reason or f"Purchase return {ret_num}",
            created_by=user_id,
        )
        taxable_total += calc.taxable_amount
        cgst_total += calc.cgst_amount
        sgst_total += calc.sgst_amount
        igst_total += calc.igst_amount
        grand_total += calc.line_total

    pr.total_amount = grand_total.quantize(Decimal("0.01"))
    supplier.current_balance = (Decimal(str(supplier.current_balance)) - pr.total_amount).quantize(Decimal("0.01"))

    if payload.purchase_invoice_id:
        bill = db.scalar(
            select(PurchaseInvoice)
            .where(PurchaseInvoice.id == payload.purchase_invoice_id, PurchaseInvoice.company_id == company_id)
            .with_for_update()
        )
        if bill:
            bill.balance_due = max(Decimal("0.00"), Decimal(str(bill.balance_due)) - pr.total_amount)
            bill.payment_status = "PAID" if bill.balance_due == 0 else bill.payment_status

    ap_acc = get_account_by_code(db, company_id, "2000")
    inv_acc = get_account_by_code(db, company_id, "1200")
    lines = [
        {"account_id": ap_acc.id, "debit": pr.total_amount, "credit": Decimal("0.00"), "party_type": "SUPPLIER", "party_id": supplier.id},
        {"account_id": inv_acc.id, "debit": Decimal("0.00"), "credit": taxable_total.quantize(Decimal("0.01"))},
    ]
    if cgst_total > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1300").id, "debit": Decimal("0.00"), "credit": cgst_total})
    if sgst_total > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1310").id, "debit": Decimal("0.00"), "credit": sgst_total})
    if igst_total > 0:
        lines.append({"account_id": get_account_by_code(db, company_id, "1320").id, "debit": Decimal("0.00"), "credit": igst_total})

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.return_date,
        voucher_type="DEBIT_NOTE",
        narration=f"Purchase Return {ret_num}",
        reference_type="PURCHASE_RETURN",
        reference_id=pr.id,
        created_by=user_id,
        lines=lines,
    )
    pr.journal_entry_id = je.id

    dn_num = next_document_number(db, company_id=company_id, doc_type="DEBIT_NOTE", prefix="DN")
    db.add(
        DebitNote(
            company_id=company_id,
            note_number=dn_num,
            note_date=payload.return_date,
            supplier_id=supplier.id,
            purchase_invoice_id=payload.purchase_invoice_id,
            amount=pr.total_amount,
            reason=payload.reason or f"Purchase return {ret_num}",
            journal_entry_id=je.id,
            created_by=user_id,
        )
    )
    db.commit()
    db.refresh(pr)
    return pr


def record_supplier_payment(
    db: Session, *, company_id: int, user_id: int, payload: SupplierPaymentCreateRequest
) -> Payment:
    supplier = db.scalar(
        select(Supplier)
        .where(Supplier.id == payload.supplier_id, Supplier.company_id == company_id)
        .with_for_update()
    )
    if not supplier:
        raise AppException("Supplier not found", status_code=status.HTTP_404_NOT_FOUND)

    bill = None
    if payload.purchase_invoice_id:
        bill = db.scalar(
            select(PurchaseInvoice)
            .where(
                PurchaseInvoice.id == payload.purchase_invoice_id,
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.supplier_id == supplier.id,
            )
            .with_for_update()
        )
        if not bill:
            raise AppException("Purchase invoice not found", status_code=status.HTTP_404_NOT_FOUND)
        if payload.amount > Decimal(str(bill.balance_due)):
            raise AppException(
                f"Payment amount {payload.amount} exceeds bill balance due {bill.balance_due}",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="OVERPAYMENT",
            )

    if payload.bank_account_id:
        bank_acc = db.scalar(
            select(Account).where(Account.id == payload.bank_account_id, Account.company_id == company_id)
        )
        if not bank_acc:
            raise AppException("Bank/Cash account not found", status_code=status.HTTP_404_NOT_FOUND)
    else:
        bank_acc = get_account_by_code(
            db, company_id, "1001" if payload.payment_method == "CASH" else "1010"
        )

    pay_num = next_document_number(db, company_id=company_id, doc_type="SUPPLIER_PAYMENT", prefix="PAY")
    payment = Payment(
        company_id=company_id,
        payment_number=pay_num,
        payment_date=payload.payment_date,
        party_type="SUPPLIER",
        payment_direction="PAYMENT",
        supplier_id=supplier.id,
        purchase_invoice_id=bill.id if bill else None,
        bank_account_id=bank_acc.id,
        payment_method=payload.payment_method,
        reference_number=payload.reference_number,
        amount=payload.amount,
        status="POSTED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(payment)
    db.flush()

    if bill:
        bill.paid_amount = (Decimal(str(bill.paid_amount)) + payload.amount).quantize(Decimal("0.01"))
        bill.balance_due = (Decimal(str(bill.grand_total)) - bill.paid_amount).quantize(Decimal("0.01"))
        bill.payment_status = "PAID" if bill.balance_due == 0 else "PARTIAL"

    supplier.current_balance = (Decimal(str(supplier.current_balance)) - payload.amount).quantize(Decimal("0.01"))

    ap_acc = get_account_by_code(db, company_id, "2000")
    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.payment_date,
        voucher_type="PAYMENT",
        narration=f"Supplier Payment {pay_num} to {supplier.name}",
        reference_type="PAYMENT",
        reference_id=payment.id,
        created_by=user_id,
        lines=[
            {"account_id": ap_acc.id, "debit": payload.amount, "credit": Decimal("0.00"), "party_type": "SUPPLIER", "party_id": supplier.id},
            {"account_id": bank_acc.id, "debit": Decimal("0.00"), "credit": payload.amount},
        ],
    )
    payment.journal_entry_id = je.id
    db.commit()
    db.refresh(payment)
    return payment
