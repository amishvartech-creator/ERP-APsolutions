from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.permissions import AuthContext
from app.models.accounting import Account, Expense, ExpenseCategory, JournalEntry, JournalEntryLine
from app.models.core import AuditLog, User
from app.models.hr import Department, Employee, Payroll
from app.models.inventory import Product, WarehouseStock
from app.models.parties import Customer, Supplier
from app.models.purchases import PurchaseInvoice, PurchaseOrder
from app.models.sales import Invoice, InvoiceItem, Payment
from app.schemas.dashboard import (
    DashboardKpis,
    DashboardRangePreset,
    DashboardResponse,
    DepartmentPerformancePoint,
    ExpenseCategoryBreakdown,
    MonthlySeriesPoint,
    RecentActivityItem,
    RecentTransactionItem,
    TopSellingProductPoint,
)


def resolve_date_range(
    preset: DashboardRangePreset,
    custom_start: Optional[date] = None,
    custom_end: Optional[date] = None,
    reference_today: Optional[date] = None,
) -> tuple[date, date]:
    today = reference_today or date.today()
    if preset == "today":
        return today, today
    if preset == "yesterday":
        y = today - timedelta(days=1)
        return y, y
    if preset == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today
    if preset == "this_month":
        return today.replace(day=1), today
    if preset == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if preset == "this_year":
        return date(today.year, 1, 1), today
    if preset == "custom":
        if not custom_start or not custom_end:
            raise AppException(
                "start_date and end_date are required for custom date range",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_DATE_RANGE",
            )
        if custom_start > custom_end:
            raise AppException(
                "start_date cannot be after end_date",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_DATE_RANGE",
            )
        return custom_start, custom_end
    return today.replace(day=1), today


def _month_buckets(start_date: date, end_date: date) -> list[tuple[int, int, str]]:
    """Build ordered (year, month, label) buckets spanning at least 6 trailing months or the selected span."""
    anchor_start = start_date
    min_start_year = end_date.year
    min_start_month = end_date.month - 5
    while min_start_month <= 0:
        min_start_month += 12
        min_start_year -= 1
    trailing_6_start = date(min_start_year, min_start_month, 1)
    if anchor_start > trailing_6_start:
        anchor_start = trailing_6_start

    buckets: list[tuple[int, int, str]] = []
    cur = anchor_start.replace(day=1)
    limit = end_date.replace(day=1)
    while cur <= limit and len(buckets) < 24:
        buckets.append((cur.year, cur.month, cur.strftime("%b %Y")))
        if cur.month == 12:
            cur = date(cur.year + 1, 1, 1)
        else:
            cur = date(cur.year, cur.month + 1, 1)
    return buckets


def _to_dec(val) -> Decimal:
    return Decimal(str(val or "0.00")).quantize(Decimal("0.01"))


