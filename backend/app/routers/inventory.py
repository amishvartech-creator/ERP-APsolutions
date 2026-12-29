from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductBatch,
    StockAdjustment,
    StockTransfer,
    Warehouse,
    WarehouseStock,
)
from app.schemas.inventory import (
    BatchResponse,
    InventoryTransactionResponse,
    StockAdjustmentCreateRequest,
    StockLevelItemResponse,
    StockMovementRequest,
    StockTransferCreateRequest,
    WarehouseCreateRequest,
    WarehouseResponse,
    WarehouseUpdateRequest,
)
from app.services.inventory_service import (
    execute_stock_adjustment,
    execute_stock_transfer,
    record_direct_stock_movement,
)
from app.utils.excel import build_excel_response

router = APIRouter(prefix="/inventory", tags=["Inventory & Warehouses"])


# ---------------- Warehouses CRUD ----------------
@router.get("/warehouses", response_model=list[WarehouseResponse])
def list_warehouses(
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(Warehouse)
            .where(Warehouse.company_id == ctx.company_id, Warehouse.deleted_at.is_(None))
            .order_by(Warehouse.is_default.desc(), Warehouse.name.asc())
        ).all()
    )


@router.post("/warehouses", response_model=WarehouseResponse, status_code=status.HTTP_201_CREATED)
def create_warehouse(
    payload: WarehouseCreateRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "create")),
    db: Session = Depends(get_db),
):
    dup = db.scalar(
        select(Warehouse).where(
            Warehouse.company_id == ctx.company_id, Warehouse.code == payload.code.upper()
        )
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Warehouse code already exists")

    if payload.is_default:
        for wh in db.scalars(
            select(Warehouse).where(Warehouse.company_id == ctx.company_id, Warehouse.is_default.is_(True))
        ).all():
            wh.is_default = False

    warehouse = Warehouse(
        company_id=ctx.company_id,
        code=payload.code.upper(),
        name=payload.name.strip(),
        address=payload.address,
        city=payload.city,
        state=payload.state,
        is_default=payload.is_default,
        is_active=payload.is_active,
    )
    db.add(warehouse)
    db.commit()
    db.refresh(warehouse)
    return warehouse


@router.put("/warehouses/{warehouse_id}", response_model=WarehouseResponse)
def update_warehouse(
    warehouse_id: int,
    payload: WarehouseUpdateRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "edit")),
    db: Session = Depends(get_db),
):
    warehouse = db.scalar(
        select(Warehouse).where(
            Warehouse.id == warehouse_id,
            Warehouse.company_id == ctx.company_id,
            Warehouse.deleted_at.is_(None),
        )
    )
    if not warehouse:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found")

    if payload.is_default:
        for wh in db.scalars(
            select(Warehouse).where(
                Warehouse.company_id == ctx.company_id,
                Warehouse.is_default.is_(True),
                Warehouse.id != warehouse.id,
            )
        ).all():
            wh.is_default = False

    for k, v in payload.model_dump().items():
        setattr(warehouse, k, v)
    db.commit()
    db.refresh(warehouse)
    return warehouse


@router.delete("/warehouses/{warehouse_id}")
def delete_warehouse(
    warehouse_id: int,
    ctx: AuthContext = Depends(require_permission("inventory", "delete")),
    db: Session = Depends(get_db),
):
    warehouse = db.scalar(
        select(Warehouse).where(
            Warehouse.id == warehouse_id,
            Warehouse.company_id == ctx.company_id,
            Warehouse.deleted_at.is_(None),
        )
    )
    if not warehouse:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warehouse not found")
    if warehouse.is_default:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete default warehouse")

    stock_qty = db.scalar(
        select(func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0)).where(
            WarehouseStock.company_id == ctx.company_id,
            WarehouseStock.warehouse_id == warehouse.id,
        )
    ) or 0
    if Decimal(str(stock_qty)) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Warehouse still holds positive inventory. Transfer stock out first.",
        )

    warehouse.deleted_at = utcnow_naive()
    warehouse.is_active = False
    db.commit()
    return {"success": True}


