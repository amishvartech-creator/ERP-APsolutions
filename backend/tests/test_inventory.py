from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.accounting import Account, ExpenseCategory
from app.models.core import AuditLog, Company, DocumentSequence, FinancialYear, Notification
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductBatch,
    StockAdjustment,
    StockAdjustmentItem,
    StockTransfer,
    StockTransferItem,
    Unit,
    Warehouse,
    WarehouseStock,
)

client = TestClient(app)


def _superadmin_headers() -> dict[str, str]:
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
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_inventory_wac_transfers_adjustments_batches_and_low_stock_alerts():
    with SessionLocal() as db:
        seed_initial_data(db)

    base_headers = _superadmin_headers()
    code = f"INV{uuid4().hex[:5].upper()}"
    company_id = None

    try:
        co_res = client.post(
            "/api/v1/companies",
            headers=base_headers,
            json={"code": code, "name": f"Inventory Test Co {code}"},
        )
        assert co_res.status_code == 201
        company_id = co_res.json()["id"]
        headers = {**base_headers, "X-Company-ID": str(company_id)}

        warehouses = client.get("/api/v1/inventory/warehouses", headers=headers).json()
        main_wh_id = warehouses[0]["id"]

        wh2_res = client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"code": "BR01", "name": "Delhi Branch Warehouse", "city": "Delhi"},
        )
        assert wh2_res.status_code == 201
        wh2_id = wh2_res.json()["id"]

        prod_res = client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "Thermal Barcode Printer",
                "sku": f"PRT-{code}",
                "purchase_price": "100.00",
                "selling_price": "180.00",
                "opening_stock": "0.0000",
                "min_stock_level": "12.0000",
                "track_batch": True,
                "track_expiry": True,
            },
        )
        assert prod_res.status_code == 201
        prod_id = prod_res.json()["id"]

        # Stock In batch 1: 10 units @ 100.00
        exp_soon = (date.today() + timedelta(days=10)).isoformat()
        in1 = client.post(
            "/api/v1/inventory/stock-in",
            headers=headers,
            json={
                "product_id": prod_id,
                "warehouse_id": main_wh_id,
                "quantity": "10",
                "unit_cost": "100.00",
                "batch_number": "B-EXP-01",
                "expiry_date": exp_soon,
            },
        )
        assert in1.status_code == 201, in1.text

        # Stock In batch 2: 10 units @ 140.00 -> WAC should be 120.0000
        in2 = client.post(
            "/api/v1/inventory/stock-in",
            headers=headers,
            json={
                "product_id": prod_id,
                "warehouse_id": main_wh_id,
                "quantity": "10",
                "unit_cost": "140.00",
                "batch_number": "B-NORM-02",
                "expiry_date": (date.today() + timedelta(days=200)).isoformat(),
            },
        )
        assert in2.status_code == 201

        val_res = client.get("/api/v1/inventory/valuation", headers=headers).json()
        assert Decimal(val_res["total_units"]) == Decimal("20.0000")
        assert Decimal(val_res["total_valuation"]) == Decimal("2400.00")

        # Expiring batches filter
        exp_batches = client.get("/api/v1/inventory/batches?expiring_within_days=30", headers=headers).json()
        assert len(exp_batches) == 1
        assert exp_batches[0]["batch_number"] == "B-EXP-01"
        assert exp_batches[0]["expiry_status"] == "EXPIRING_SOON"

        # Same-warehouse transfer rejected
        bad_trf = client.post(
            "/api/v1/inventory/transfers",
            headers=headers,
            json={
                "transfer_date": date.today().isoformat(),
                "from_warehouse_id": main_wh_id,
                "to_warehouse_id": main_wh_id,
                "items": [{"product_id": prod_id, "quantity": "2"}],
            },
        )
        assert bad_trf.status_code == 400

        # Valid transfer: 6 units from MAIN to Delhi Branch
        trf_res = client.post(
            "/api/v1/inventory/transfers",
            headers=headers,
            json={
                "transfer_date": date.today().isoformat(),
                "from_warehouse_id": main_wh_id,
                "to_warehouse_id": wh2_id,
                "notes": "Branch replenishment",
                "items": [{"product_id": prod_id, "quantity": "6"}],
            },
        )
        assert trf_res.status_code == 201

        # Cannot delete warehouse holding stock
        assert client.delete(f"/api/v1/inventory/warehouses/{wh2_id}", headers=headers).status_code == 409

        # Stock out exceeding MAIN (14 available) rejected atomically
        bad_out = client.post(
            "/api/v1/inventory/stock-out",
            headers=headers,
            json={"product_id": prod_id, "warehouse_id": main_wh_id, "quantity": "50"},
        )
        assert bad_out.status_code == 400

        # Stock out 10 from MAIN -> total stock = (4 + 6) = 10 <= min_stock_level(12) -> LOW_STOCK alert!
        ok_out = client.post(
            "/api/v1/inventory/stock-out",
            headers=headers,
            json={"product_id": prod_id, "warehouse_id": main_wh_id, "quantity": "10", "batch_number": "B-EXP-01"},
        )
        assert ok_out.status_code == 201

        low_list = client.get("/api/v1/inventory/low-stock", headers=headers).json()
        assert len(low_list) == 1
        assert Decimal(low_list[0]["current_stock"]) == Decimal("10.0000")

        with SessionLocal() as db:
            notif = db.scalar(
                select(Notification).where(
                    Notification.company_id == company_id,
                    Notification.category == "LOW_STOCK",
                    Notification.reference_id == prod_id,
                )
            )
            assert notif is not None

        # Stock Adjustment (-2 damaged in MAIN) -> total stock = 8
        adj_res = client.post(
            "/api/v1/inventory/adjustments",
            headers=headers,
            json={
                "adjustment_date": date.today().isoformat(),
                "warehouse_id": main_wh_id,
                "reason": "Transit damage audit",
                "items": [{"product_id": prod_id, "quantity_change": "-2"}],
            },
        )
        assert adj_res.status_code == 201

        history = client.get("/api/v1/inventory/history", headers=headers).json()
        assert history["total"] >= 6

        # Excel exports
        assert client.get("/api/v1/inventory/valuation/export", headers=headers).content[:2] == b"PK"
        assert client.get("/api/v1/inventory/history/export", headers=headers).content[:2] == b"PK"
    finally:
        if company_id:
            with SessionLocal() as db:
                trf_ids = db.scalars(select(StockTransfer.id).where(StockTransfer.company_id == company_id)).all()
                if trf_ids:
                    db.execute(delete(StockTransferItem).where(StockTransferItem.transfer_id.in_(trf_ids)))
                adj_ids = db.scalars(select(StockAdjustment.id).where(StockAdjustment.company_id == company_id)).all()
                if adj_ids:
                    db.execute(delete(StockAdjustmentItem).where(StockAdjustmentItem.adjustment_id.in_(adj_ids)))
                db.execute(delete(StockTransfer).where(StockTransfer.company_id == company_id))
                db.execute(delete(StockAdjustment).where(StockAdjustment.company_id == company_id))
                db.execute(delete(InventoryTransaction).where(InventoryTransaction.company_id == company_id))
                db.execute(delete(ProductBatch).where(ProductBatch.company_id == company_id))
                db.execute(delete(WarehouseStock).where(WarehouseStock.company_id == company_id))
                db.execute(delete(Product).where(Product.company_id == company_id))
                db.execute(delete(Warehouse).where(Warehouse.company_id == company_id))
                db.execute(delete(Unit).where(Unit.company_id == company_id))
                db.execute(delete(Notification).where(Notification.company_id == company_id))
                db.execute(delete(DocumentSequence).where(DocumentSequence.company_id == company_id))
                db.execute(delete(AuditLog).where(AuditLog.company_id == company_id))
                db.execute(delete(ExpenseCategory).where(ExpenseCategory.company_id == company_id))
                db.execute(delete(Account).where(Account.company_id == company_id))
                db.execute(delete(FinancialYear).where(FinancialYear.company_id == company_id))
                co = db.scalar(select(Company).where(Company.id == company_id))
                if co:
                    db.delete(co)
                db.commit()
