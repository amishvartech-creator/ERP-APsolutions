from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_company_defaults, seed_initial_data
from app.main import app
from app.models.accounting import Expense, ExpenseCategory
from app.models.core import AuditLog, Company, FinancialYear
from app.models.hr import Department, Employee
from app.models.inventory import Product, Unit, Warehouse, WarehouseStock
from app.models.parties import Customer, Supplier
from app.models.purchases import PurchaseInvoice
from app.models.sales import Invoice, InvoiceItem

client = TestClient(app)


def test_dashboard_aggregates_real_database_records_and_isolates_company():
    settings = get_settings()
    code = f"TD{uuid4().hex[:6].upper()}"
    today = date.today()
    company_id = None

    with SessionLocal() as db:
        seed_initial_data(db)
        company = Company(
            code=code,
            name=f"Test Dashboard Co {code}",
            state="Maharashtra",
            state_code="27",
            country="India",
            financial_year="2026-27",
            currency="INR",
            currency_symbol="₹",
            timezone="Asia/Kolkata",
            is_active=True,
        )
        db.add(company)
        db.flush()
        company_id = company.id
        seed_company_defaults(db, company_id)
        db.flush()

        wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id))
        unit = db.scalar(select(Unit).where(Unit.company_id == company_id))
        exp_cat = db.scalar(select(ExpenseCategory).where(ExpenseCategory.company_id == company_id))

        dept = Department(company_id=company_id, code="ENG", name="Engineering", is_active=True)
        db.add(dept)
        db.flush()

        emp = Employee(
            company_id=company_id,
            employee_code="EMP001",
            full_name="Aarav Mehta",
            department_id=dept.id,
            joining_date=today,
            salary=Decimal("65000.00"),
            employment_status="ACTIVE",
        )
        cust = Customer(company_id=company_id, customer_code="CUST1", name="Acme Retail", status="ACTIVE")
        supp = Supplier(company_id=company_id, supplier_code="SUP1", name="Global Wholesale", status="ACTIVE")
        prod_low = Product(
            company_id=company_id,
            product_code="PRD1",
            name="Enterprise Router",
            sku=f"SKU-{code}-1",
            unit_id=unit.id,
            default_warehouse_id=wh.id,
            purchase_price=Decimal("4000.00"),
            selling_price=Decimal("6000.00"),
            min_stock_level=Decimal("10.0000"),
            status="ACTIVE",
        )
        prod_ok = Product(
            company_id=company_id,
            product_code="PRD2",
            name="Cat6 Cable Roll",
            sku=f"SKU-{code}-2",
            unit_id=unit.id,
            default_warehouse_id=wh.id,
            purchase_price=Decimal("1200.00"),
            selling_price=Decimal("2000.00"),
            min_stock_level=Decimal("5.0000"),
            status="ACTIVE",
        )
        db.add_all([emp, cust, supp, prod_low, prod_ok])
        db.flush()

        db.add_all(
            [
                WarehouseStock(
                    company_id=company_id,
                    product_id=prod_low.id,
                    warehouse_id=wh.id,
                    quantity_on_hand=Decimal("4.0000"),
                    average_cost=Decimal("4000.0000"),
                ),
                WarehouseStock(
                    company_id=company_id,
                    product_id=prod_ok.id,
                    warehouse_id=wh.id,
                    quantity_on_hand=Decimal("25.0000"),
                    average_cost=Decimal("1200.0000"),
                ),
            ]
        )

        inv = Invoice(
            company_id=company_id,
            invoice_number=f"INV-{code}-001",
            invoice_date=today,
            customer_id=cust.id,
            warehouse_id=wh.id,
            subtotal=Decimal("12000.00"),
            cgst_amount=Decimal("1080.00"),
            sgst_amount=Decimal("1080.00"),
            grand_total=Decimal("14160.00"),
            paid_amount=Decimal("4160.00"),
            balance_due=Decimal("10000.00"),
            payment_status="PARTIAL",
            status="POSTED",
        )
        db.add(inv)
        db.flush()

        db.add(
            InvoiceItem(
                invoice_id=inv.id,
                product_id=prod_low.id,
                quantity=Decimal("2.0000"),
                unit_price=Decimal("6000.00"),
                taxable_amount=Decimal("12000.00"),
                gst_rate=Decimal("18.00"),
                cgst_amount=Decimal("1080.00"),
                sgst_amount=Decimal("1080.00"),
                line_total=Decimal("14160.00"),
            )
        )

        bill = PurchaseInvoice(
            company_id=company_id,
            bill_number=f"BILL-{code}-001",
            bill_date=today,
            supplier_id=supp.id,
            warehouse_id=wh.id,
            subtotal=Decimal("5000.00"),
            cgst_amount=Decimal("450.00"),
            sgst_amount=Decimal("450.00"),
            grand_total=Decimal("5900.00"),
            paid_amount=Decimal("900.00"),
            balance_due=Decimal("5000.00"),
            payment_status="PARTIAL",
            status="POSTED",
        )
        exp = Expense(
            company_id=company_id,
            expense_number=f"EXP-{code}-001",
            expense_date=today,
            category_id=exp_cat.id,
            department_id=dept.id,
            vendor_name="FiberTel ISP",
            amount=Decimal("2000.00"),
            gst_amount=Decimal("0.00"),
            total_amount=Decimal("2000.00"),
            status="APPROVED",
        )
        audit = AuditLog(
            company_id=company_id,
            action="CREATE",
            module="sales",
            record_id=inv.id,
            new_values={"invoice": inv.invoice_number},
        )
        db.add_all([bill, exp, audit])
        db.commit()

    try:
        app.state.limiter.enabled = False
        login = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.FIRST_SUPERADMIN_EMAIL,
                "password": settings.FIRST_SUPERADMIN_PASSWORD,
            },
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}", "X-Company-ID": str(company_id)}

        res = client.get("/api/v1/dashboard?range=this_month", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        kpis = data["kpis"]

        assert Decimal(kpis["total_sales"]) == Decimal("14160.00")
        assert Decimal(kpis["total_purchases"]) == Decimal("5900.00")
        assert Decimal(kpis["total_revenue"]) == Decimal("12000.00")
        assert Decimal(kpis["total_expenses"]) == Decimal("2000.00")
        assert Decimal(kpis["net_profit"]) == Decimal("10000.00")
        assert Decimal(kpis["outstanding_receivables"]) == Decimal("10000.00")
        assert Decimal(kpis["outstanding_payments"]) == Decimal("5000.00")
        assert kpis["total_customers"] == 1
        assert kpis["total_suppliers"] == 1
        assert kpis["total_employees"] == 1
        assert kpis["total_products"] == 2
        assert kpis["low_stock_products"] == 1

        assert len(data["monthly_series"]) >= 6
        assert len(data["expense_analysis"]) == 1
        assert data["expense_analysis"][0]["category"] == "Office & Stationery"
        assert data["department_performance"][0]["department"] == "Engineering"
        assert data["top_selling_products"][0]["product_name"] == "Enterprise Router"
        assert len(data["recent_transactions"]) >= 3
        assert len(data["recent_activities"]) >= 1

        # Custom range filter with prior window returns 0 activity for today's transactions
        old_start = (today - timedelta(days=60)).isoformat()
        old_end = (today - timedelta(days=40)).isoformat()
        old_res = client.get(
            f"/api/v1/dashboard?range=custom&start_date={old_start}&end_date={old_end}",
            headers=headers,
        )
        assert old_res.status_code == 200
        assert Decimal(old_res.json()["kpis"]["total_sales"]) == Decimal("0.00")

        # Invalid custom range rejected
        bad_res = client.get(
            f"/api/v1/dashboard?range=custom&start_date={today.isoformat()}&end_date={old_start}",
            headers=headers,
        )
        assert bad_res.status_code == 400
    finally:
        with SessionLocal() as db:
            db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
            db.execute(delete(Expense).where(Expense.company_id == company_id))
            db.execute(delete(PurchaseInvoice).where(PurchaseInvoice.company_id == company_id))
            inv_ids = db.scalars(select(Invoice.id).where(Invoice.company_id == company_id)).all()
            if inv_ids:
                db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id.in_(inv_ids)))
            db.execute(delete(Invoice).where(Invoice.company_id == company_id))
            db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
            db.execute(delete(Product).where(Product.company_id == company_id))
            db.execute(delete(Employee).where(Employee.company_id == company_id))
            db.execute(delete(Department).where(Department.company_id == company_id))
            db.execute(delete(Customer).where(Customer.company_id == company_id))
            db.execute(delete(Supplier).where(Supplier.company_id == company_id))
            db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
            co = db.scalar(select(Company).where(Company.id == company_id))
            if co:
                db.delete(co)
            db.commit()