# ---------------- Stocks, Valuation & Alerts ----------------
def _query_stock_rows(
    db: Session,
    company_id: int,
    warehouse_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock_only: bool = False,
) -> list[StockLevelItemResponse]:
    stmt = (
        select(WarehouseStock, Product, Warehouse)
        .join(Product, Product.id == WarehouseStock.product_id)
        .join(Warehouse, Warehouse.id == WarehouseStock.warehouse_id)
        .where(
            WarehouseStock.company_id == company_id,
            Product.deleted_at.is_(None),
            Warehouse.deleted_at.is_(None),
        )
    )
    if warehouse_id:
        stmt = stmt.where(WarehouseStock.warehouse_id == warehouse_id)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(like),
                Product.sku.ilike(like),
                Product.barcode.ilike(like),
            )
        )

    rows = db.execute(stmt.order_by(Product.name.asc(), Warehouse.name.asc())).all()
    results: list[StockLevelItemResponse] = []
    for ws, prod, wh in rows:
        qty = Decimal(str(ws.quantity_on_hand)).quantize(Decimal("0.0001"))
        res_qty = Decimal(str(ws.reserved_quantity)).quantize(Decimal("0.0001"))
        avail = (qty - res_qty).quantize(Decimal("0.0001"))
        avg_cost = Decimal(str(ws.average_cost)).quantize(Decimal("0.0001"))
        val = (qty * avg_cost).quantize(Decimal("0.01"))
        min_lvl = Decimal(str(prod.min_stock_level)).quantize(Decimal("0.0001"))
        is_low = min_lvl > 0 and qty <= min_lvl
        if low_stock_only and not is_low:
            continue
        results.append(
            StockLevelItemResponse(
                product_id=prod.id,
                product_code=prod.product_code,
                product_name=prod.name,
                sku=prod.sku,
                barcode=prod.barcode,
                warehouse_id=wh.id,
                warehouse_name=wh.name,
                quantity_on_hand=qty,
                reserved_quantity=res_qty,
                available_quantity=avail,
                average_cost=avg_cost,
                stock_value=val,
                min_stock_level=min_lvl,
                is_low_stock=is_low,
            )
        )
    return results


@router.get("/stocks", response_model=list[StockLevelItemResponse])
def list_stocks(
    warehouse_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    low_stock_only: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    return _query_stock_rows(db, ctx.company_id, warehouse_id, search, low_stock_only)


@router.get("/valuation")
def get_stock_valuation(
    warehouse_id: Optional[int] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    items = _query_stock_rows(db, ctx.company_id, warehouse_id=warehouse_id)
    total_qty = sum((i.quantity_on_hand for i in items), Decimal("0.0000"))
    total_value = sum((i.stock_value for i in items), Decimal("0.00"))
    low_count = sum(1 for i in items if i.is_low_stock)
    return {
        "total_skus": len({i.product_id for i in items}),
        "total_units": total_qty,
        "total_valuation": total_value,
        "low_stock_items": low_count,
        "items": items,
    }


@router.get("/valuation/export")
def export_valuation_excel(
    ctx: AuthContext = Depends(require_permission("inventory", "export")),
    db: Session = Depends(get_db),
):
    items = _query_stock_rows(db, ctx.company_id)
    return build_excel_response(
        filename="inventory_valuation.xlsx",
        sheet_title="Stock Valuation",
        headers=[
            "SKU",
            "Product",
            "Warehouse",
            "Qty On Hand",
            "Reserved",
            "Available",
            "Avg Cost",
            "Stock Value",
            "Min Level",
            "Low Stock",
        ],
        rows=[
            [
                i.sku,
                i.product_name,
                i.warehouse_name,
                i.quantity_on_hand,
                i.reserved_quantity,
                i.available_quantity,
                i.average_cost,
                i.stock_value,
                i.min_stock_level,
                "YES" if i.is_low_stock else "NO",
            ]
            for i in items
        ],
    )


@router.get("/low-stock")
def get_low_stock_alerts(
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    stock_subq = (
        select(
            WarehouseStock.product_id.label("pid"),
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0).label("qty"),
        )
        .where(WarehouseStock.company_id == ctx.company_id)
        .group_by(WarehouseStock.product_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Product.id,
            Product.product_code,
            Product.name,
            Product.sku,
            Product.min_stock_level,
            func.coalesce(stock_subq.c.qty, 0).label("total_qty"),
        )
        .outerjoin(stock_subq, stock_subq.c.pid == Product.id)
        .where(
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
            Product.status == "ACTIVE",
            Product.min_stock_level > 0,
            func.coalesce(stock_subq.c.qty, 0) <= Product.min_stock_level,
        )
        .order_by(Product.name.asc())
    ).all()
    return [
        {
            "product_id": r.id,
            "product_code": r.product_code,
            "product_name": r.name,
            "sku": r.sku,
            "min_stock_level": str(r.min_stock_level),
            "current_stock": str(Decimal(str(r.total_qty)).quantize(Decimal("0.0001"))),
        }
        for r in rows
    ]


# ---------------- Movements, Transfers, Adjustments ----------------
@router.post("/stock-in", status_code=status.HTTP_201_CREATED)
def stock_in(
    payload: StockMovementRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "create")),
    db: Session = Depends(get_db),
):
    tx = record_direct_stock_movement(
        db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload, direction="IN"
    )
    return {
        "id": tx.id,
        "reference_number": tx.reference_number,
        "transaction_type": tx.transaction_type,
        "quantity_change": tx.quantity_change,
        "balance_after": tx.balance_after,
    }


