from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from fastapi import status
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.accounting import Expense, ExpenseCategory
from app.models.hr import Attendance, Department, Designation, Employee, EmployeePerformance, Payroll
from app.models.inventory import Product, ProductCategory, Unit, WarehouseStock
from app.models.parties import Customer, Supplier
from app.models.purchases import PurchaseInvoice, PurchaseInvoiceItem
from app.models.sales import Invoice, InvoiceItem
from app.services.accounting_service import (
    generate_balance_sheet,
    generate_profit_and_loss,
    generate_trial_balance,
)

ReportType = Literal[
    "sales",
    "purchases",
    "inventory",
    "customers",
    "suppliers",
    "accounting",
    "expenses",
    "hr",
    "payroll",
    "profitability",
]


def _d(val) -> Decimal:
    return Decimal(str(val or "0.00")).quantize(Decimal("0.01"))


def _sort_and_search(
    rows: list[dict],
    *,
    search: Optional[str],
    sort_by: Optional[str],
    sort_dir: str,
) -> list[dict]:
    filtered = rows
    if search and search.strip():
        needle = search.strip().lower()
        filtered = [
            r for r in rows if any(needle in str(v).lower() for v in r.values() if v is not None)
        ]

    if sort_by and filtered and sort_by in filtered[0]:
        def _key(row: dict):
            val = row.get(sort_by)
            try:
                return (0, float(val))
            except (TypeError, ValueError):
                return (1, str(val or "").lower())

        filtered = sorted(filtered, key=_key, reverse=(sort_dir.lower() == "desc"))
    return filtered


def get_report_filter_metadata(db: Session, *, company_id: int) -> dict:
    depts = db.execute(
        select(Department.id, Department.name)
        .where(Department.company_id == company_id, Department.deleted_at.is_(None))
        .order_by(Department.name.asc())
    ).all()
    prod_cats = db.execute(
        select(ProductCategory.id, ProductCategory.name)
        .where(ProductCategory.company_id == company_id, ProductCategory.deleted_at.is_(None))
        .order_by(ProductCategory.name.asc())
    ).all()
    exp_cats = db.execute(
        select(ExpenseCategory.id, ExpenseCategory.name)
        .where(ExpenseCategory.company_id == company_id, ExpenseCategory.deleted_at.is_(None))
        .order_by(ExpenseCategory.name.asc())
    ).all()
    return {
        "departments": [{"id": d_id, "name": name} for d_id, name in depts],
        "product_categories": [{"id": c_id, "name": name} for c_id, name in prod_cats],
        "expense_categories": [{"id": c_id, "name": name} for c_id, name in exp_cats],
    }


def _report_sales(db: Session, company_id: int, start_date: date, end_date: date, _dept: Optional[int], category_id: Optional[int]) -> dict:
    stmt = (
        select(Invoice, Customer.name)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(
            Invoice.company_id == company_id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "POSTED",
            Invoice.invoice_date >= start_date,
            Invoice.invoice_date <= end_date,
        )
    )
    if category_id:
        stmt = stmt.where(
            exists(
                select(InvoiceItem.id)
                .join(Product, Product.id == InvoiceItem.product_id)
                .where(InvoiceItem.invoice_id == Invoice.id, Product.category_id == category_id)
            )
        )
    raw = db.execute(stmt.order_by(Invoice.invoice_date.desc(), Invoice.id.desc())).all()

    rows = []
    trend_map: dict[str, dict] = {}
    status_map: dict[str, Decimal] = {}
    total_taxable = Decimal("0.00")
    total_gst = Decimal("0.00")
    total_gross = Decimal("0.00")

    for inv, cname in raw:
        taxable = _d(inv.subtotal) - _d(inv.discount_amount)
        gst = _d(inv.cgst_amount) + _d(inv.sgst_amount) + _d(inv.igst_amount)
        gross = _d(inv.grand_total)
        total_taxable += taxable
        total_gst += gst
        total_gross += gross

        rows.append(
            {
                "invoice_number": inv.invoice_number,
                "invoice_date": inv.invoice_date.isoformat(),
                "customer_name": cname,
                "supply_type": inv.supply_type,
                "taxable_amount": float(taxable),
                "gst_amount": float(gst),
                "grand_total": float(gross),
                "paid_amount": float(_d(inv.paid_amount)),
                "balance_due": float(_d(inv.balance_due)),
                "payment_status": inv.payment_status,
            }
        )
        d_key = inv.invoice_date.isoformat()
        bucket = trend_map.setdefault(d_key, {"label": d_key, "primary": 0.0, "secondary": 0.0})
        bucket["primary"] = round(bucket["primary"] + float(gross), 2)
        bucket["secondary"] = round(bucket["secondary"] + float(taxable), 2)
        status_map[inv.payment_status] = status_map.get(inv.payment_status, Decimal("0.00")) + gross

    trend = sorted(trend_map.values(), key=lambda x: x["label"])
    pie = [{"name": k, "value": float(v)} for k, v in status_map.items()]

    return {
        "title": "Sales Analytics Report",
        "kpis": [
            {"label": "Invoices Count", "value": len(rows), "is_currency": False},
            {"label": "Taxable Sales", "value": float(total_taxable), "is_currency": True},
            {"label": "Output GST", "value": float(total_gst), "is_currency": True},
            {"label": "Gross Sales", "value": float(total_gross), "is_currency": True},
        ],
        "columns": [
            {"key": "invoice_number", "label": "Invoice #", "type": "text"},
            {"key": "invoice_date", "label": "Date", "type": "text"},
            {"key": "customer_name", "label": "Customer", "type": "text"},
            {"key": "supply_type", "label": "Supply Type", "type": "text"},
            {"key": "taxable_amount", "label": "Taxable", "type": "currency"},
            {"key": "gst_amount", "label": "GST", "type": "currency"},
            {"key": "grand_total", "label": "Grand Total", "type": "currency"},
            {"key": "balance_due", "label": "Balance Due", "type": "currency"},
            {"key": "payment_status", "label": "Status", "type": "text"},
        ],
        "rows": rows,
        "charts": {"bar_data": trend, "line_data": trend, "area_data": trend, "pie_data": pie, "donut_data": pie},
    }


