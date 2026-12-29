from decimal import Decimal
from io import BytesIO
from typing import Optional

import barcode
from barcode.writer import SVGWriter
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import utcnow_naive
from app.models.inventory import (
    InventoryTransaction,
    Product,
    ProductCategory,
    Unit,
    Warehouse,
    WarehouseStock,
)
from app.schemas.masters import (
    CategoryCreateRequest,
    CategoryResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
    UnitCreateRequest,
    UnitResponse,
    WarehouseSummaryResponse,
)
from app.services.audit_service import record_audit_log
from app.utils.excel import build_excel_response
from app.utils.files import resolve_safe_upload, save_validated_image

settings = get_settings()
router = APIRouter(prefix="/products", tags=["Products & Catalog"])


def _stock_map_for_products(db: Session, company_id: int, product_ids: list[int]) -> dict[int, Decimal]:
    if not product_ids:
        return {}
    rows = db.execute(
        select(
            WarehouseStock.product_id,
            func.coalesce(func.sum(WarehouseStock.quantity_on_hand), 0),
        )
        .where(WarehouseStock.company_id == company_id, WarehouseStock.product_id.in_(product_ids))
        .group_by(WarehouseStock.product_id)
    ).all()
    return {pid: Decimal(str(qty)).quantize(Decimal("0.0001")) for pid, qty in rows}


def _to_product_response(product: Product, stock_qty: Decimal) -> ProductResponse:
    dto = ProductResponse.model_validate(product)
    dto.current_stock = stock_qty
    return dto