@router.post("/stock-out", status_code=status.HTTP_201_CREATED)
def stock_out(
    payload: StockMovementRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "create")),
    db: Session = Depends(get_db),
):
    tx = record_direct_stock_movement(
        db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload, direction="OUT"
    )
    return {
        "id": tx.id,
        "reference_number": tx.reference_number,
        "transaction_type": tx.transaction_type,
        "quantity_change": tx.quantity_change,
        "balance_after": tx.balance_after,
    }


@router.get("/transfers")
def list_stock_transfers(
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(StockTransfer)
        .where(StockTransfer.company_id == ctx.company_id)
        .order_by(StockTransfer.id.desc())
        .limit(100)
    ).all()
    wh_names = {
        w.id: w.name
        for w in db.scalars(select(Warehouse).where(Warehouse.company_id == ctx.company_id)).all()
    }
    return [
        {
            "id": t.id,
            "transfer_number": t.transfer_number,
            "transfer_date": t.transfer_date,
            "from_warehouse_id": t.from_warehouse_id,
            "from_warehouse_name": wh_names.get(t.from_warehouse_id, ""),
            "to_warehouse_id": t.to_warehouse_id,
            "to_warehouse_name": wh_names.get(t.to_warehouse_id, ""),
            "status": t.status,
            "notes": t.notes,
            "items_count": len(t.items),
        }
        for t in rows
    ]


@router.post("/transfers", status_code=status.HTTP_201_CREATED)
def create_stock_transfer(
    payload: StockTransferCreateRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "create")),
    db: Session = Depends(get_db),
):
    trf = execute_stock_transfer(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": trf.id,
        "transfer_number": trf.transfer_number,
        "status": trf.status,
    }


@router.get("/adjustments")
def list_stock_adjustments(
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(StockAdjustment)
        .where(StockAdjustment.company_id == ctx.company_id)
        .order_by(StockAdjustment.id.desc())
        .limit(100)
    ).all()
    wh_names = {
        w.id: w.name
        for w in db.scalars(select(Warehouse).where(Warehouse.company_id == ctx.company_id)).all()
    }
    return [
        {
            "id": a.id,
            "adjustment_number": a.adjustment_number,
            "adjustment_date": a.adjustment_date,
            "warehouse_id": a.warehouse_id,
            "warehouse_name": wh_names.get(a.warehouse_id, ""),
            "reason": a.reason,
            "status": a.status,
            "notes": a.notes,
            "items_count": len(a.items),
        }
        for a in rows
    ]


@router.post("/adjustments", status_code=status.HTTP_201_CREATED)
def create_stock_adjustment(
    payload: StockAdjustmentCreateRequest,
    ctx: AuthContext = Depends(require_permission("inventory", "create")),
    db: Session = Depends(get_db),
):
    adj = execute_stock_adjustment(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)
    return {
        "id": adj.id,
        "adjustment_number": adj.adjustment_number,
        "status": adj.status,
    }


