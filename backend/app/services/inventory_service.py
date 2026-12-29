from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.core import Notification
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductBatch,
    StockAdjustment,
    StockAdjustmentItem,
    StockTransfer,
    StockTransferItem,
    Warehouse,
    WarehouseStock,
)
from app.schemas.inventory import (
    StockAdjustmentCreateRequest,
    StockMovementRequest,
    StockTransferCreateRequest,
)
from app.services.audit_service import record_audit_log
from app.utils.sequences import next_document_number


def _get_product_and_warehouse(
    db: Session, company_id: int, product_id: int, warehouse_id: int
) -> tuple[Product, Warehouse]:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise AppException("Product not found", status_code=status.HTTP_404_NOT_FOUND, code="PRODUCT_NOT_FOUND")

    warehouse = db.scalar(
        select(Warehouse).where(
            Warehouse.id == warehouse_id,
            Warehouse.company_id == company_id,
            Warehouse.deleted_at.is_(None),
        )
    )
    if not warehouse:
        raise AppException("Warehouse not found", status_code=status.HTTP_404_NOT_FOUND, code="WAREHOUSE_NOT_FOUND")

    return product, warehouse


def _maybe_emit_low_stock_notification(db: Session, company_id: int, product: Product) -> None:
    if product.min_stock_level <= 0:
        return
    total_qty = Decimal(
        str(
            db.scalar(
                select(func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0)).where(
                    WarehouseStock.company_id == company_id,
                    WarehouseStock.product_id == product.id,
                )
            )
            or "0"
        )
    )
    if total_qty <= product.min_stock_level:
        existing_unread = db.scalar(
            select(Notification).where(
                Notification.company_id == company_id,
                Notification.category == "LOW_STOCK",
                Notification.reference_type == "PRODUCT",
                Notification.reference_id == product.id,
                Notification.is_read.is_(False),
            )
        )
        if not existing_unread:
            db.add(
                Notification(
                    company_id=company_id,
                    user_id=None,
                    category="LOW_STOCK",
                    title=f"Low Stock Alert: {product.name}",
                    message=(
                        f"SKU {product.sku} dropped to {total_qty} units "
                        f"(minimum threshold: {product.min_stock_level})."
                    ),
                    reference_type="PRODUCT",
                    reference_id=product.id,
                    is_read=False,
                )
            )