def get_dashboard_data(
    db: Session,
    company_id: int,
    preset: DashboardRangePreset = "this_month",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> DashboardResponse:
    range_start, range_end = resolve_date_range(preset, start_date, end_date)

    total_sales = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.grand_total), 0)).where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.invoice_date >= range_start,
                Invoice.invoice_date <= range_end,
            )
        )
    )

    total_purchases = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(PurchaseInvoice.grand_total), 0)).where(
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.deleted_at.is_(None),
                PurchaseInvoice.status == "POSTED",
                PurchaseInvoice.bill_date >= range_start,
                PurchaseInvoice.bill_date <= range_end,
            )
        )
    )

    gl_income = _to_dec(
        db.scalar(
            select(
                func.coalesce(func.sum(JournalEntryLine.credit_amount - JournalEntryLine.debit_amount), 0)
            )
            .select_from(JournalEntryLine)
            .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
            .join(Account, Account.id == JournalEntryLine.account_id)
            .where(
                JournalEntry.company_id == company_id,
                JournalEntry.status == "POSTED",
                Account.account_type == "INCOME",
                JournalEntry.entry_date >= range_start,
                JournalEntry.entry_date <= range_end,
            )
        )
    )
    unposted_invoice_revenue = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.subtotal - Invoice.discount_amount), 0)).where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.journal_entry_id.is_(None),
                Invoice.invoice_date >= range_start,
                Invoice.invoice_date <= range_end,
            )
        )
    )
    total_revenue = (gl_income + unposted_invoice_revenue).quantize(Decimal("0.01"))

    gl_expenses = _to_dec(
        db.scalar(
            select(
                func.coalesce(func.sum(JournalEntryLine.debit_amount - JournalEntryLine.credit_amount), 0)
            )
            .select_from(JournalEntryLine)
            .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
            .join(Account, Account.id == JournalEntryLine.account_id)
            .where(
                JournalEntry.company_id == company_id,
                JournalEntry.status == "POSTED",
                Account.account_type == "EXPENSE",
                JournalEntry.entry_date >= range_start,
                JournalEntry.entry_date <= range_end,
            )
        )
    )
    unposted_expenses = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(Expense.total_amount), 0)).where(
                Expense.company_id == company_id,
                Expense.deleted_at.is_(None),
                Expense.status.in_(["APPROVED", "PAID"]),
                Expense.journal_entry_id.is_(None),
                Expense.expense_date >= range_start,
                Expense.expense_date <= range_end,
            )
        )
    )
    total_expenses = (gl_expenses + unposted_expenses).quantize(Decimal("0.01"))
    net_profit = (total_revenue - total_expenses).quantize(Decimal("0.01"))

    outstanding_receivables = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.balance_due), 0)).where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.payment_status.in_(["UNPAID", "PARTIAL", "OVERDUE"]),
            )
        )
    )
    outstanding_payments = _to_dec(
        db.scalar(
            select(func.coalesce(func.sum(PurchaseInvoice.balance_due), 0)).where(
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.deleted_at.is_(None),
                PurchaseInvoice.status == "POSTED",
                PurchaseInvoice.payment_status.in_(["UNPAID", "PARTIAL", "OVERDUE"]),
            )
        )
    )

    total_customers = int(
        db.scalar(
            select(func.count(Customer.id)).where(
                Customer.company_id == company_id,
                Customer.deleted_at.is_(None),
                Customer.status == "ACTIVE",
            )
        )
        or 0
    )
    total_suppliers = int(
        db.scalar(
            select(func.count(Supplier.id)).where(
                Supplier.company_id == company_id,
                Supplier.deleted_at.is_(None),
                Supplier.status == "ACTIVE",
            )
        )
        or 0
    )
    total_employees = int(
        db.scalar(
            select(func.count(Employee.id)).where(
                Employee.company_id == company_id,
                Employee.deleted_at.is_(None),
                Employee.employment_status.in_(["ACTIVE", "PROBATION", "ON_LEAVE"]),
            )
        )
        or 0
    )
    total_products = int(
        db.scalar(
            select(func.count(Product.id)).where(
                Product.company_id == company_id,
                Product.deleted_at.is_(None),
                Product.status == "ACTIVE",
            )
        )
        or 0
    )

    stock_subq = (
        select(
            WarehouseStock.product_id.label("pid"),
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0).label("qty"),
        )
        .where(WarehouseStock.company_id == company_id)
        .group_by(WarehouseStock.product_id)
        .subquery()
    )
    low_stock_products = int(
        db.scalar(
            select(func.count(Product.id))
            .outerjoin(stock_subq, stock_subq.c.pid == Product.id)
            .where(
                Product.company_id == company_id,
                Product.deleted_at.is_(None),
                Product.status == "ACTIVE",
                Product.min_stock_level > 0,
                func.coalesce(stock_subq.c.qty, 0) <= Product.min_stock_level,
            )
        )
        or 0
    )

    kpis = DashboardKpis(
        total_sales=total_sales,
        total_purchases=total_purchases,
        total_revenue=total_revenue,
        total_expenses=total_expenses,
        net_profit=net_profit,
        outstanding_payments=outstanding_payments,
        outstanding_receivables=outstanding_receivables,
        total_customers=total_customers,
        total_suppliers=total_suppliers,
        total_employees=total_employees,
        total_products=total_products,
        low_stock_products=low_stock_products,
    )

    # Monthly series across buckets
    buckets = _month_buckets(range_start, range_end)
    series_start = date(buckets[0][0], buckets[0][1], 1)

    sales_by_ym = {
        (int(y), int(m)): (_to_dec(gross), _to_dec(net))
        for y, m, gross, net in db.execute(
            select(
                func.year(Invoice.invoice_date),
                func.month(Invoice.invoice_date),
                func.coalesce(func.sum(Invoice.grand_total), 0),
                func.coalesce(func.sum(Invoice.subtotal - Invoice.discount_amount), 0),
            )
            .where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.invoice_date >= series_start,
                Invoice.invoice_date <= range_end,
            )
            .group_by(func.year(Invoice.invoice_date), func.month(Invoice.invoice_date))
        ).all()
    }

    purchases_by_ym = {
        (int(y), int(m)): _to_dec(amt)
        for y, m, amt in db.execute(
            select(
                func.year(PurchaseInvoice.bill_date),
                func.month(PurchaseInvoice.bill_date),
                func.coalesce(func.sum(PurchaseInvoice.grand_total), 0),
            )
            .where(
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.deleted_at.is_(None),
                PurchaseInvoice.status == "POSTED",
                PurchaseInvoice.bill_date >= series_start,
                PurchaseInvoice.bill_date <= range_end,
            )
            .group_by(func.year(PurchaseInvoice.bill_date), func.month(PurchaseInvoice.bill_date))
        ).all()
    }

    expenses_by_ym = {
        (int(y), int(m)): _to_dec(amt)
        for y, m, amt in db.execute(
            select(
                func.year(Expense.expense_date),
                func.month(Expense.expense_date),
                func.coalesce(func.sum(Expense.total_amount), 0),
            )
            .where(
                Expense.company_id == company_id,
                Expense.deleted_at.is_(None),
                Expense.status.in_(["APPROVED", "PAID"]),
                Expense.expense_date >= series_start,
                Expense.expense_date <= range_end,
            )
            .group_by(func.year(Expense.expense_date), func.month(Expense.expense_date))
        ).all()
    }

    monthly_series = []
    for y, m, label in buckets:
        s_gross, s_net = sales_by_ym.get((y, m), (Decimal("0.00"), Decimal("0.00")))
        p_amt = purchases_by_ym.get((y, m), Decimal("0.00"))
        e_amt = expenses_by_ym.get((y, m), Decimal("0.00"))
        monthly_series.append(
            MonthlySeriesPoint(
                month=label,
                sales=s_gross,
                purchases=p_amt,
                revenue=s_net,
                expenses=e_amt,
                net_profit=(s_net - e_amt).quantize(Decimal("0.01")),
            )
        )

    # Expense analysis by category
    expense_rows = db.execute(
        select(
            ExpenseCategory.name,
            func.coalesce(func.sum(Expense.total_amount), 0).label("amt"),
        )
        .select_from(Expense)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .where(
            Expense.company_id == company_id,
            Expense.deleted_at.is_(None),
            Expense.status.in_(["APPROVED", "PAID"]),
            Expense.expense_date >= range_start,
            Expense.expense_date <= range_end,
        )
        .group_by(ExpenseCategory.name)
        .order_by(func.sum(Expense.total_amount).desc())
    ).all()
    expense_analysis = [
        ExpenseCategoryBreakdown(category=name, amount=_to_dec(amt)) for name, amt in expense_rows
    ]

    # Department-wise performance
    depts = list(
        db.scalars(
            select(Department).where(
                Department.company_id == company_id,
                Department.deleted_at.is_(None),
                Department.is_active.is_(True),
            )
        ).all()
    )
    emp_counts = dict(
        db.execute(
            select(Employee.department_id, func.count(Employee.id))
            .where(
                Employee.company_id == company_id,
                Employee.deleted_at.is_(None),
                Employee.employment_status.in_(["ACTIVE", "PROBATION", "ON_LEAVE"]),
            )
            .group_by(Employee.department_id)
        ).all()
    )
    dept_expenses = dict(
        db.execute(
            select(Expense.department_id, func.coalesce(func.sum(Expense.total_amount), 0))
            .where(
                Expense.company_id == company_id,
                Expense.deleted_at.is_(None),
                Expense.status.in_(["APPROVED", "PAID"]),
                Expense.expense_date >= range_start,
                Expense.expense_date <= range_end,
            )
            .group_by(Expense.department_id)
        ).all()
    )
    dept_payroll = dict(
        db.execute(
            select(Employee.department_id, func.coalesce(func.sum(Payroll.gross_salary), 0))
            .select_from(Payroll)
            .join(Employee, Employee.id == Payroll.employee_id)
            .where(
                Payroll.company_id == company_id,
                Payroll.status.in_(["APPROVED", "PAID"]),
            )
            .group_by(Employee.department_id)
        ).all()
    )
    department_performance = [
        DepartmentPerformancePoint(
            department=d.name,
            employees=int(emp_counts.get(d.id, 0)),
            expenses=_to_dec(dept_expenses.get(d.id, 0)),
            payroll=_to_dec(dept_payroll.get(d.id, 0)),
        )
        for d in depts
    ]

    # Top-selling products
    top_prod_rows = db.execute(
        select(
            Product.id,
            Product.name,
            Product.sku,
            func.coalesce(func.sum(InvoiceItem.quantity), 0).label("qty"),
            func.coalesce(func.sum(InvoiceItem.line_total), 0).label("rev"),
        )
        .select_from(InvoiceItem)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .join(Product, Product.id == InvoiceItem.product_id)
        .where(
            Invoice.company_id == company_id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "POSTED",
            Invoice.invoice_date >= range_start,
            Invoice.invoice_date <= range_end,
        )
        .group_by(Product.id, Product.name, Product.sku)
        .order_by(func.sum(InvoiceItem.line_total).desc())
        .limit(5)
    ).all()
    top_selling_products = [
        TopSellingProductPoint(
            product_id=pid,
            product_name=pname,
            sku=sku,
            quantity_sold=Decimal(str(qty or "0")).quantize(Decimal("0.01")),
            revenue=_to_dec(rev),
        )
        for pid, pname, sku, qty, rev in top_prod_rows
    ]

    # Recent transactions (merged Invoices, Purchase Bills, Expenses, Payments)
    tx_items: list[RecentTransactionItem] = []

    inv_rows = db.execute(
        select(Invoice.id, Invoice.invoice_number, Customer.name, Invoice.invoice_date, Invoice.grand_total, Invoice.payment_status)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(Invoice.company_id == company_id, Invoice.deleted_at.is_(None))
        .order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
        .limit(5)
    ).all()
    for iid, num, cname, dt, amt, st in inv_rows:
        tx_items.append(
            RecentTransactionItem(
                id=f"INV-{iid}",
                tx_type="Sales Invoice",
                reference=num,
                party=cname,
                tx_date=dt,
                amount=_to_dec(amt),
                status=st,
            )
        )

    bill_rows = db.execute(
        select(PurchaseInvoice.id, PurchaseInvoice.bill_number, Supplier.name, PurchaseInvoice.bill_date, PurchaseInvoice.grand_total, PurchaseInvoice.payment_status)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(PurchaseInvoice.company_id == company_id, PurchaseInvoice.deleted_at.is_(None))
        .order_by(PurchaseInvoice.bill_date.desc(), PurchaseInvoice.id.desc())
        .limit(5)
    ).all()
    for bid, num, sname, dt, amt, st in bill_rows:
        tx_items.append(
            RecentTransactionItem(
                id=f"BILL-{bid}",
                tx_type="Purchase Bill",
                reference=num,
                party=sname,
                tx_date=dt,
                amount=_to_dec(amt),
                status=st,
            )
        )

    exp_rows = db.execute(
        select(Expense.id, Expense.expense_number, Expense.vendor_name, Expense.expense_date, Expense.total_amount, Expense.status)
        .where(Expense.company_id == company_id, Expense.deleted_at.is_(None))
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .limit(5)
    ).all()
    for eid, num, vname, dt, amt, st in exp_rows:
        tx_items.append(
            RecentTransactionItem(
                id=f"EXP-{eid}",
                tx_type="Expense",
                reference=num,
                party=vname or "Internal Expense",
                tx_date=dt,
                amount=_to_dec(amt),
                status=st,
            )
        )

    pay_rows = db.execute(
        select(Payment.id, Payment.payment_number, Payment.party_type, Payment.payment_date, Payment.amount, Payment.status)
        .where(Payment.company_id == company_id)
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
        .limit(5)
    ).all()
    for pid, num, ptype, dt, amt, st in pay_rows:
        tx_items.append(
            RecentTransactionItem(
                id=f"PAY-{pid}",
                tx_type="Payment",
                reference=num,
                party=ptype.title(),
                tx_date=dt,
                amount=_to_dec(amt),
                status=st,
            )
        )

    tx_items.sort(key=lambda item: item.tx_date, reverse=True)
    recent_transactions = tx_items[:10]

    # Recent audit activities
    act_rows = db.execute(
        select(AuditLog.id, AuditLog.action, AuditLog.module, User.full_name, AuditLog.created_at)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.company_id == company_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(10)
    ).all()
    recent_activities = [
        RecentActivityItem(
            id=aid,
            action=act,
            module=mod,
            actor_name=uname or "System",
            created_at=ts,
        )
        for aid, act, mod, uname, ts in act_rows
    ]

    return DashboardResponse(
        filter_preset=preset,
        start_date=range_start,
        end_date=range_end,
        kpis=kpis,
        monthly_series=monthly_series,
        expense_analysis=expense_analysis,
        department_performance=department_performance,
        top_selling_products=top_selling_products,
        recent_transactions=recent_transactions,
        recent_activities=recent_activities,
    )


