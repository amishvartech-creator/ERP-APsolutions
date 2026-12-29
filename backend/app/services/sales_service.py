from datetime import timedelta
from decimal import Decimal
from email.message import EmailMessage
import smtplib

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Account
from app.models.core import Company, Notification
from app.models.inventory import Product, Warehouse
from app.models.parties import Customer
from app.models.sales import (
    CreditNote,
    DebitNote,
    DeliveryChallan,
    DeliveryChallanItem,
    Invoice,
    InvoiceItem,
    Payment,
    SalesItem,
    SalesOrder,
    SalesQuotation,
    SalesQuotationItem,
    SalesReturn,
    SalesReturnItem,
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
from app.services.accounting_helper import get_account_by_code, post_balanced_journal_entry
from app.services.audit_service import record_audit_log
from app.services.inventory_service import apply_stock_movement
from app.utils.gst import calculate_gst_line, resolve_supply_type
from app.utils.pdf import generate_sales_invoice_pdf
from app.utils.sequences import next_document_number


def create_sales_quotation(
    db: Session, *, company_id: int, user_id: int, payload: SalesQuotationCreateRequest
) -> SalesQuotation:
    company = db.scalar(select(Company).where(Company.id == company_id))
    customer = db.scalar(
        select(Customer).where(
            Customer.id == payload.customer_id,
            Customer.company_id == company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, customer.state_code)
    q_num = next_document_number(db, company_id=company_id, doc_type="SALES_QUOTATION", prefix="QUO")

    sq = SalesQuotation(
        company_id=company_id,
        quotation_number=q_num,
        quotation_date=payload.quotation_date,
        valid_until=payload.valid_until,
        customer_id=customer.id,
        supply_type=supply_type,
        status="SENT",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(sq)
    db.flush()

    subtotal = Decimal("0.00")
    disc_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    grand_total = Decimal("0.00")

    for line in payload.items:
        product = db.scalar(
            select(Product).where(Product.id == line.product_id, Product.company_id == company_id)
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
            SalesQuotationItem(
                quotation_id=sq.id,
                product_id=product.id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_percent=line.discount_percent,
                gst_rate=gst_rate,
                line_total=calc.line_total,
            )
        )
        subtotal += (calc.taxable_amount + calc.discount_amount)
        disc_total += calc.discount_amount
        tax_total += (calc.cgst_amount + calc.sgst_amount + calc.igst_amount)
        grand_total += calc.line_total

    sq.subtotal = subtotal.quantize(Decimal("0.01"))
    sq.discount_amount = disc_total.quantize(Decimal("0.01"))
    sq.tax_amount = tax_total.quantize(Decimal("0.01"))
    sq.total_amount = grand_total.quantize(Decimal("0.01"))
    db.commit()
    db.refresh(sq)
    return sq


def create_sales_order(
    db: Session, *, company_id: int, user_id: int, payload: SalesOrderCreateRequest
) -> SalesOrder:
    company = db.scalar(select(Company).where(Company.id == company_id))
    customer = db.scalar(
        select(Customer).where(
            Customer.id == payload.customer_id,
            Customer.company_id == company_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

    wh = db.scalar(
        select(Warehouse).where(Warehouse.id == payload.warehouse_id, Warehouse.company_id == company_id)
    )
    if not wh:
        raise AppException("Warehouse not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, customer.state_code)
    so_num = next_document_number(db, company_id=company_id, doc_type="SALES_ORDER", prefix="SO")

    so = SalesOrder(
        company_id=company_id,
        so_number=so_num,
        order_date=payload.order_date,
        delivery_date=payload.delivery_date,
        customer_id=customer.id,
        warehouse_id=wh.id,
        quotation_id=payload.quotation_id,
        supply_type=supply_type,
        status="DRAFT",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(so)
    db.flush()

    subtotal = Decimal("0.00")
    disc_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")

    for line in payload.items:
        product = db.scalar(
            select(Product).where(Product.id == line.product_id, Product.company_id == company_id)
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
            SalesItem(
                sales_order_id=so.id,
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

    so.subtotal = subtotal.quantize(Decimal("0.01"))
    so.discount_amount = disc_total.quantize(Decimal("0.01"))
    so.cgst_amount = cgst_total.quantize(Decimal("0.01"))
    so.sgst_amount = sgst_total.quantize(Decimal("0.01"))
    so.igst_amount = igst_total.quantize(Decimal("0.01"))
    so.total_amount = grand_total.quantize(Decimal("0.01"))

    if payload.quotation_id:
        sq = db.scalar(
            select(SalesQuotation).where(
                SalesQuotation.id == payload.quotation_id, SalesQuotation.company_id == company_id
            )
        )
        if sq:
            sq.status = "CONVERTED"

    db.add(
        Notification(
            company_id=company_id,
            category="SALES_ORDER",
            title=f"New Sales Order: {so_num}",
            message=f"Sales order {so_num} created for {customer.name} ({so.total_amount}).",
            reference_type="SALES_ORDER",
            reference_id=so.id,
        )
    )
    db.commit()
    db.refresh(so)
    return so


def confirm_sales_order(db: Session, *, company_id: int, user_id: int, so_id: int) -> SalesOrder:
    so = db.scalar(
        select(SalesOrder)
        .where(SalesOrder.id == so_id, SalesOrder.company_id == company_id, SalesOrder.deleted_at.is_(None))
        .with_for_update()
    )
    if not so:
        raise AppException("Sales order not found", status_code=status.HTTP_404_NOT_FOUND)
    so.status = "CONFIRMED"
    so.approved_by = user_id
    so.approved_at = utcnow_naive()
    db.commit()
    db.refresh(so)
    return so


def create_delivery_challan(
    db: Session, *, company_id: int, user_id: int, payload: DeliveryChallanCreateRequest
) -> DeliveryChallan:
    so = db.scalar(
        select(SalesOrder)
        .where(
            SalesOrder.id == payload.sales_order_id,
            SalesOrder.company_id == company_id,
            SalesOrder.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not so:
        raise AppException("Sales order not found", status_code=status.HTTP_404_NOT_FOUND)
    if so.status not in {"CONFIRMED", "PARTIALLY_DELIVERED"}:
        raise AppException("Sales order must be CONFIRMED before dispatch", status_code=status.HTTP_400_BAD_REQUEST)

    so_items = {item.id: item for item in so.items}
    dc_num = next_document_number(db, company_id=company_id, doc_type="DELIVERY_CHALLAN", prefix="DC")
    dc = DeliveryChallan(
        company_id=company_id,
        challan_number=dc_num,
        challan_date=payload.challan_date,
        sales_order_id=so.id,
        customer_id=so.customer_id,
        warehouse_id=so.warehouse_id,
        status="DISPATCHED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(dc)
    db.flush()

    for line in payload.items:
        so_item = so_items.get(line.sales_item_id)
        if not so_item:
            raise AppException("Sales item does not belong to order", status_code=status.HTTP_400_BAD_REQUEST)
        remaining = Decimal(str(so_item.quantity)) - Decimal(str(so_item.delivered_quantity))
        if line.quantity > remaining:
            raise AppException(
                f"Dispatch qty {line.quantity} exceeds remaining {remaining}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        so_item.delivered_quantity = (Decimal(str(so_item.delivered_quantity)) + line.quantity).quantize(
            Decimal("0.0001")
        )
        db.add(
            DeliveryChallanItem(
                challan_id=dc.id,
                sales_item_id=so_item.id,
                product_id=so_item.product_id,
                quantity=line.quantity,
            )
        )
        apply_stock_movement(
            db,
            company_id=company_id,
            product_id=so_item.product_id,
            warehouse_id=so.warehouse_id,
            quantity_change=-line.quantity,
            transaction_type="SALE_OUT",
            reference_type="DELIVERY_CHALLAN",
            reference_id=dc.id,
            reference_number=dc_num,
            notes=f"Dispatched against {so.so_number}",
            created_by=user_id,
        )

    all_delivered = all(Decimal(str(i.delivered_quantity)) >= Decimal(str(i.quantity)) for i in so.items)
    so.status = "DELIVERED" if all_delivered else "PARTIALLY_DELIVERED"
    db.commit()
    db.refresh(dc)
    return dc


def create_sales_invoice(
    db: Session, *, company_id: int, user_id: int, payload: SalesInvoiceCreateRequest
) -> Invoice:
    company = db.scalar(select(Company).where(Company.id == company_id))
    customer = db.scalar(
        select(Customer)
        .where(
            Customer.id == payload.customer_id,
            Customer.company_id == company_id,
            Customer.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

    wh = db.scalar(
        select(Warehouse).where(Warehouse.id == payload.warehouse_id, Warehouse.company_id == company_id)
    )
    if not wh:
        raise AppException("Warehouse not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, customer.state_code)
    inv_prefix = (company.invoice_prefix if company else "INV") or "INV"
    inv_num = next_document_number(db, company_id=company_id, doc_type="SALES_INVOICE", prefix=inv_prefix)
    due_date = payload.due_date or (payload.invoice_date + timedelta(days=15))

    inv = Invoice(
        company_id=company_id,
        invoice_number=inv_num,
        invoice_date=payload.invoice_date,
        due_date=due_date,
        customer_id=customer.id,
        sales_order_id=payload.sales_order_id,
        warehouse_id=wh.id,
        supply_type=supply_type,
        payment_method=payload.payment_method,
        payment_status="UNPAID",
        status="POSTED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(inv)
    db.flush()

    taxable_total = Decimal("0.00")
    disc_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")
    total_cogs = Decimal("0.00")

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
            InvoiceItem(
                invoice_id=inv.id,
                product_id=product.id,
                description=product.name,
                hsn_sac_code=product.hsn_sac_code,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_percent=line.discount_percent,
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

        if payload.deduct_stock:
            tx = apply_stock_movement(
                db,
                company_id=company_id,
                product_id=product.id,
                warehouse_id=wh.id,
                quantity_change=-line.quantity,
                transaction_type="SALE_OUT",
                reference_type="SALES_INVOICE",
                reference_id=inv.id,
                reference_number=inv_num,
                notes=f"Sales Invoice {inv_num}",
                created_by=user_id,
            )
            total_cogs += tx.total_value

    inv.subtotal = taxable_total.quantize(Decimal("0.01"))
    inv.discount_amount = disc_total.quantize(Decimal("0.01"))
    inv.cgst_amount = cgst_total.quantize(Decimal("0.01"))
    inv.sgst_amount = sgst_total.quantize(Decimal("0.01"))
    inv.igst_amount = igst_total.quantize(Decimal("0.01"))
    inv.grand_total = grand_total.quantize(Decimal("0.01"))
    inv.balance_due = inv.grand_total

    if customer.credit_limit > 0 and (Decimal(str(customer.current_balance)) + inv.grand_total) > Decimal(str(customer.credit_limit)):
        raise AppException(
            f"Customer credit limit ({customer.credit_limit}) exceeded for {customer.name}",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CREDIT_LIMIT_EXCEEDED",
        )

    customer.current_balance = (Decimal(str(customer.current_balance)) + inv.grand_total).quantize(Decimal("0.01"))

    if payload.sales_order_id:
        so = db.scalar(
            select(SalesOrder).where(SalesOrder.id == payload.sales_order_id, SalesOrder.company_id == company_id)
        )
        if so:
            so.status = "INVOICED"

    ar_acc = get_account_by_code(db, company_id, "1100")
    sales_acc = get_account_by_code(db, company_id, "4000")
    rev_lines = [
        {"account_id": ar_acc.id, "debit": inv.grand_total, "credit": Decimal("0.00"), "party_type": "CUSTOMER", "party_id": customer.id, "description": inv_num},
        {"account_id": sales_acc.id, "debit": Decimal("0.00"), "credit": inv.subtotal, "description": inv_num},
    ]
    if inv.cgst_amount > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2100").id, "debit": Decimal("0.00"), "credit": inv.cgst_amount})
    if inv.sgst_amount > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2110").id, "debit": Decimal("0.00"), "credit": inv.sgst_amount})
    if inv.igst_amount > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2120").id, "debit": Decimal("0.00"), "credit": inv.igst_amount})

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.invoice_date,
        voucher_type="SALES",
        narration=f"Sales Invoice {inv_num} to {customer.name}",
        reference_type="SALES_INVOICE",
        reference_id=inv.id,
        created_by=user_id,
        lines=rev_lines,
    )
    inv.journal_entry_id = je.id

    if total_cogs > 0:
        cogs_acc = get_account_by_code(db, company_id, "5000")
        inv_asset_acc = get_account_by_code(db, company_id, "1200")
        post_balanced_journal_entry(
            db,
            company_id=company_id,
            entry_date=payload.invoice_date,
            voucher_type="SALES",
            narration=f"COGS for Sales Invoice {inv_num}",
            reference_type="SALES_INVOICE_COGS",
            reference_id=inv.id,
            created_by=user_id,
            lines=[
                {"account_id": cogs_acc.id, "debit": total_cogs.quantize(Decimal("0.01")), "credit": Decimal("0.00")},
                {"account_id": inv_asset_acc.id, "debit": Decimal("0.00"), "credit": total_cogs.quantize(Decimal("0.01"))},
            ],
        )

    record_audit_log(
        db,
        action="CREATE",
        module="sales",
        user_id=user_id,
        company_id=company_id,
        record_id=inv.id,
        new_values={"invoice_number": inv_num, "grand_total": str(inv.grand_total)},
    )
    db.commit()
    db.refresh(inv)
    return inv


def build_invoice_pdf_bytes(db: Session, *, company_id: int, invoice_id: int) -> tuple[Invoice, Customer, bytes]:
    inv = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.company_id == company_id, Invoice.deleted_at.is_(None))
    )
    if not inv:
        raise AppException("Invoice not found", status_code=status.HTTP_404_NOT_FOUND)
    company = db.scalar(select(Company).where(Company.id == company_id))
    customer = db.scalar(select(Customer).where(Customer.id == inv.customer_id))

    pdf_items = []
    for item in inv.items:
        prod = db.scalar(select(Product).where(Product.id == item.product_id))
        pdf_items.append(
            {
                "name": prod.name if prod else (item.description or "Item"),
                "hsn": item.hsn_sac_code or (prod.hsn_sac_code if prod else None),
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "taxable_amount": item.taxable_amount,
                "gst_rate": item.gst_rate,
                "line_total": item.line_total,
            }
        )

    pdf_bytes = generate_sales_invoice_pdf(
        company_name=company.name if company else "ERP.APsolutions",
        company_gst=company.gst_number if company else None,
        company_address=company.address if company else None,
        customer_name=customer.name if customer else "Customer",
        customer_gst=customer.gst_number if customer else None,
        customer_address=customer.billing_address if customer else None,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date.isoformat(),
        due_date=inv.due_date.isoformat() if inv.due_date else None,
        supply_type=inv.supply_type,
        currency_symbol=company.currency_symbol if company else "₹",
        items=pdf_items,
        subtotal=f"{inv.subtotal:.2f}",
        discount_amount=f"{inv.discount_amount:.2f}",
        cgst_amount=f"{inv.cgst_amount:.2f}",
        sgst_amount=f"{inv.sgst_amount:.2f}",
        igst_amount=f"{inv.igst_amount:.2f}",
        grand_total=f"{inv.grand_total:.2f}",
        paid_amount=f"{inv.paid_amount:.2f}",
        balance_due=f"{inv.balance_due:.2f}",
        notes=inv.notes,
    )
    return inv, customer, pdf_bytes


def send_invoice_email(db: Session, *, company_id: int, user_id: int, invoice_id: int) -> dict:
    inv, customer, pdf_bytes = build_invoice_pdf_bytes(db, company_id=company_id, invoice_id=invoice_id)
    if not customer or not customer.email:
        raise AppException("Customer does not have an email address configured", status_code=status.HTTP_400_BAD_REQUEST)

    settings = get_settings()
    if not settings.SMTP_HOST:
        record_audit_log(
            db,
            action="EMAIL_INVOICE_QUEUED",
            module="sales",
            user_id=user_id,
            company_id=company_id,
            record_id=inv.id,
            new_values={"to": customer.email, "invoice_number": inv.invoice_number, "smtp": "unconfigured"},
        )
        db.commit()
        return {
            "sent": False,
            "recipient": customer.email,
            "message": "SMTP is not configured on this server; invoice email request was logged in audit trail.",
        }

    msg = EmailMessage()
    msg["Subject"] = f"Tax Invoice {inv.invoice_number}"
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = customer.email
    msg.set_content(f"Dear {customer.name},\n\nPlease find attached Invoice {inv.invoice_number}.\n")
    msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf", filename=f"{inv.invoice_number}.pdf")

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        if settings.SMTP_TLS:
            server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)

    record_audit_log(
        db,
        action="EMAIL_INVOICE_SENT",
        module="sales",
        user_id=user_id,
        company_id=company_id,
        record_id=inv.id,
        new_values={"to": customer.email, "invoice_number": inv.invoice_number},
    )
    db.commit()
    return {"sent": True, "recipient": customer.email, "message": f"Invoice sent to {customer.email}"}


def record_customer_payment(
    db: Session, *, company_id: int, user_id: int, payload: CustomerPaymentCreateRequest
) -> Payment:
    customer = db.scalar(
        select(Customer)
        .where(Customer.id == payload.customer_id, Customer.company_id == company_id)
        .with_for_update()
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

    inv = None
    if payload.invoice_id:
        inv = db.scalar(
            select(Invoice)
            .where(Invoice.id == payload.invoice_id, Invoice.company_id == company_id, Invoice.customer_id == customer.id)
            .with_for_update()
        )
        if not inv:
            raise AppException("Invoice not found", status_code=status.HTTP_404_NOT_FOUND)
        if payload.amount > Decimal(str(inv.balance_due)):
            raise AppException(
                f"Receipt amount {payload.amount} exceeds invoice balance due {inv.balance_due}",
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

    rec_num = next_document_number(db, company_id=company_id, doc_type="CUSTOMER_RECEIPT", prefix="REC")
    payment = Payment(
        company_id=company_id,
        payment_number=rec_num,
        payment_date=payload.payment_date,
        party_type="CUSTOMER",
        payment_direction="RECEIPT",
        customer_id=customer.id,
        invoice_id=inv.id if inv else None,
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

    if inv:
        inv.paid_amount = (Decimal(str(inv.paid_amount)) + payload.amount).quantize(Decimal("0.01"))
        inv.balance_due = (Decimal(str(inv.grand_total)) - inv.paid_amount).quantize(Decimal("0.01"))
        inv.payment_status = "PAID" if inv.balance_due == 0 else "PARTIAL"

    customer.current_balance = (Decimal(str(customer.current_balance)) - payload.amount).quantize(Decimal("0.01"))

    ar_acc = get_account_by_code(db, company_id, "1100")
    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.payment_date,
        voucher_type="RECEIPT",
        narration=f"Customer Receipt {rec_num} from {customer.name}",
        reference_type="PAYMENT",
        reference_id=payment.id,
        created_by=user_id,
        lines=[
            {"account_id": bank_acc.id, "debit": payload.amount, "credit": Decimal("0.00")},
            {"account_id": ar_acc.id, "debit": Decimal("0.00"), "credit": payload.amount, "party_type": "CUSTOMER", "party_id": customer.id},
        ],
    )
    payment.journal_entry_id = je.id
    db.commit()
    db.refresh(payment)
    return payment


def create_sales_return(
    db: Session, *, company_id: int, user_id: int, payload: SalesReturnCreateRequest
) -> SalesReturn:
    company = db.scalar(select(Company).where(Company.id == company_id))
    customer = db.scalar(
        select(Customer)
        .where(Customer.id == payload.customer_id, Customer.company_id == company_id)
        .with_for_update()
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)

    supply_type = resolve_supply_type(company.state_code if company else None, customer.state_code)
    ret_num = next_document_number(db, company_id=company_id, doc_type="SALES_RETURN", prefix="SRET")

    sr = SalesReturn(
        company_id=company_id,
        return_number=ret_num,
        return_date=payload.return_date,
        customer_id=customer.id,
        invoice_id=payload.invoice_id,
        warehouse_id=payload.warehouse_id,
        reason=payload.reason,
        status="POSTED",
        created_by=user_id,
    )
    db.add(sr)
    db.flush()

    taxable_total = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")
    grand_total = Decimal("0.00")
    total_cogs_reversal = Decimal("0.00")

    for line in payload.items:
        product = db.scalar(select(Product).where(Product.id == line.product_id, Product.company_id == company_id))
        if not product:
            raise AppException(f"Product #{line.product_id} not found", status_code=status.HTTP_404_NOT_FOUND)
        calc = calculate_gst_line(
            quantity=line.quantity,
            unit_price=line.unit_price,
            gst_rate=line.gst_rate,
            supply_type=supply_type,
        )
        db.add(
            SalesReturnItem(
                sales_return_id=sr.id,
                product_id=product.id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                gst_rate=line.gst_rate,
                line_total=calc.line_total,
            )
        )
        tx = apply_stock_movement(
            db,
            company_id=company_id,
            product_id=product.id,
            warehouse_id=payload.warehouse_id,
            quantity_change=line.quantity,
            transaction_type="SALE_RETURN",
            reference_type="SALES_RETURN",
            reference_id=sr.id,
            reference_number=ret_num,
            notes=payload.reason or f"Sales Return {ret_num}",
            created_by=user_id,
        )
        total_cogs_reversal += tx.total_value
        taxable_total += calc.taxable_amount
        cgst_total += calc.cgst_amount
        sgst_total += calc.sgst_amount
        igst_total += calc.igst_amount
        grand_total += calc.line_total

    sr.total_amount = grand_total.quantize(Decimal("0.01"))
    customer.current_balance = (Decimal(str(customer.current_balance)) - sr.total_amount).quantize(Decimal("0.01"))

    if payload.invoice_id:
        inv = db.scalar(
            select(Invoice)
            .where(Invoice.id == payload.invoice_id, Invoice.company_id == company_id)
            .with_for_update()
        )
        if inv:
            inv.balance_due = max(Decimal("0.00"), Decimal(str(inv.balance_due)) - sr.total_amount)
            inv.payment_status = "PAID" if inv.balance_due == 0 else inv.payment_status

    sr_acc = get_account_by_code(db, company_id, "4100")
    ar_acc = get_account_by_code(db, company_id, "1100")
    rev_lines = [
        {"account_id": sr_acc.id, "debit": taxable_total.quantize(Decimal("0.01")), "credit": Decimal("0.00")},
        {"account_id": ar_acc.id, "debit": Decimal("0.00"), "credit": sr.total_amount, "party_type": "CUSTOMER", "party_id": customer.id},
    ]
    if cgst_total > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2100").id, "debit": cgst_total, "credit": Decimal("0.00")})
    if sgst_total > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2110").id, "debit": sgst_total, "credit": Decimal("0.00")})
    if igst_total > 0:
        rev_lines.append({"account_id": get_account_by_code(db, company_id, "2120").id, "debit": igst_total, "credit": Decimal("0.00")})

    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.return_date,
        voucher_type="CREDIT_NOTE",
        narration=f"Sales Return {ret_num}",
        reference_type="SALES_RETURN",
        reference_id=sr.id,
        created_by=user_id,
        lines=rev_lines,
    )
    sr.journal_entry_id = je.id

    if total_cogs_reversal > 0:
        post_balanced_journal_entry(
            db,
            company_id=company_id,
            entry_date=payload.return_date,
            voucher_type="CREDIT_NOTE",
            narration=f"COGS reversal for {ret_num}",
            reference_type="SALES_RETURN_COGS",
            reference_id=sr.id,
            created_by=user_id,
            lines=[
                {"account_id": get_account_by_code(db, company_id, "1200").id, "debit": total_cogs_reversal.quantize(Decimal("0.01")), "credit": Decimal("0.00")},
                {"account_id": get_account_by_code(db, company_id, "5000").id, "debit": Decimal("0.00"), "credit": total_cogs_reversal.quantize(Decimal("0.01"))},
            ],
        )

    cn_num = next_document_number(db, company_id=company_id, doc_type="CREDIT_NOTE", prefix="CN")
    db.add(
        CreditNote(
            company_id=company_id,
            note_number=cn_num,
            note_date=payload.return_date,
            customer_id=customer.id,
            invoice_id=payload.invoice_id,
            amount=sr.total_amount,
            reason=payload.reason or f"Sales Return {ret_num}",
            journal_entry_id=je.id,
            created_by=user_id,
        )
    )
    db.commit()
    db.refresh(sr)
    return sr


def create_standalone_credit_note(
    db: Session, *, company_id: int, user_id: int, payload: NoteCreateRequest
) -> CreditNote:
    customer = db.scalar(
        select(Customer)
        .where(Customer.id == payload.party_id, Customer.company_id == company_id)
        .with_for_update()
    )
    if not customer:
        raise AppException("Customer not found", status_code=status.HTTP_404_NOT_FOUND)
    cn_num = next_document_number(db, company_id=company_id, doc_type="CREDIT_NOTE", prefix="CN")
    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.note_date,
        voucher_type="CREDIT_NOTE",
        narration=f"Credit Note {cn_num}: {payload.reason}",
        lines=[
            {"account_id": get_account_by_code(db, company_id, "4100").id, "debit": payload.amount, "credit": Decimal("0.00")},
            {"account_id": get_account_by_code(db, company_id, "1100").id, "debit": Decimal("0.00"), "credit": payload.amount, "party_type": "CUSTOMER", "party_id": customer.id},
        ],
        created_by=user_id,
    )
    cn = CreditNote(
        company_id=company_id,
        note_number=cn_num,
        note_date=payload.note_date,
        customer_id=customer.id,
        invoice_id=payload.invoice_id,
        amount=payload.amount,
        reason=payload.reason,
        journal_entry_id=je.id,
        created_by=user_id,
    )
    customer.current_balance = (Decimal(str(customer.current_balance)) - payload.amount).quantize(Decimal("0.01"))
    db.add(cn)
    db.commit()
    db.refresh(cn)
    return cn


def create_standalone_debit_note(
    db: Session, *, company_id: int, user_id: int, payload: NoteCreateRequest
) -> DebitNote:
    supplier = db.scalar(
        select(Supplier)
        .where(Supplier.id == payload.party_id, Supplier.company_id == company_id)
        .with_for_update()
    )
    if not supplier:
        raise AppException("Supplier not found", status_code=status.HTTP_404_NOT_FOUND)
    dn_num = next_document_number(db, company_id=company_id, doc_type="DEBIT_NOTE", prefix="DN")
    je = post_balanced_journal_entry(
        db,
        company_id=company_id,
        entry_date=payload.note_date,
        voucher_type="DEBIT_NOTE",
        narration=f"Debit Note {dn_num}: {payload.reason}",
        lines=[
            {"account_id": get_account_by_code(db, company_id, "2000").id, "debit": payload.amount, "credit": Decimal("0.00"), "party_type": "SUPPLIER", "party_id": supplier.id},
            {"account_id": get_account_by_code(db, company_id, "1200").id, "debit": Decimal("0.00"), "credit": payload.amount},
        ],
        created_by=user_id,
    )
    dn = DebitNote(
        company_id=company_id,
        note_number=dn_num,
        note_date=payload.note_date,
        supplier_id=supplier.id,
        purchase_invoice_id=payload.invoice_id,
        amount=payload.amount,
        reason=payload.reason,
        journal_entry_id=je.id,
        created_by=user_id,
    )
    supplier.current_balance = (Decimal(str(supplier.current_balance)) - payload.amount).quantize(Decimal("0.01"))
    db.add(dn)
    db.commit()
    db.refresh(dn)
    return dn