def _report_purchases(db: Session, company_id: int, start_date: date, end_date: date, _dept: Optional[int], category_id: Optional[int]) -> dict:
    stmt = (
        select(PurchaseInvoice, Supplier.name)
        .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
        .where(
            PurchaseInvoice.company_id == company_id,
            PurchaseInvoice.deleted_at.is_(None),
            PurchaseInvoice.status == "POSTED",
            PurchaseInvoice.bill_date >= start_date,
            PurchaseInvoice.bill_date <= end_date,
        )
    )
    if category_id:
        stmt = stmt.where(
            exists(
                select(PurchaseInvoiceItem.id)
                .join(Product, Product.id == PurchaseInvoiceItem.product_id)
                .where(PurchaseInvoiceItem.purchase_invoice_id == PurchaseInvoice.id, Product.category_id == category_id)
            )
        )
    raw = db.execute(stmt.order_by(PurchaseInvoice.bill_date.desc(), PurchaseInvoice.id.desc())).all()

    rows = []
    trend_map: dict[str, dict] = {}
    status_map: dict[str, Decimal] = {}
    total_taxable = Decimal("0.00")
    total_gst = Decimal("0.00")
    total_gross = Decimal("0.00")

    for bill, sname in raw:
        taxable = _d(bill.subtotal) - _d(bill.discount_amount)
        gst = _d(bill.cgst_amount) + _d(bill.sgst_amount) + _d(bill.igst_amount)
        gross = _d(bill.grand_total)
        total_taxable += taxable
        total_gst += gst
        total_gross += gross

        rows.append(
            {
                "bill_number": bill.bill_number,
                "bill_date": bill.bill_date.isoformat(),
                "supplier_name": sname,
                "taxable_amount": float(taxable),
                "gst_amount": float(gst),
                "grand_total": float(gross),
                "paid_amount": float(_d(bill.paid_amount)),
                "balance_due": float(_d(bill.balance_due)),
                "payment_status": bill.payment_status,
            }
        )
        d_key = bill.bill_date.isoformat()
        bucket = trend_map.setdefault(d_key, {"label": d_key, "primary": 0.0, "secondary": 0.0})
        bucket["primary"] = round(bucket["primary"] + float(gross), 2)
        bucket["secondary"] = round(bucket["secondary"] + float(taxable), 2)
        status_map[bill.payment_status] = status_map.get(bill.payment_status, Decimal("0.00")) + gross

    trend = sorted(trend_map.values(), key=lambda x: x["label"])
    pie = [{"name": k, "value": float(v)} for k, v in status_map.items()]
    return {
        "title": "Purchase & Procurement Report",
        "kpis": [
            {"label": "Purchase Bills", "value": len(rows), "is_currency": False},
            {"label": "Taxable Value", "value": float(total_taxable), "is_currency": True},
            {"label": "Input GST", "value": float(total_gst), "is_currency": True},
            {"label": "Gross Purchases", "value": float(total_gross), "is_currency": True},
        ],
        "columns": [
            {"key": "bill_number", "label": "Bill #", "type": "text"},
            {"key": "bill_date", "label": "Date", "type": "text"},
            {"key": "supplier_name", "label": "Supplier", "type": "text"},
            {"key": "taxable_amount", "label": "Taxable", "type": "currency"},
            {"key": "gst_amount", "label": "Input GST", "type": "currency"},
            {"key": "grand_total", "label": "Grand Total", "type": "currency"},
            {"key": "balance_due", "label": "Payable Due", "type": "currency"},
            {"key": "payment_status", "label": "Status", "type": "text"},
        ],
        "rows": rows,
        "charts": {"bar_data": trend, "line_data": trend, "area_data": trend, "pie_data": pie, "donut_data": pie},
    }