def apply_stock_movement(
    db: Session,
    *,
    company_id: int,
    product_id: int,
    warehouse_id: int,
    quantity_change: Decimal,
    transaction_type: str,
    unit_cost: Optional[Decimal] = None,
    batch_id: Optional[int] = None,
    batch_number: Optional[str] = None,
    manufacture_date: Optional[date] = None,
    expiry_date: Optional[date] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[int] = None,
    reference_number: Optional[str] = None,
    notes: Optional[str] = None,
    created_by: Optional[int] = None,
) -> InventoryTransaction:
    """
    Concurrency-safe atomic stock mutation used by Inventory, Purchases, Sales, and Returns.
    Maintains Weighted Average Cost (WAC), optional batch/expiry quantities, and low-stock alerts.
    """
    if quantity_change == 0:
        raise AppException("Stock movement quantity cannot be zero", status_code=status.HTTP_400_BAD_REQUEST)

    product, warehouse = _get_product_and_warehouse(db, company_id, product_id, warehouse_id)

    stock = db.scalar(
        select(WarehouseStock)
        .where(
            WarehouseStock.company_id == company_id,
            WarehouseStock.product_id == product.id,
            WarehouseStock.warehouse_id == warehouse.id,
        )
        .with_for_update()
    )

    if stock is None:
        if quantity_change < 0:
            raise AppException(
                f"Insufficient stock for {product.name} in {warehouse.name} (available: 0)",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INSUFFICIENT_STOCK",
            )
        stock = WarehouseStock(
            company_id=company_id,
            product_id=product.id,
            warehouse_id=warehouse.id,
            quantity_on_hand=Decimal("0.0000"),
            reserved_quantity=Decimal("0.0000"),
            average_cost=(unit_cost if unit_cost is not None else product.purchase_price),
        )
        db.add(stock)
        db.flush()

    old_qty = Decimal(str(stock.quantity_on_hand))
    old_wac = Decimal(str(stock.average_cost))
    delta = Decimal(str(quantity_change)).quantize(Decimal("0.0001"))
    new_qty = (old_qty + delta).quantize(Decimal("0.0001"))

    if new_qty < 0:
        raise AppException(
            f"Insufficient stock for {product.name} in {warehouse.name} (available: {old_qty}, requested out: {abs(delta)})",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INSUFFICIENT_STOCK",
        )

    if delta > 0:
        effective_cost = Decimal(
            str(unit_cost if unit_cost is not None else (old_wac if old_wac > 0 else product.purchase_price))
        ).quantize(Decimal("0.0001"))
        if new_qty > 0:
            total_cost_value = (old_qty * old_wac) + (delta * effective_cost)
            stock.average_cost = (total_cost_value / new_qty).quantize(Decimal("0.0001"))
    else:
        effective_cost = (
            old_wac if old_wac > 0 else Decimal(str(unit_cost or product.purchase_price))
        ).quantize(Decimal("0.0001"))

    stock.quantity_on_hand = new_qty

    resolved_batch_id: Optional[int] = batch_id
    if batch_id is not None or batch_number:
        if batch_id is not None:
            batch = db.scalar(
                select(ProductBatch)
                .where(
                    ProductBatch.id == batch_id,
                    ProductBatch.company_id == company_id,
                    ProductBatch.product_id == product.id,
                    ProductBatch.warehouse_id == warehouse.id,
                )
                .with_for_update()
            )
            if not batch:
                raise AppException("Batch not found in warehouse", status_code=status.HTTP_404_NOT_FOUND)
        else:
            batch = db.scalar(
                select(ProductBatch)
                .where(
                    ProductBatch.company_id == company_id,
                    ProductBatch.product_id == product.id,
                    ProductBatch.warehouse_id == warehouse.id,
                    ProductBatch.batch_number == batch_number.strip(),
                )
                .with_for_update()
            )

        if delta > 0:
            if not batch:
                batch = ProductBatch(
                    company_id=company_id,
                    product_id=product.id,
                    warehouse_id=warehouse.id,
                    batch_number=batch_number.strip(),
                    manufacture_date=manufacture_date,
                    expiry_date=expiry_date,
                    quantity=Decimal("0.0000"),
                    cost_price=effective_cost.quantize(Decimal("0.01")),
                )
                db.add(batch)
                db.flush()
            batch.quantity = (Decimal(str(batch.quantity)) + delta).quantize(Decimal("0.0001"))
            if expiry_date:
                batch.expiry_date = expiry_date
            if manufacture_date:
                batch.manufacture_date = manufacture_date
            resolved_batch_id = batch.id
        else:
            if not batch:
                raise AppException(
                    f"Batch '{batch_number}' not found in {warehouse.name}",
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="BATCH_NOT_FOUND",
                )
            new_batch_qty = (Decimal(str(batch.quantity)) + delta).quantize(Decimal("0.0001"))
            if new_batch_qty < 0:
                raise AppException(
                    f"Insufficient batch stock for {batch.batch_number} (available: {batch.quantity})",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="INSUFFICIENT_BATCH_STOCK",
                )
            batch.quantity = new_batch_qty
            resolved_batch_id = batch.id

    tx = InventoryTransaction(
        company_id=company_id,
        product_id=product.id,
        warehouse_id=warehouse.id,
        batch_id=resolved_batch_id,
        transaction_type=transaction_type,
        reference_type=reference_type,
        reference_id=reference_id,
        reference_number=reference_number,
        quantity_change=delta,
        unit_cost=effective_cost,
        total_value=(abs(delta) * effective_cost).quantize(Decimal("0.01")),
        balance_after=new_qty,
        notes=notes,
        created_by=created_by,
    )
    db.add(tx)
    db.flush()

    if delta < 0:
        _maybe_emit_low_stock_notification(db, company_id, product)

    return tx


def record_direct_stock_movement(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    payload: StockMovementRequest,
    direction: str,
) -> InventoryTransaction:
    is_in = direction == "IN"
    ref_num = next_document_number(
        db,
        company_id=company_id,
        doc_type="STOCK_IN" if is_in else "STOCK_OUT",
        prefix="STKI" if is_in else "STKO",
    )
    tx = apply_stock_movement(
        db,
        company_id=company_id,
        product_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
        quantity_change=payload.quantity if is_in else -payload.quantity,
        transaction_type="STOCK_IN" if is_in else "STOCK_OUT",
        unit_cost=payload.unit_cost,
        batch_number=payload.batch_number,
        manufacture_date=payload.manufacture_date,
        expiry_date=payload.expiry_date,
        reference_type="MANUAL_MOVEMENT",
        reference_number=ref_num,
        notes=payload.notes,
        created_by=user_id,
    )
    record_audit_log(
        db,
        action="STOCK_IN" if is_in else "STOCK_OUT",
        module="inventory",
        user_id=user_id,
        company_id=company_id,
        record_id=tx.id,
        new_values={
            "reference": ref_num,
            "product_id": payload.product_id,
            "warehouse_id": payload.warehouse_id,
            "quantity": str(tx.quantity_change),
        },
    )
    db.commit()
    db.refresh(tx)
    return tx