# ---------------- Batches, Expiry & History ----------------
@router.get("/batches", response_model=list[BatchResponse])
def list_batches(
    product_id: Optional[int] = Query(default=None),
    warehouse_id: Optional[int] = Query(default=None),
    expiring_within_days: Optional[int] = Query(default=None, ge=0),
    expired_only: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(ProductBatch, Product, Warehouse)
        .join(Product, Product.id == ProductBatch.product_id)
        .join(Warehouse, Warehouse.id == ProductBatch.warehouse_id)
        .where(ProductBatch.company_id == ctx.company_id, ProductBatch.quantity > 0)
    )
    if product_id:
        stmt = stmt.where(ProductBatch.product_id == product_id)
    if warehouse_id:
        stmt = stmt.where(ProductBatch.warehouse_id == warehouse_id)

    today = date.today()
    if expired_only:
        stmt = stmt.where(ProductBatch.expiry_date.is_not(None), ProductBatch.expiry_date < today)
    elif expiring_within_days is not None:
        cutoff = today + timedelta(days=expiring_within_days)
        stmt = stmt.where(ProductBatch.expiry_date.is_not(None), ProductBatch.expiry_date <= cutoff)

    rows = db.execute(stmt.order_by(ProductBatch.expiry_date.asc())).all()
    results: list[BatchResponse] = []
    for b, prod, wh in rows:
        days_left = (b.expiry_date - today).days if b.expiry_date else None
        if days_left is None:
            exp_status = "NO_EXPIRY"
        elif days_left < 0:
            exp_status = "EXPIRED"
        elif days_left <= 30:
            exp_status = "EXPIRING_SOON"
        else:
            exp_status = "OK"

        results.append(
            BatchResponse(
                id=b.id,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                warehouse_id=wh.id,
                warehouse_name=wh.name,
                batch_number=b.batch_number,
                manufacture_date=b.manufacture_date,
                expiry_date=b.expiry_date,
                days_to_expiry=days_left,
                expiry_status=exp_status,
                quantity=b.quantity,
                cost_price=b.cost_price,
            )
        )
    return results


@router.get("/history")
def list_inventory_history(
    product_id: Optional[int] = Query(default=None),
    warehouse_id: Optional[int] = Query(default=None),
    transaction_type: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("inventory", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(InventoryTransaction, Product, Warehouse, ProductBatch)
        .join(Product, Product.id == InventoryTransaction.product_id)
        .join(Warehouse, Warehouse.id == InventoryTransaction.warehouse_id)
        .outerjoin(ProductBatch, ProductBatch.id == InventoryTransaction.batch_id)
        .where(InventoryTransaction.company_id == ctx.company_id)
    )
    if product_id:
        stmt = stmt.where(InventoryTransaction.product_id == product_id)
    if warehouse_id:
        stmt = stmt.where(InventoryTransaction.warehouse_id == warehouse_id)
    if transaction_type:
        stmt = stmt.where(InventoryTransaction.transaction_type == transaction_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(InventoryTransaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        InventoryTransactionResponse(
            id=tx.id,
            product_id=prod.id,
            product_name=prod.name,
            sku=prod.sku,
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            batch_number=batch.batch_number if batch else None,
            transaction_type=tx.transaction_type,
            reference_type=tx.reference_type,
            reference_number=tx.reference_number,
            quantity_change=tx.quantity_change,
            unit_cost=tx.unit_cost,
            total_value=tx.total_value,
            balance_after=tx.balance_after,
            notes=tx.notes,
            created_at=tx.created_at,
        )
        for tx, prod, wh, batch in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/history/export")
def export_inventory_history_excel(
    ctx: AuthContext = Depends(require_permission("inventory", "export")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(InventoryTransaction, Product, Warehouse)
        .join(Product, Product.id == InventoryTransaction.product_id)
        .join(Warehouse, Warehouse.id == InventoryTransaction.warehouse_id)
        .where(InventoryTransaction.company_id == ctx.company_id)
        .order_by(InventoryTransaction.id.desc())
        .limit(5000)
    ).all()

    return build_excel_response(
        filename="inventory_history.xlsx",
        sheet_title="Inventory History",
        headers=[
            "Date",
            "Type",
            "Reference",
            "SKU",
            "Product",
            "Warehouse",
            "Qty Change",
            "Unit Cost",
            "Total Value",
            "Balance After",
            "Notes",
        ],
        rows=[
            [
                tx.created_at.strftime("%Y-%m-%d %H:%M"),
                tx.transaction_type,
                tx.reference_number or "",
                prod.sku,
                prod.name,
                wh.name,
                tx.quantity_change,
                tx.unit_cost,
                tx.total_value,
                tx.balance_after,
                tx.notes or "",
            ]
            for tx, prod, wh in rows
        ],
    )
