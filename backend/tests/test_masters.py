from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory
from app.models.core import AuditLog, Company, FinancialYear
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductCategory,
    Unit,
    Warehouse,
    WarehouseStock,
)
from app.models.parties import Customer, Supplier

client = TestClient(app)


def _superadmin_headers(company_id: int | None = None) -> dict[str, str]:
    settings = get_settings()
    app.state.limiter.enabled = False
    res = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.FIRST_SUPERADMIN_EMAIL,
            "password": settings.FIRST_SUPERADMIN_PASSWORD,
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    if company_id is not None:
        headers["X-Company-ID"] = str(company_id)
    return headers


def test_company_customer_supplier_and_product_masters_end_to_end():
    with SessionLocal() as db:
        seed_initial_data(db)

    code = f"M{uuid4().hex[:5].upper()}"
    base_headers = _superadmin_headers()
    created_company_id = None
    uploaded_files: list[Path] = []

    try:
        # 1. Create a new company & verify defaults + logo upload
        co_res = client.post(
            "/api/v1/companies",
            headers=base_headers,
            json={
                "code": code,
                "name": f"Master Test Co {code}",
                "gst_number": "27AABCU9603R1ZM",
                "state": "Maharashtra",
                "state_code": "27",
                "currency": "INR",
                "currency_symbol": "₹",
            },
        )
        assert co_res.status_code == 201, co_res.text
        created_company_id = co_res.json()["id"]

        co_headers = {**base_headers, "X-Company-ID": str(created_company_id)}

        # Logo upload + fetch
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        logo_res = client.post(
            f"/api/v1/companies/{created_company_id}/logo",
            headers=co_headers,
            files={"file": ("logo.png", png_bytes, "image/png")},
        )
        assert logo_res.status_code == 200
        logo_url = logo_res.json()["logo_url"]
        uploaded_files.append(Path(get_settings().UPLOAD_DIR) / "logos" / Path(logo_url).name)
        assert client.get(logo_url).status_code == 200

        # Cannot delete currently active company
        assert client.delete(f"/api/v1/companies/{created_company_id}", headers=co_headers).status_code == 400

        # 2. Customer CRUD, Ledger, Report, Excel Export, Isolation
        cust_res = client.post(
            "/api/v1/customers",
            headers=co_headers,
            json={
                "name": "Apex Distributors",
                "contact_person": "Rohan Shah",
                "mobile": "9876543210",
                "email": "rohan@apex.in",
                "gst_number": "27AAACA1234A1Z5",
                "city": "Pune",
                "state": "Maharashtra",
                "state_code": "27",
                "credit_limit": "50000.00",
                "opening_balance": "1500.00",
            },
        )
        assert cust_res.status_code == 201, cust_res.text
        cust_id = cust_res.json()["id"]

        # Multi-tenant isolation: Company 1 should not see Apex Distributors from created_company_id
        default_custs = client.get("/api/v1/customers?search=Apex Distributors", headers=base_headers)
        assert default_custs.status_code == 200
        assert all(c["id"] != cust_id for c in default_custs.json()["items"])

        ledger_res = client.get(f"/api/v1/customers/{cust_id}/ledger", headers=co_headers)
        assert ledger_res.status_code == 200
        assert Decimal(ledger_res.json()["closing_balance"]) == Decimal("1500.00")

        cust_rep = client.get("/api/v1/customers/reports/sales", headers=co_headers)
        assert cust_rep.status_code == 200
        assert len(cust_rep.json()) == 1

        cust_xlsx = client.get("/api/v1/customers/export", headers=co_headers)
        assert cust_xlsx.status_code == 200
        assert cust_xlsx.content[:2] == b"PK"

        # 3. Supplier CRUD, Ledger, Report, Excel Export
        supp_res = client.post(
            "/api/v1/suppliers",
            headers=co_headers,
            json={
                "name": "Zenith Components",
                "contact_person": "Meera Iyer",
                "mobile": "9123456780",
                "state": "Karnataka",
                "state_code": "29",
                "opening_balance": "2500.00",
                "payment_terms": "Net 45",
                "payment_terms_days": 45,
            },
        )
        assert supp_res.status_code == 201, supp_res.text
        supp_id = supp_res.json()["id"]

        s_ledger = client.get(f"/api/v1/suppliers/{supp_id}/ledger", headers=co_headers)
        assert s_ledger.status_code == 200
        assert Decimal(s_ledger.json()["closing_balance"]) == Decimal("2500.00")

        s_rep = client.get("/api/v1/suppliers/reports/purchases", headers=co_headers)
        assert s_rep.status_code == 200
        assert len(s_rep.json()) == 1

        s_xlsx = client.get("/api/v1/suppliers/export", headers=co_headers)
        assert s_xlsx.status_code == 200
        assert s_xlsx.content[:2] == b"PK"

        # 4. Product, Category, Unit, Opening Stock, Barcode SVG, Image, Excel Export
        cat_res = client.post(
            "/api/v1/products/categories",
            headers=co_headers,
            json={"code": "ELEC", "name": "Electronics"},
        )
        assert cat_res.status_code == 201
        cat_id = cat_res.json()["id"]

        units = client.get("/api/v1/products/units", headers=co_headers).json()
        assert len(units) >= 5

        prod_res = client.post(
            "/api/v1/products",
            headers=co_headers,
            json={
                "name": "Industrial Barcode Scanner",
                "sku": f"SCAN-{code}",
                "hsn_sac_code": "8471",
                "category_id": cat_id,
                "unit_id": units[0]["id"],
                "purchase_price": "2200.00",
                "selling_price": "3400.00",
                "gst_rate": "18.00",
                "opening_stock": "12.0000",
                "min_stock_level": "5.0000",
            },
        )
        assert prod_res.status_code == 201, prod_res.text
        prod = prod_res.json()
        assert Decimal(prod["current_stock"]) == Decimal("12.0000")
        assert prod["barcode"]

        # Verify InventoryTransaction OPENING was created atomically
        with SessionLocal() as db:
            tx = db.scalar(
                select(InventoryTransaction).where(
                    InventoryTransaction.company_id == created_company_id,
                    InventoryTransaction.product_id == prod["id"],
                    InventoryTransaction.transaction_type == "OPENING",
                )
            )
            assert tx is not None
            assert tx.quantity_change == Decimal("12.0000")

        # Barcode SVG
        bc_res = client.get(f"/api/v1/products/{prod['id']}/barcode", headers=co_headers)
        assert bc_res.status_code == 200
        assert "<svg" in bc_res.text.lower()

        # Product image upload & retrieval
        img_res = client.post(
            f"/api/v1/products/{prod['id']}/image",
            headers=co_headers,
            files={"file": ("prod.png", png_bytes, "image/png")},
        )
        assert img_res.status_code == 200
        img_url = img_res.json()["image_url"]
        uploaded_files.append(Path(get_settings().UPLOAD_DIR) / "products" / Path(img_url).name)
        assert client.get(img_url).status_code == 200

        p_xlsx = client.get("/api/v1/products/export", headers=co_headers)
        assert p_xlsx.status_code == 200
        assert p_xlsx.content[:2] == b"PK"

        # Soft delete customer, supplier, product, and then company (using default company context)
        assert client.delete(f"/api/v1/customers/{cust_id}", headers=co_headers).status_code == 200
        assert client.delete(f"/api/v1/suppliers/{supp_id}", headers=co_headers).status_code == 200
        assert client.delete(f"/api/v1/products/{prod['id']}", headers=co_headers).status_code == 200
        assert client.delete(f"/api/v1/companies/{created_company_id}", headers=base_headers).status_code == 200
    finally:
        for f in uploaded_files:
            if f.exists():
                f.unlink()
        if created_company_id:
            with SessionLocal() as db:
                db.execute(delete(AuditLog).where(AuditLog.company_id == created_company_id))
                db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == created_company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == created_company_id))
                db.execute(delete(Product).where(Product.company_id == created_company_id))
                db.execute(delete(ProductCategory).where(ProductCategory.company_id == created_company_id))
                db.execute(delete(Unit).where(Unit.company_id == created_company_id))
                db.execute(delete(Customer).where(Customer.company_id == created_company_id))
                db.execute(delete(Supplier).where(Supplier.company_id == created_company_id))
                db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == created_company_id))
                db.execute(delete(Account).where(Account.company_id == created_company_id))
                db.execute(delete(Warehouse).where(Warehouse.company_id == created_company_id))
                db.execute(delete(FinancialYear).where(FinancialYear.company_id == created_company_id))
                co = db.scalar(select(Company).where(Company.id == created_company_id))
                if co:
                    db.delete(co)
                db.commit()