def _report_inventory(db: Session, company_id: int, _s: date, _e: date, _dept: Optional[int], category_id: Optional[int]) -> dict:
    stock_sub = (
        select(
            WarehouseStock.product_id.label("pid"),
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0).label("qty"),
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand * WarehouseStock.average_cost), 0).label("val"),
        )
        .where(WarehouseStock.company_id == company_id)
        .group_by(WarehouseStock.product_id)
        .subquery()
    )
    stmt = (
        select(
            Product,
            func.coalesce(ProductCategory.name, "Uncategorized"),
            func.coalesce(Unit.short_name, "PCS"),
            func.coalesce(stock_sub.c.qty, 0),
            func.coalesce(stock_sub.c.val, 0),
        )
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(Unit, Unit.id == Product.unit_id)
        .outerjoin(stock_sub, stock_sub.c.pid == Product.id)
        .where(Product.company_id == company_id, Product.deleted_at.is_(None))
    )
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)

    raw = db.execute(stmt.order_by(Product.name.asc())).all()
    rows = []
    cat_val: dict[str, Decimal] = {}
    total_qty = Decimal("0.00")
    total_val = Decimal("0.00")
    low_count = 0

    for prod, cname, uname, qty, val in raw:
        q_dec = _d(qty)
        v_dec = _d(val)
        is_low = prod.min_stock_level > 0 and q_dec <= Decimal(str(prod.min_stock_level))
        if is_low:
            low_count += 1
        total_qty += q_dec
        total_val += v_dec
        cat_val[cname] = cat_val.get(cname, Decimal("0.00")) + v_dec
        avg_cost = (v_dec / q_dec).quantize(Decimal("0.01")) if q_dec > 0 else _d(prod.purchase_price)

        rows.append(
            {
                "sku": prod.sku,
                "product_name": prod.name,
                "category_name": cname,
                "unit": uname,
                "stock_qty": float(q_dec),
                "min_stock": float(_d(prod.min_stock_level)),
                "avg_cost": float(avg_cost),
                "valuation": float(v_dec),
                "stock_alert": "LOW STOCK" if is_low else "OK",
            }
        )

    bars = [{"label": k, "primary": float(v), "secondary": float(v)} for k, v in cat_val.items()]
    pie = [{"name": k, "value": float(v)} for k, v in cat_val.items()]
    return {
        "title": "Inventory & Stock Valuation Report",
        "kpis": [
            {"label": "Catalog Items", "value": len(rows), "is_currency": False},
            {"label": "Total Stock Units", "value": float(total_qty), "is_currency": False},
            {"label": "Total Valuation", "value": float(total_val), "is_currency": True},
            {"label": "Low Stock Alerts", "value": low_count, "is_currency": False},
        ],
        "columns": [
            {"key": "sku", "label": "SKU", "type": "text"},
            {"key": "product_name", "label": "Product", "type": "text"},
            {"key": "category_name", "label": "Category", "type": "text"},
            {"key": "unit", "label": "Unit", "type": "text"},
            {"key": "stock_qty", "label": "Qty On Hand", "type": "number"},
            {"key": "avg_cost", "label": "Avg Cost", "type": "currency"},
            {"key": "valuation", "label": "Valuation", "type": "currency"},
            {"key": "stock_alert", "label": "Health", "type": "text"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_customers(db: Session, company_id: int, start_date: date, end_date: date, _d1: Optional[int], _c1: Optional[int]) -> dict:
    inv_sub = (
        select(
            Invoice.customer_id.label("cid"),
            func.count(Invoice.id).label("cnt"),
            func.coalesce(func.sum(Invoice.grand_total), 0).label("billed"),
            func.coalesce(func.sum(Invoice.paid_amount), 0).label("paid"),
        )
        .where(
            Invoice.company_id == company_id,
            Invoice.deleted_at.is_(None),
            Invoice.status == "POSTED",
            Invoice.invoice_date >= start_date,
            Invoice.invoice_date <= end_date,
        )
        .group_by(Invoice.customer_id)
        .subquery()
    )
    raw = db.execute(
        select(Customer, func.coalesce(inv_sub.c.cnt, 0), func.coalesce(inv_sub.c.billed, 0), func.coalesce(inv_sub.c.paid, 0))
        .outerjoin(inv_sub, inv_sub.c.cid == Customer.id)
        .where(Customer.company_id == company_id, Customer.deleted_at.is_(None))
        .order_by(func.coalesce(inv_sub.c.billed, 0).desc())
    ).all()

    rows = []
    tot_billed = Decimal("0.00")
    tot_paid = Decimal("0.00")
    tot_out = Decimal("0.00")
    for c, cnt, billed, paid in raw:
        b = _d(billed)
        p = _d(paid)
        bal = _d(c.current_balance)
        tot_billed += b
        tot_paid += p
        tot_out += bal
        rows.append(
            {
                "customer_code": c.customer_code,
                "customer_name": c.name,
                "city_state": f"{c.city or '-'}, {c.state or '-'}",
                "gst_number": c.gst_number or "Unregistered",
                "invoices_count": int(cnt or 0),
                "total_billed": float(b),
                "total_collected": float(p),
                "outstanding_balance": float(bal),
            }
        )
    bars = [{"label": r["customer_name"][:18], "primary": r["total_billed"], "secondary": r["outstanding_balance"]} for r in rows[:8]]
    pie = [{"name": "Collected", "value": float(tot_paid)}, {"name": "Receivable Balance", "value": float(tot_out)}]
    return {
        "title": "Customer Sales & Receivables Report",
        "kpis": [
            {"label": "Customers", "value": len(rows), "is_currency": False},
            {"label": "Total Billed", "value": float(tot_billed), "is_currency": True},
            {"label": "Collected", "value": float(tot_paid), "is_currency": True},
            {"label": "Outstanding AR", "value": float(tot_out), "is_currency": True},
        ],
        "columns": [
            {"key": "customer_code", "label": "Code", "type": "text"},
            {"key": "customer_name", "label": "Customer", "type": "text"},
            {"key": "city_state", "label": "Location", "type": "text"},
            {"key": "gst_number", "label": "GSTIN", "type": "text"},
            {"key": "invoices_count", "label": "Invoices", "type": "number"},
            {"key": "total_billed", "label": "Billed", "type": "currency"},
            {"key": "total_collected", "label": "Collected", "type": "currency"},
            {"key": "outstanding_balance", "label": "Balance", "type": "currency"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_suppliers(db: Session, company_id: int, start_date: date, end_date: date, _d1: Optional[int], _c1: Optional[int]) -> dict:
    bill_sub = (
        select(
            PurchaseInvoice.supplier_id.label("sid"),
            func.count(PurchaseInvoice.id).label("cnt"),
            func.coalesce(func.sum(PurchaseInvoice.grand_total), 0).label("billed"),
            func.coalesce(func.sum(PurchaseInvoice.paid_amount), 0).label("paid"),
        )
        .where(
            PurchaseInvoice.company_id == company_id,
            PurchaseInvoice.deleted_at.is_(None),
            PurchaseInvoice.status == "POSTED",
            PurchaseInvoice.bill_date >= start_date,
            PurchaseInvoice.bill_date <= end_date,
        )
        .group_by(PurchaseInvoice.supplier_id)
        .subquery()
    )
    raw = db.execute(
        select(Supplier, func.coalesce(bill_sub.c.cnt, 0), func.coalesce(bill_sub.c.billed, 0), func.coalesce(bill_sub.c.paid, 0))
        .outerjoin(bill_sub, bill_sub.c.sid == Supplier.id)
        .where(Supplier.company_id == company_id, Supplier.deleted_at.is_(None))
        .order_by(func.coalesce(bill_sub.c.billed, 0).desc())
    ).all()

    rows = []
    tot_billed = Decimal("0.00")
    tot_paid = Decimal("0.00")
    tot_pay = Decimal("0.00")
    for s, cnt, billed, paid in raw:
        b = _d(billed)
        p = _d(paid)
        bal = _d(s.current_balance)
        tot_billed += b
        tot_paid += p
        tot_pay += bal
        rows.append(
            {
                "supplier_code": s.supplier_code,
                "supplier_name": s.name,
                "payment_terms": s.payment_terms,
                "gst_number": s.gst_number or "Unregistered",
                "bills_count": int(cnt or 0),
                "total_purchased": float(b),
                "total_paid": float(p),
                "payable_balance": float(bal),
            }
        )
    bars = [{"label": r["supplier_name"][:18], "primary": r["total_purchased"], "secondary": r["payable_balance"]} for r in rows[:8]]
    pie = [{"name": "Paid", "value": float(tot_paid)}, {"name": "Payable Balance", "value": float(tot_pay)}]
    return {
        "title": "Supplier Procurement & Payables Report",
        "kpis": [
            {"label": "Suppliers", "value": len(rows), "is_currency": False},
            {"label": "Total Purchased", "value": float(tot_billed), "is_currency": True},
            {"label": "Paid Out", "value": float(tot_paid), "is_currency": True},
            {"label": "Outstanding AP", "value": float(tot_pay), "is_currency": True},
        ],
        "columns": [
            {"key": "supplier_code", "label": "Code", "type": "text"},
            {"key": "supplier_name", "label": "Supplier", "type": "text"},
            {"key": "payment_terms", "label": "Terms", "type": "text"},
            {"key": "gst_number", "label": "GSTIN", "type": "text"},
            {"key": "bills_count", "label": "Bills", "type": "number"},
            {"key": "total_purchased", "label": "Purchased", "type": "currency"},
            {"key": "total_paid", "label": "Paid", "type": "currency"},
            {"key": "payable_balance", "label": "Payable", "type": "currency"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_accounting(db: Session, company_id: int, start_date: date, end_date: date, _d1: Optional[int], _c1: Optional[int]) -> dict:
    tb = generate_trial_balance(db, company_id=company_id, as_of_date=end_date)
    pl = generate_profit_and_loss(db, company_id=company_id, start_date=start_date, end_date=end_date)
    bs = generate_balance_sheet(db, company_id=company_id, as_of_date=end_date)

    rows = [
        {
            "account_code": r["code"],
            "account_name": r["name"],
            "account_type": r["account_type"],
            "debit_balance": float(r["debit_balance"]),
            "credit_balance": float(r["credit_balance"]),
        }
        for r in tb["rows"]
    ]
    by_type: dict[str, float] = {}
    for r in tb["rows"]:
        val = float(r["debit_balance"]) + float(r["credit_balance"])
        by_type[r["account_type"]] = round(by_type.get(r["account_type"], 0.0) + val, 2)

    bars = [{"label": k, "primary": v, "secondary": v} for k, v in by_type.items()]
    pie = [{"name": k, "value": v} for k, v in by_type.items() if v > 0]
    return {
        "title": "Accounting & Trial Balance Report",
        "kpis": [
            {"label": "Trial Debit", "value": float(tb["total_debit"]), "is_currency": True},
            {"label": "Trial Credit", "value": float(tb["total_credit"]), "is_currency": True},
            {"label": "Total Assets", "value": float(bs["total_assets"]), "is_currency": True},
            {"label": "Period Net Profit", "value": float(pl["net_profit"]), "is_currency": True},
        ],
        "columns": [
            {"key": "account_code", "label": "Code", "type": "text"},
            {"key": "account_name", "label": "Account", "type": "text"},
            {"key": "account_type", "label": "Type", "type": "text"},
            {"key": "debit_balance", "label": "Debit", "type": "currency"},
            {"key": "credit_balance", "label": "Credit", "type": "currency"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_expenses(db: Session, company_id: int, start_date: date, end_date: date, department_id: Optional[int], category_id: Optional[int]) -> dict:
    stmt = (
        select(Expense, ExpenseCategory.name, func.coalesce(Department.name, "Unassigned"))
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .outerjoin(Department, Department.id == Expense.department_id)
        .where(
            Expense.company_id == company_id,
            Expense.deleted_at.is_(None),
            Expense.status.in_(["APPROVED", "PAID"]),
            Expense.expense_date >= start_date,
            Expense.expense_date <= end_date,
        )
    )
    if department_id:
        stmt = stmt.where(Expense.department_id == department_id)
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)

    raw = db.execute(stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())).all()
    rows = []
    trend_map: dict[str, dict] = {}
    cat_map: dict[str, float] = {}
    tot_base = Decimal("0.00")
    tot_gst = Decimal("0.00")
    tot_amt = Decimal("0.00")

    for e, cname, dname in raw:
        amt = _d(e.amount)
        gst = _d(e.gst_amount)
        tot = _d(e.total_amount)
        tot_base += amt
        tot_gst += gst
        tot_amt += tot
        rows.append(
            {
                "expense_number": e.expense_number,
                "expense_date": e.expense_date.isoformat(),
                "category_name": cname,
                "department_name": dname,
                "vendor_name": e.vendor_name or "-",
                "amount": float(amt),
                "gst_amount": float(gst),
                "total_amount": float(tot),
                "status": e.status,
            }
        )
        d_key = e.expense_date.isoformat()
        b = trend_map.setdefault(d_key, {"label": d_key, "primary": 0.0, "secondary": 0.0})
        b["primary"] = round(b["primary"] + float(tot), 2)
        b["secondary"] = round(b["secondary"] + float(amt), 2)
        cat_map[cname] = round(cat_map.get(cname, 0.0) + float(tot), 2)

    trend = sorted(trend_map.values(), key=lambda x: x["label"])
    pie = [{"name": k, "value": v} for k, v in cat_map.items()]
    return {
        "title": "Expense Analysis Report",
        "kpis": [
            {"label": "Expense Entries", "value": len(rows), "is_currency": False},
            {"label": "Base Spend", "value": float(tot_base), "is_currency": True},
            {"label": "Input GST", "value": float(tot_gst), "is_currency": True},
            {"label": "Total Expenses", "value": float(tot_amt), "is_currency": True},
        ],
        "columns": [
            {"key": "expense_number", "label": "Expense #", "type": "text"},
            {"key": "expense_date", "label": "Date", "type": "text"},
            {"key": "category_name", "label": "Category", "type": "text"},
            {"key": "department_name", "label": "Department", "type": "text"},
            {"key": "vendor_name", "label": "Vendor", "type": "text"},
            {"key": "amount", "label": "Base", "type": "currency"},
            {"key": "total_amount", "label": "Total", "type": "currency"},
            {"key": "status", "label": "Status", "type": "text"},
        ],
        "rows": rows,
        "charts": {"bar_data": trend, "line_data": trend, "area_data": trend, "pie_data": pie, "donut_data": pie},
    }


def _report_hr(db: Session, company_id: int, start_date: date, end_date: date, department_id: Optional[int], _c: Optional[int]) -> dict:
    stmt = (
        select(Employee, func.coalesce(Department.name, "Unassigned"), func.coalesce(Designation.title, "-"))
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Designation, Designation.id == Employee.designation_id)
        .where(Employee.company_id == company_id, Employee.deleted_at.is_(None))
    )
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    emps = db.execute(stmt.order_by(Employee.employee_code.asc())).all()

    att_stats = {}
    for eid, st, cnt, ot in db.execute(
        select(
            Attendance.employee_id,
            Attendance.status,
            func.count(Attendance.id),
            func.coalesce(func.sum(Attendance.overtime_hours), 0),
        )
        .where(
            Attendance.company_id == company_id,
            Attendance.attendance_date >= start_date,
            Attendance.attendance_date <= end_date,
        )
        .group_by(Attendance.employee_id, Attendance.status)
    ).all():
        rec = att_stats.setdefault(eid, {"PRESENT": 0, "ABSENT": 0, "OT": 0.0})
        if st == "PRESENT":
            rec["PRESENT"] += int(cnt)
        elif st == "ABSENT":
            rec["ABSENT"] += int(cnt)
        rec["OT"] = round(rec["OT"] + float(ot or 0), 2)

    perf_map = dict(
        db.execute(
            select(EmployeePerformance.employee_id, func.avg(EmployeePerformance.rating))
            .where(EmployeePerformance.company_id == company_id)
            .group_by(EmployeePerformance.employee_id)
        ).all()
    )

    rows = []
    dept_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    tot_pres = 0
    tot_abs = 0
    tot_ot = 0.0

    for emp, dname, desig in emps:
        st = att_stats.get(emp.id, {"PRESENT": 0, "ABSENT": 0, "OT": 0.0})
        tot_pres += st["PRESENT"]
        tot_abs += st["ABSENT"]
        tot_ot += st["OT"]
        dept_counts[dname] = dept_counts.get(dname, 0) + 1
        status_counts[emp.employment_status] = status_counts.get(emp.employment_status, 0) + 1
        rows.append(
            {
                "employee_code": emp.employee_code,
                "full_name": emp.full_name,
                "department_name": dname,
                "designation_title": desig,
                "employment_status": emp.employment_status,
                "present_days": st["PRESENT"],
                "absent_days": st["ABSENT"],
                "overtime_hours": st["OT"],
                "avg_rating": round(float(perf_map.get(emp.id) or 0), 2),
            }
        )

    bars = [{"label": k, "primary": float(v), "secondary": float(v)} for k, v in dept_counts.items()]
    pie = [{"name": k, "value": float(v)} for k, v in status_counts.items()]
    return {
        "title": "Human Resources & Attendance Report",
        "kpis": [
            {"label": "Headcount", "value": len(rows), "is_currency": False},
            {"label": "Present Logs", "value": tot_pres, "is_currency": False},
            {"label": "Absent Logs", "value": tot_abs, "is_currency": False},
            {"label": "Overtime Hrs", "value": round(tot_ot, 2), "is_currency": False},
        ],
        "columns": [
            {"key": "employee_code", "label": "Code", "type": "text"},
            {"key": "full_name", "label": "Employee", "type": "text"},
            {"key": "department_name", "label": "Department", "type": "text"},
            {"key": "designation_title", "label": "Designation", "type": "text"},
            {"key": "present_days", "label": "Present", "type": "number"},
            {"key": "absent_days", "label": "Absent", "type": "number"},
            {"key": "overtime_hours", "label": "OT Hrs", "type": "number"},
            {"key": "avg_rating", "label": "Rating", "type": "number"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_payroll(db: Session, company_id: int, start_date: date, end_date: date, department_id: Optional[int], _c: Optional[int]) -> dict:
    ym_start = start_date.year * 100 + start_date.month
    ym_end = end_date.year * 100 + end_date.month
    stmt = (
        select(Payroll, Employee.employee_code, Employee.full_name, func.coalesce(Department.name, "Unassigned"))
        .join(Employee, Employee.id == Payroll.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(
            Payroll.company_id == company_id,
            (Payroll.pay_year * 100 + Payroll.pay_month) >= ym_start,
            (Payroll.pay_year * 100 + Payroll.pay_month) <= ym_end,
        )
    )
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    raw = db.execute(stmt.order_by(Payroll.pay_year.desc(), Payroll.pay_month.desc(), Payroll.id.desc())).all()

    rows = []
    dept_gross: dict[str, dict] = {}
    status_net: dict[str, float] = {}
    tot_gross = Decimal("0.00")
    tot_ded = Decimal("0.00")
    tot_net = Decimal("0.00")

    for p, ecode, ename, dname in raw:
        g = _d(p.gross_salary)
        d = _d(p.deductions_total)
        n = _d(p.net_salary)
        tot_gross += g
        tot_ded += d
        tot_net += n
        rows.append(
            {
                "payroll_number": p.payroll_number,
                "period": f"{p.pay_month:02d}/{p.pay_year}",
                "employee": f"{ecode} · {ename}",
                "department_name": dname,
                "lop_days": float(_d(p.lop_days)),
                "gross_salary": float(g),
                "deductions_total": float(d),
                "net_salary": float(n),
                "status": p.status,
            }
        )
        b = dept_gross.setdefault(dname, {"label": dname, "primary": 0.0, "secondary": 0.0})
        b["primary"] = round(b["primary"] + float(g), 2)
        b["secondary"] = round(b["secondary"] + float(n), 2)
        status_net[p.status] = round(status_net.get(p.status, 0.0) + float(n), 2)

    bars = list(dept_gross.values())
    pie = [{"name": k, "value": v} for k, v in status_net.items()]
    return {
        "title": "Payroll Register & Cost Report",
        "kpis": [
            {"label": "Payroll Runs", "value": len(rows), "is_currency": False},
            {"label": "Total Gross", "value": float(tot_gross), "is_currency": True},
            {"label": "Total Deductions", "value": float(tot_ded), "is_currency": True},
            {"label": "Total Net Pay", "value": float(tot_net), "is_currency": True},
        ],
        "columns": [
            {"key": "payroll_number", "label": "Payroll #", "type": "text"},
            {"key": "period", "label": "Period", "type": "text"},
            {"key": "employee", "label": "Employee", "type": "text"},
            {"key": "department_name", "label": "Department", "type": "text"},
            {"key": "lop_days", "label": "LOP", "type": "number"},
            {"key": "gross_salary", "label": "Gross", "type": "currency"},
            {"key": "deductions_total", "label": "Deductions", "type": "currency"},
            {"key": "net_salary", "label": "Net Pay", "type": "currency"},
            {"key": "status", "label": "Status", "type": "text"},
        ],
        "rows": rows,
        "charts": {"bar_data": bars, "line_data": bars, "area_data": bars, "pie_data": pie, "donut_data": pie},
    }


def _report_profitability(db: Session, company_id: int, start_date: date, end_date: date, _d1: Optional[int], _c1: Optional[int]) -> dict:
    pl = generate_profit_and_loss(db, company_id=company_id, start_date=start_date, end_date=end_date)

    rev_ym = {
        f"{int(y)}-{int(m):02d}": _d(val)
        for y, m, val in db.execute(
            select(
                func.year(Invoice.invoice_date),
                func.month(Invoice.invoice_date),
                func.coalesce(func.sum(Invoice.subtotal - Invoice.discount_amount), 0),
            )
            .where(
                Invoice.company_id == company_id,
                Invoice.deleted_at.is_(None),
                Invoice.status == "POSTED",
                Invoice.invoice_date >= start_date,
                Invoice.invoice_date <= end_date,
            )
            .group_by(func.year(Invoice.invoice_date), func.month(Invoice.invoice_date))
        ).all()
    }
    pur_ym = {
        f"{int(y)}-{int(m):02d}": _d(val)
        for y, m, val in db.execute(
            select(
                func.year(PurchaseInvoice.bill_date),
                func.month(PurchaseInvoice.bill_date),
                func.coalesce(func.sum(PurchaseInvoice.subtotal - PurchaseInvoice.discount_amount), 0),
            )
            .where(
                PurchaseInvoice.company_id == company_id,
                PurchaseInvoice.deleted_at.is_(None),
                PurchaseInvoice.status == "POSTED",
                PurchaseInvoice.bill_date >= start_date,
                PurchaseInvoice.bill_date <= end_date,
            )
            .group_by(func.year(PurchaseInvoice.bill_date), func.month(PurchaseInvoice.bill_date))
        ).all()
    }
    exp_ym = {
        f"{int(y)}-{int(m):02d}": _d(val)
        for y, m, val in db.execute(
            select(
                func.year(Expense.expense_date),
                func.month(Expense.expense_date),
                func.coalesce(func.sum(Expense.amount), 0),
            )
            .where(
                Expense.company_id == company_id,
                Expense.deleted_at.is_(None),
                Expense.status.in_(["APPROVED", "PAID"]),
                Expense.expense_date >= start_date,
                Expense.expense_date <= end_date,
            )
            .group_by(func.year(Expense.expense_date), func.month(Expense.expense_date))
        ).all()
    }
    ym_start = start_date.year * 100 + start_date.month
    ym_end = end_date.year * 100 + end_date.month
    pay_ym = {
        f"{int(y)}-{int(m):02d}": _d(val)
        for y, m, val in db.execute(
            select(Payroll.pay_year, Payroll.pay_month, func.coalesce(func.sum(Payroll.gross_salary), 0))
            .where(
                Payroll.company_id == company_id,
                Payroll.status.in_(["APPROVED", "PAID"]),
                (Payroll.pay_year * 100 + Payroll.pay_month) >= ym_start,
                (Payroll.pay_year * 100 + Payroll.pay_month) <= ym_end,
            )
            .group_by(Payroll.pay_year, Payroll.pay_month)
        ).all()
    }

    months = sorted(set(rev_ym) | set(pur_ym) | set(exp_ym) | set(pay_ym))
    rows = []
    trend = []
    tot_pur = Decimal("0.00")
    tot_exp = Decimal("0.00")
    tot_pay = Decimal("0.00")
    tot_rev = Decimal("0.00")

    for mk in months:
        r = rev_ym.get(mk, Decimal("0.00"))
        p = pur_ym.get(mk, Decimal("0.00"))
        e = exp_ym.get(mk, Decimal("0.00"))
        pay = pay_ym.get(mk, Decimal("0.00"))
        tot_rev += r
        tot_pur += p
        tot_exp += e
        tot_pay += pay
        net = r - p - e - pay
        margin = round((float(net) / float(r)) * 100, 2) if r > 0 else 0.0
        rows.append(
            {
                "month": mk,
                "revenue": float(r),
                "purchases": float(p),
                "operating_expenses": float(e),
                "payroll_cost": float(pay),
                "net_profit": float(net),
                "margin_percent": margin,
            }
        )
        trend.append({"label": mk, "primary": float(r), "secondary": float(net)})

    gl_net = float(pl["net_profit"])
    pie = [
        {"name": "Purchases", "value": float(tot_pur)},
        {"name": "Operating Expenses", "value": float(tot_exp)},
        {"name": "Payroll", "value": float(tot_pay)},
    ]
    return {
        "title": "Profitability & Margin Intelligence Report",
        "kpis": [
            {"label": "GL Income", "value": float(pl["total_income"]), "is_currency": True},
            {"label": "GL Expenses", "value": float(pl["total_expenses"]), "is_currency": True},
            {"label": "GL Net Profit", "value": gl_net, "is_currency": True},
            {"label": "Operational Net", "value": float(tot_rev - tot_pur - tot_exp - tot_pay), "is_currency": True},
        ],
        "columns": [
            {"key": "month", "label": "Month", "type": "text"},
            {"key": "revenue", "label": "Net Revenue", "type": "currency"},
            {"key": "purchases", "label": "Purchases", "type": "currency"},
            {"key": "operating_expenses", "label": "OpEx", "type": "currency"},
            {"key": "payroll_cost", "label": "Payroll", "type": "currency"},
            {"key": "net_profit", "label": "Net Margin", "type": "currency"},
            {"key": "margin_percent", "label": "Margin %", "type": "number"},
        ],
        "rows": rows,
        "charts": {"bar_data": trend, "line_data": trend, "area_data": trend, "pie_data": pie, "donut_data": pie},
    }


REPORT_BUILDERS = {
    "sales": _report_sales,
    "purchases": _report_purchases,
    "inventory": _report_inventory,
    "customers": _report_customers,
    "suppliers": _report_suppliers,
    "accounting": _report_accounting,
    "expenses": _report_expenses,
    "hr": _report_hr,
    "payroll": _report_payroll,
    "profitability": _report_profitability,
}


def build_report(
    db: Session,
    *,
    company_id: int,
    report_type: str,
    start_date: date,
    end_date: date,
    department_id: Optional[int] = None,
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_dir: str = "desc",
) -> dict:
    builder = REPORT_BUILDERS.get(report_type)
    if not builder:
        raise AppException(f"Unsupported report type '{report_type}'", status_code=status.HTTP_404_NOT_FOUND)
    if start_date > end_date:
        raise AppException("start_date cannot be after end_date", status_code=status.HTTP_400_BAD_REQUEST)

    data = builder(db, company_id, start_date, end_date, department_id, category_id)
    sorted_rows = _sort_and_search(
        data["rows"], search=search, sort_by=sort_by, sort_dir=sort_dir
    )
    return {
        "report_type": report_type,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        **data,
        "rows": sorted_rows,
    }