# ---------------- Categories ----------------
@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(ProductCategory)
            .where(ProductCategory.company_id == ctx.company_id, ProductCategory.deleted_at.is_(None))
            .order_by(ProductCategory.name.asc())
        ).all()
    )


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    ctx: AuthContext = Depends(require_permission("products", "create")),
    db: Session = Depends(get_db),
):
    dup = db.scalar(
        select(ProductCategory).where(
            ProductCategory.company_id == ctx.company_id,
            ProductCategory.code == payload.code.upper(),
        )
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category code already exists")
    cat = ProductCategory(
        company_id=ctx.company_id,
        parent_id=payload.parent_id,
        code=payload.code.upper(),
        name=payload.name.strip(),
        description=payload.description,
        is_active=payload.is_active,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: int,
    ctx: AuthContext = Depends(require_permission("products", "delete")),
    db: Session = Depends(get_db),
):
    cat = db.scalar(
        select(ProductCategory).where(
            ProductCategory.id == category_id,
            ProductCategory.company_id == ctx.company_id,
            ProductCategory.deleted_at.is_(None),
        )
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    cat.deleted_at = utcnow_naive()
    cat.is_active = False
    db.commit()
    return {"success": True}


# ---------------- Units ----------------
@router.get("/units", response_model=list[UnitResponse])
def list_units(
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(Unit)
            .where(Unit.company_id == ctx.company_id, Unit.deleted_at.is_(None))
            .order_by(Unit.name.asc())
        ).all()
    )


@router.post("/units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: UnitCreateRequest,
    ctx: AuthContext = Depends(require_permission("products", "create")),
    db: Session = Depends(get_db),
):
    dup = db.scalar(
        select(Unit).where(
            Unit.company_id == ctx.company_id, Unit.short_name == payload.short_name.upper()
        )
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Unit short name already exists")
    unit = Unit(
        company_id=ctx.company_id,
        name=payload.name.strip(),
        short_name=payload.short_name.upper(),
        allow_decimal=payload.allow_decimal,
    )
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return unit


@router.get("/warehouses", response_model=list[WarehouseSummaryResponse])
def list_product_warehouses(
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(Warehouse)
            .where(
                Warehouse.company_id == ctx.company_id,
                Warehouse.deleted_at.is_(None),
                Warehouse.is_active.is_(True),
            )
            .order_by(Warehouse.is_default.desc(), Warehouse.name.asc())
        ).all()
    )


# ---------------- Products Export ----------------
@router.get("/export")
def export_products_excel(
    ctx: AuthContext = Depends(require_permission("products", "export")),
    db: Session = Depends(get_db),
):
    products = list(
        db.scalars(
            select(Product)
            .where(Product.company_id == ctx.company_id, Product.deleted_at.is_(None))
            .order_by(Product.name.asc())
        ).all()
    )
    stock_map = _stock_map_for_products(db, ctx.company_id, [p.id for p in products])
    return build_excel_response(
        filename="products.xlsx",
        sheet_title="Products",
        headers=[
            "Code",
            "Name",
            "SKU",
            "Barcode",
            "HSN/SAC",
            "Brand",
            "Purchase Price",
            "Selling Price",
            "GST %",
            "Current Stock",
            "Min Stock",
            "Status",
        ],
        rows=[
            [
                p.product_code,
                p.name,
                p.sku,
                p.barcode or "",
                p.hsn_sac_code or "",
                p.brand or "",
                p.purchase_price,
                p.selling_price,
                p.gst_rate,
                stock_map.get(p.id, Decimal("0.0000")),
                p.min_stock_level,
                p.status,
            ]
            for p in products
        ],
    )


@router.get("/images/{filename}")
def get_product_image(filename: str):
    return FileResponse(resolve_safe_upload("products", filename))


# ---------------- Products CRUD ----------------
@router.get("")
def list_products(
    search: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    low_stock_only: bool = Query(default=False),
    sort_by: str = Query(default="id"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    stmt = select(Product).where(
        Product.company_id == ctx.company_id, Product.deleted_at.is_(None)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(like),
                Product.sku.ilike(like),
                Product.barcode.ilike(like),
                Product.brand.ilike(like),
                Product.product_code.ilike(like),
            )
        )
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if status_filter:
        stmt = stmt.where(Product.status == status_filter)

    sort_col = {
        "name": Product.name,
        "sku": Product.sku,
        "selling_price": Product.selling_price,
        "created_at": Product.created_at,
    }.get(sort_by, Product.id)
    stmt = stmt.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    all_matching = list(db.scalars(stmt).all())
    stock_map = _stock_map_for_products(db, ctx.company_id, [p.id for p in all_matching])
    if low_stock_only:
        all_matching = [
            p
            for p in all_matching
            if p.min_stock_level > 0 and stock_map.get(p.id, Decimal("0")) <= p.min_stock_level
        ]

    total = len(all_matching)
    page_rows = all_matching[(page - 1) * page_size : page * page_size]
    return {
        "items": [_to_product_response(p, stock_map.get(p.id, Decimal("0.0000"))) for p in page_rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreateRequest,
    ctx: AuthContext = Depends(require_permission("products", "create")),
    db: Session = Depends(get_db),
):
    sku = payload.sku.strip().upper()
    dup_sku = db.scalar(
        select(Product).where(Product.company_id == ctx.company_id, Product.sku == sku)
    )
    if dup_sku:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU already exists")

    count = db.scalar(select(func.count(Product.id)).where(Product.company_id == ctx.company_id)) or 0
    product_code = (payload.product_code or f"PRD-{count + 1:04d}").strip().upper()

    wh_id = payload.default_warehouse_id
    if not wh_id:
        default_wh = db.scalar(
            select(Warehouse)
            .where(Warehouse.company_id == ctx.company_id, Warehouse.deleted_at.is_(None))
            .order_by(Warehouse.is_default.desc(), Warehouse.id.asc())
        )
        wh_id = default_wh.id if default_wh else None

    product = Product(
        company_id=ctx.company_id,
        product_code=product_code,
        name=payload.name.strip(),
        sku=sku,
        barcode=payload.barcode,
        hsn_sac_code=payload.hsn_sac_code,
        category_id=payload.category_id,
        subcategory_id=payload.subcategory_id,
        brand=payload.brand,
        unit_id=payload.unit_id,
        default_warehouse_id=wh_id,
        purchase_price=payload.purchase_price,
        selling_price=payload.selling_price,
        gst_rate=payload.gst_rate,
        tax_inclusive=payload.tax_inclusive,
        opening_stock=payload.opening_stock,
        min_stock_level=payload.min_stock_level,
        track_batch=payload.track_batch,
        track_expiry=payload.track_expiry,
        description=payload.description,
        status=payload.status,
    )
    db.add(product)
    db.flush()

    if not product.barcode:
        product.barcode = f"AP{ctx.company_id:02d}{product.id:08d}"

    current_qty = Decimal("0.0000")
    if payload.opening_stock > 0 and wh_id:
        current_qty = payload.opening_stock
        db.add(
            WarehouseStock(
                company_id=ctx.company_id,
                product_id=product.id,
                warehouse_id=wh_id,
                quantity_on_hand=payload.opening_stock,
                average_cost=payload.purchase_price,
            )
        )
        db.add(
            InventoryTransaction(
                company_id=ctx.company_id,
                product_id=product.id,
                warehouse_id=wh_id,
                transaction_type="OPENING",
                reference_type="PRODUCT",
                reference_id=product.id,
                reference_number=product.product_code,
                quantity_change=payload.opening_stock,
                unit_cost=payload.purchase_price,
                total_value=(payload.opening_stock * payload.purchase_price).quantize(Decimal("0.01")),
                balance_after=payload.opening_stock,
                notes="Initial opening stock on product creation",
                created_by=ctx.user.id,
            )
        )

    record_audit_log(
        db,
        action="CREATE",
        module="products",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=product.id,
        new_values={"sku": product.sku, "name": product.name, "opening_stock": str(current_qty)},
    )
    db.commit()
    db.refresh(product)
    return _to_product_response(product, current_qty)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    stock_map = _stock_map_for_products(db, ctx.company_id, [product.id])
    return _to_product_response(product, stock_map.get(product.id, Decimal("0.0000")))


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    ctx: AuthContext = Depends(require_permission("products", "edit")),
    db: Session = Depends(get_db),
):
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    sku = payload.sku.strip().upper()
    dup_sku = db.scalar(
        select(Product).where(
            Product.company_id == ctx.company_id,
            Product.sku == sku,
            Product.id != product.id,
        )
    )
    if dup_sku:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU already exists")

    for field, val in payload.model_dump().items():
        if field == "sku":
            val = sku
        setattr(product, field, val)

    record_audit_log(
        db,
        action="UPDATE",
        module="products",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=product.id,
        new_values={"sku": product.sku, "name": product.name},
    )
    db.commit()
    db.refresh(product)
    stock_map = _stock_map_for_products(db, ctx.company_id, [product.id])
    return _to_product_response(product, stock_map.get(product.id, Decimal("0.0000")))


@router.delete("/{product_id}")
def delete_product(
    product_id: int,
    ctx: AuthContext = Depends(require_permission("products", "delete")),
    db: Session = Depends(get_db),
):
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    product.deleted_at = utcnow_naive()
    product.status = "INACTIVE"
    record_audit_log(
        db,
        action="DELETE",
        module="products",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=product.id,
    )
    db.commit()
    return {"success": True}


@router.get("/{product_id}/barcode")
def get_product_barcode_svg(
    product_id: int,
    ctx: AuthContext = Depends(require_permission("products", "view")),
    db: Session = Depends(get_db),
):
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    code_val = product.barcode or product.sku
    code128 = barcode.get("code128", code_val, writer=SVGWriter())
    buf = BytesIO()
    code128.write(buf, options={"write_text": True, "module_height": 12.0})
    return Response(content=buf.getvalue(), media_type="image/svg+xml")


@router.post("/{product_id}/image")
async def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission("products", "edit")),
    db: Session = Depends(get_db),
):
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.company_id == ctx.company_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    filename = await save_validated_image(file, "products")
    product.image_url = f"{settings.API_V1_PREFIX}/products/images/{filename}"
    db.commit()
    return {"success": True, "image_url": product.image_url}
