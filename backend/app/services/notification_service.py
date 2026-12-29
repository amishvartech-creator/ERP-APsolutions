from datetime import date, timedelta
from typing import Optional

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utcnow_naive
from app.models.accounting import Expense
from app.models.core import Notification
from app.models.hr import LeaveRequest
from app.models.inventory import Product, WarehouseStock
from app.models.purchases import PurchaseInvoice, PurchaseOrder
from app.models.sales import Invoice
from app.schemas.system import NotificationCreateRequest


def _ensure_alert(
    db: Session,
    *,
    company_id: int,
    category: str,
    title: str,
    message: str,
    reference_type: str,
    reference_id: int,
) -> bool:
    existing = db.scalar(
        select(Notification).where(
            Notification.company_id == company_id,
            Notification.category == category,
            Notification.reference_type == reference_type,
            Notification.reference_id == reference_id,
            Notification.is_read.is_(False),
        )
    )
    if existing:
        return False
    db.add(
        Notification(
            company_id=company_id,
            category=category,
            title=title,
            message=message,
            reference_type=reference_type,
            reference_id=reference_id,
            is_read=False,
        )
    )
    return True


def scan_live_notifications(db: Session, *, company_id: int) -> dict:
    """Scan live operational records for Low Stock, Overdue Invoices, Due Bills, and Pending Approvals."""
    today = date.today()
    created_count = 0

    # 1. Low Stock Products
    stock_sub = (
        select(
            WarehouseStock.product_id.label("pid"),
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0).label("qty"),
        )
        .where(WarehouseStock.company_id == company_id)
        .group_by(WarehouseStock.product_id)
        .subquery()
    )
    low_prods = db.execute(
        select(Product.id, Product.name, Product.sku, Product.min_stock_level, func.coalesce(stock_sub.c.qty, 0))
        .outerjoin(stock_sub, stock_sub.c.pid == Product.id)
        .where(
            Product.company_id == company_id,
            Product.deleted_at.is_(None),
            Product.status == "ACTIVE",
            Product.min_stock_level > 0,
            func.coalesce(stock_sub.c.qty, 0) <= Product.min_stock_level,
        )
    ).all()
    for pid, name, sku, min_lvl, qty in low_prods:
        if _ensure_alert(
            db,
            company_id=company_id,
            category="LOW_STOCK",
            title=f"Low Stock Alert: {name}",
            message=f"SKU {sku} stock is {qty} (min threshold: {min_lvl}).",
            reference_type="PRODUCT",
            reference_id=pid,
        ):
            created_count += 1

    # 2. Overdue Sales Invoices
    overdue_invs = list(
        db.scalars(
            select(Invoice).where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.balance_due > 0,
                Invoice.due_date.is_not(None),
                Invoice.due_date < today,
            )
        ).all()
    )
    for inv in overdue_invs:
        if inv.payment_status != "OVERDUE":
            inv.payment_status = "OVERDUE"
        if _ensure_alert(
            db,
            company_id=company_id,
            category="OVERDUE_INVOICE",
            title=f"Overdue Invoice: {inv.invoice_number}",
            message=f"Balance due {inv.balance_due} passed due date {inv.due_date}.",
            reference_type="INVOICE",
            reference_id=inv.id,
        ):
            created_count += 1

    # 3. Upcoming / Overdue Supplier Payments Due (within 3 days)
    due_cutoff = today + timedelta(days=3)
    due_bills = list(
        db.scalars(
            select(PurchaseInvoice).where(
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.deleted_at.is_(None),
                PurchaseInvoice.status == "POSTED",
                PurchaseInvoice.balance_due > 0,
                PurchaseInvoice.due_date.is_not(None),
                PurchaseInvoice.due_date <= due_cutoff,
            )
        ).all()
    )
    for bill in due_bills:
        if _ensure_alert(
            db,
            company_id=company_id,
            category="PAYMENT_DUE",
            title=f"Supplier Payment Due: {bill.bill_number}",
            message=f"Payable {bill.balance_due} due on {bill.due_date}.",
            reference_type="PURCHASE_INVOICE",
            reference_id=bill.id,
        ):
            created_count += 1

    # 4. Pending Approvals (POs, Expenses, Leaves)
    for po in db.scalars(
        select(PurchaseOrder).where(
            PurchaseOrder.company_id == company_id,
            PurchaseOrder.deleted_at.is_(None),
            PurchaseOrder.status == "DRAFT",
        )
    ).all():
        if _ensure_alert(
            db,
            company_id=company_id,
            category="APPROVAL",
            title=f"PO Awaiting Approval: {po.po_number}",
            message=f"Purchase order totaling {po.total_amount} awaits approval.",
            reference_type="PURCHASE_ORDER",
            reference_id=po.id,
        ):
            created_count += 1

    for exp in db.scalars(
        select(Expense).where(
            Expense.company_id == company_id,
            Expense.deleted_at.is_(None),
            Expense.status == "PENDING_APPROVAL",
        )
    ).all():
        if _ensure_alert(
            db,
            company_id=company_id,
            category="APPROVAL",
            title=f"Expense Pending Approval: {exp.expense_number}",
            message=f"Expense claim of {exp.total_amount} awaits manager approval.",
            reference_type="EXPENSE",
            reference_id=exp.id,
        ):
            created_count += 1

    for lv in db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.company_id == company_id,
            LeaveRequest.status == "PENDING",
        )
    ).all():
        if _ensure_alert(
            db,
            company_id=company_id,
            category="LEAVE",
            title=f"Pending Leave Request #{lv.id}",
            message=f"{lv.leave_type} leave ({lv.days_count} day(s)) from {lv.start_date} to {lv.end_date}.",
            reference_type="LEAVE_REQUEST",
            reference_id=lv.id,
        ):
            created_count += 1

    db.commit()
    return {"scanned": True, "new_alerts": created_count}