def global_erp_search(db: Session, *, ctx: AuthContext, query: str) -> list[dict]:
    """Search live company-isolated records across permitted ERP modules."""
    q = query.strip()
    if len(q) < 2:
        return []
    like = f"%{q}%"
    results: list[dict] = []

    if ctx.has_permission("customers", "view"):
        for c in db.scalars(
            select(Customer)
            .where(
                Customer.company_id == ctx.company_id,
                Customer.deleted_at.is_(None),
                or_(Customer.name.ilike(like), Customer.customer_code.ilike(like), Customer.mobile.ilike(like)),
            )
            .limit(4)
        ).all():
            results.append({"type": "Customer", "label": c.name, "subtitle": f"{c.customer_code} · {c.city or '-'}", "path": "/customers", "module": "customers"})

    if ctx.has_permission("suppliers", "view"):
        for s in db.scalars(
            select(Supplier)
            .where(
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
                or_(Supplier.name.ilike(like), Supplier.supplier_code.ilike(like)),
            )
            .limit(4)
        ).all():
            results.append({"type": "Supplier", "label": s.name, "subtitle": f"{s.supplier_code} · {s.payment_terms}", "path": "/suppliers", "module": "suppliers"})

    if ctx.has_permission("products", "view"):
        for p in db.scalars(
            select(Product)
            .where(
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
                or_(Product.name.ilike(like), Product.sku.ilike(like), Product.barcode.ilike(like)),
            )
            .limit(4)
        ).all():
            results.append({"type": "Product", "label": p.name, "subtitle": f"SKU {p.sku} · {p.selling_price}", "path": "/products", "module": "products"})

    if ctx.has_permission("sales", "view"):
        for inv in db.scalars(
            select(Invoice)
            .where(Invoice.company_id == ctx.company_id, Invoice.deleted_at.is_(None), Invoice.invoice_number.ilike(like))
            .limit(4)
        ).all():
            results.append({"type": "Invoice", "label": inv.invoice_number, "subtitle": f"{inv.invoice_date} · Total {inv.grand_total}", "path": "/sales", "module": "sales"})

    if ctx.has_permission("purchases", "view"):
        for po in db.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.company_id == ctx.company_id, PurchaseOrder.deleted_at.is_(None), PurchaseOrder.po_number.ilike(like))
            .limit(4)
        ).all():
            results.append({"type": "Purchase Order", "label": po.po_number, "subtitle": f"{po.po_date} · Total {po.total_amount}", "path": "/purchases", "module": "purchases"})

    if ctx.has_permission("employees", "view"):
        for emp in db.scalars(
            select(Employee)
            .where(
                Employee.company_id == ctx.company_id,
                Employee.deleted_at.is_(None),
                or_(Employee.full_name.ilike(like), Employee.employee_code.ilike(like)),
            )
            .limit(4)
        ).all():
            results.append({"type": "Employee", "label": emp.full_name, "subtitle": f"{emp.employee_code} · {emp.employment_status}", "path": "/employees", "module": "employees"})

    if ctx.has_permission("expenses", "view"):
        for exp in db.scalars(
            select(Expense)
            .where(
                Expense.company_id == ctx.company_id,
                Expense.deleted_at.is_(None),
                or_(Expense.expense_number.ilike(like), Expense.vendor_name.ilike(like)),
            )
            .limit(4)
        ).all():
            results.append({"type": "Expense", "label": exp.expense_number, "subtitle": f"{exp.vendor_name or '-'} · {exp.total_amount}", "path": "/expenses", "module": "expenses"})

    return results[:20]