def execute_stock_transfer(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    payload: StockTransferCreateRequest,
) -> StockTransfer:
    if payload.from_warehouse_id == payload.to_warehouse_id:
        raise AppException(
            "Source and destination warehouses must be different",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="SAME_WAREHOUSE_TRANSFER",
        )

    transfer_num = next_document_number(db, company_id=company_id, doc_type="STOCK_TRANSFER", prefix="TRF")
    transfer = StockTransfer(
        company_id=company_id,
        transfer_number=transfer_num,
        transfer_date=payload.transfer_date,
        from_warehouse_id=payload.from_warehouse_id,
        to_warehouse_id=payload.to_warehouse_id,
        status="COMPLETED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(transfer)
    db.flush()

    for line in payload.items:
        db.add(
            StockTransferItem(
                transfer_id=transfer.id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                quantity=line.quantity,
            )
        )
        batch_num = None
        exp_dt = None
        mfg_dt = None
        if line.batch_id:
            src_batch = db.scalar(select(ProductBatch).where(ProductBatch.id == line.batch_id))
            if src_batch:
                batch_num = src_batch.batch_number
                exp_dt = src_batch.expiry_date
                mfg_dt = src_batch.manufacture_date

        out_tx = apply_stock_movement(
            db,
            company_id=company_id,
            product_id=line.product_id,
            warehouse_id=payload.from_warehouse_id,
            quantity_change=-line.quantity,
            transaction_type="TRANSFER_OUT",
            batch_id=line.batch_id,
            reference_type="STOCK_TRANSFER",
            reference_id=transfer.id,
            reference_number=transfer_num,
            notes=f"Transfer to warehouse #{payload.to_warehouse_id}",
            created_by=user_id,
        )
        apply_stock_movement(
            db,
            company_id=company_id,
            product_id=line.product_id,
            warehouse_id=payload.to_warehouse_id,
            quantity_change=line.quantity,
            transaction_type="TRANSFER_IN",
            unit_cost=out_tx.unit_cost,
            batch_number=batch_num,
            manufacture_date=mfg_dt,
            expiry_date=exp_dt,
            reference_type="STOCK_TRANSFER",
            reference_id=transfer.id,
            reference_number=transfer_num,
            notes=f"Transfer from warehouse #{payload.from_warehouse_id}",
            created_by=user_id,
        )

    record_audit_log(
        db,
        action="STOCK_TRANSFER",
        module="inventory",
        user_id=user_id,
        company_id=company_id,
        record_id=transfer.id,
        new_values={"transfer_number": transfer_num, "items_count": len(payload.items)},
    )
    db.commit()
    db.refresh(transfer)
    return transfer


def execute_stock_adjustment(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    payload: StockAdjustmentCreateRequest,
) -> StockAdjustment:
    adj_num = next_document_number(db, company_id=company_id, doc_type="STOCK_ADJUSTMENT", prefix="ADJ")
    adjustment = StockAdjustment(
        company_id=company_id,
        adjustment_number=adj_num,
        adjustment_date=payload.adjustment_date,
        warehouse_id=payload.warehouse_id,
        reason=payload.reason.strip(),
        status="POSTED",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(adjustment)
    db.flush()

    for line in payload.items:
        tx = apply_stock_movement(
            db,
            company_id=company_id,
            product_id=line.product_id,
            warehouse_id=payload.warehouse_id,
            quantity_change=line.quantity_change,
            transaction_type="ADJUSTMENT_IN" if line.quantity_change > 0 else "ADJUSTMENT_OUT",
            unit_cost=line.unit_cost,
            batch_number=line.batch_number,
            reference_type="STOCK_ADJUSTMENT",
            reference_id=adjustment.id,
            reference_number=adj_num,
            notes=payload.reason.strip(),
            created_by=user_id,
        )
        db.add(
            StockAdjustmentItem(
                adjustment_id=adjustment.id,
                product_id=line.product_id,
                batch_id=tx.batch_id,
                quantity_change=line.quantity_change,
                unit_cost=tx.unit_cost,
            )
        )

    record_audit_log(
        db,
        action="STOCK_ADJUSTMENT",
        module="inventory",
        user_id=user_id,
        company_id=company_id,
        record_id=adjustment.id,
        new_values={"adjustment_number": adj_num, "reason": adjustment.reason},
    )
    db.commit()
    db.refresh(adjustment)
    return adjustment