def list_notifications(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    category: Optional[str] = None,
    is_read: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> dict:
    base_scope = [
        Notification.company_id == company_id,
        or_(Notification.user_id.is_(None), Notification.user_id == user_id),
    ]

    unread_count = int(
        db.scalar(
            select(func.count(Notification.id)).where(*base_scope, Notification.is_read.is_(False))
        )
        or 0
    )

    stmt = select(Notification).where(*base_scope)
    if category:
        stmt = stmt.where(Notification.category == category)
    if is_read is not None:
        stmt = stmt.where(Notification.is_read.is_(is_read))
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Notification.title.ilike(like), Notification.message.ilike(like)))

    rows = list(db.scalars(stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)).all())
    cat_counts = dict(
        db.execute(
            select(Notification.category, func.count(Notification.id))
            .where(*base_scope, Notification.is_read.is_(False))
            .group_by(Notification.category)
        ).all()
    )

    return {
        "unread_count": unread_count,
        "category_counts": {k: int(v) for k, v in cat_counts.items()},
        "items": [
            {
                "id": n.id,
                "category": n.category,
                "title": n.title,
                "message": n.message,
                "reference_type": n.reference_type,
                "reference_id": n.reference_id,
                "is_read": n.is_read,
                "read_at": n.read_at,
                "created_at": n.created_at,
            }
            for n in rows
        ],
    }


def create_system_notification(
    db: Session, *, company_id: int, payload: NotificationCreateRequest
) -> Notification:
    notif = Notification(
        company_id=company_id,
        user_id=payload.user_id,
        category=payload.category,
        title=payload.title.strip(),
        message=payload.message.strip(),
        reference_type="SYSTEM_ALERT",
        is_read=False,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def toggle_notification_read(
    db: Session, *, company_id: int, user_id: int, notif_id: int, is_read: bool
) -> Notification:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notif_id,
            Notification.company_id == company_id,
            or_(Notification.user_id.is_(None), Notification.user_id == user_id),
        )
    )
    if not notif:
        raise AppException("Notification not found", status_code=status.HTTP_404_NOT_FOUND)
    notif.is_read = is_read
    notif.read_at = utcnow_naive() if is_read else None
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, *, company_id: int, user_id: int) -> int:
    unread = list(
        db.scalars(
            select(Notification).where(
                Notification.company_id == company_id,
                or_(Notification.user_id.is_(None), Notification.user_id == user_id),
                Notification.is_read.is_(False),
            )
        ).all()
    )
    now = utcnow_naive()
    for n in unread:
        n.is_read = True
        n.read_at = now
    db.commit()
    return len(unread)
