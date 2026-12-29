from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission, resolve_user_companies
from app.core.security import utcnow_naive
from app.core.seed import seed_company_defaults
from app.models.core import Company, Role, UserRole
from app.schemas.masters import CompanyCreateRequest, CompanyResponse, CompanyUpdateRequest
from app.services.audit_service import record_audit_log
from app.utils.files import resolve_safe_upload, save_validated_image

settings = get_settings()
router = APIRouter(prefix="/companies", tags=["Companies"])


@router.get("", response_model=list[CompanyResponse])
def list_companies(
    ctx: AuthContext = Depends(require_permission("companies", "view")),
    db: Session = Depends(get_db),
):
    if ctx.user.is_super_admin:
        return list(
            db.scalars(
                select(Company).where(Company.deleted_at.is_(None)).order_by(Company.id.asc())
            ).all()
        )
    return resolve_user_companies(db, ctx.user)


@router.post("", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreateRequest,
    ctx: AuthContext = Depends(require_permission("companies", "create")),
    db: Session = Depends(get_db),
):
    exists = db.scalar(select(Company).where(Company.code == payload.code.upper()))
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Company code already exists")

    company = Company(
        code=payload.code.upper(),
        name=payload.name.strip(),
        gst_number=payload.gst_number,
        pan_number=payload.pan_number,
        email=str(payload.email) if payload.email else None,
        contact_number=payload.contact_number,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        state_code=payload.state_code,
        country=payload.country,
        postal_code=payload.postal_code,
        financial_year=payload.financial_year,
        currency=payload.currency.upper(),
        currency_symbol=payload.currency_symbol,
        timezone=payload.timezone,
        invoice_prefix=payload.invoice_prefix.upper(),
        is_active=payload.is_active,
    )
    db.add(company)
    db.flush()

    seed_company_defaults(db, company.id)

    if not ctx.user.is_super_admin:
        admin_role = db.scalar(select(Role).where(Role.company_id.is_(None), Role.slug == "admin"))
        if admin_role:
            db.add(UserRole(user_id=ctx.user.id, role_id=admin_role.id, company_id=company.id))

    record_audit_log(
        db,
        action="CREATE",
        module="companies",
        user_id=ctx.user.id,
        company_id=company.id,
        record_id=company.id,
        new_values={"code": company.code, "name": company.name},
    )
    db.commit()
    db.refresh(company)
    return company


@router.get("/logos/{filename}")
def get_company_logo(filename: str):
    return FileResponse(resolve_safe_upload("logos", filename))


@router.get("/{company_id}", response_model=CompanyResponse)
def get_company(
    company_id: int,
    ctx: AuthContext = Depends(require_permission("companies", "view")),
    db: Session = Depends(get_db),
):
    allowed_ids = {c.id for c in resolve_user_companies(db, ctx.user)}
    if company_id not in allowed_ids and not ctx.user.is_super_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    company = db.scalar(select(Company).where(Company.id == company_id, Company.deleted_at.is_(None)))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


@router.put("/{company_id}", response_model=CompanyResponse)
def update_company(
    company_id: int,
    payload: CompanyUpdateRequest,
    ctx: AuthContext = Depends(require_permission("companies", "edit")),
    db: Session = Depends(get_db),
):
    allowed_ids = {c.id for c in resolve_user_companies(db, ctx.user)}
    if company_id not in allowed_ids and not ctx.user.is_super_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    company = db.scalar(select(Company).where(Company.id == company_id, Company.deleted_at.is_(None)))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    for field, val in payload.model_dump().items():
        if field == "email" and val is not None:
            val = str(val)
        if field in {"currency", "invoice_prefix"} and val:
            val = val.upper()
        setattr(company, field, val)

    record_audit_log(
        db,
        action="UPDATE",
        module="companies",
        user_id=ctx.user.id,
        company_id=company.id,
        record_id=company.id,
        new_values={"name": company.name, "currency": company.currency},
    )
    db.commit()
    db.refresh(company)
    return company


@router.post("/{company_id}/logo")
async def upload_company_logo(
    company_id: int,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission("companies", "edit")),
    db: Session = Depends(get_db),
):
    company = db.scalar(select(Company).where(Company.id == company_id, Company.deleted_at.is_(None)))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    if not ctx.user.is_super_admin and company.id != ctx.company_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    filename = await save_validated_image(file, "logos")
    company.logo_url = f"{settings.API_V1_PREFIX}/companies/logos/{filename}"
    db.commit()
    return {"success": True, "logo_url": company.logo_url}


@router.delete("/{company_id}")
def delete_company(
    company_id: int,
    ctx: AuthContext = Depends(require_permission("companies", "delete")),
    db: Session = Depends(get_db),
):
    if company_id == ctx.company_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Switch to another company before deleting the currently active company",
        )
    active_count = db.scalar(
        select(func.count(Company.id)).where(Company.deleted_at.is_(None), Company.is_active.is_(True))
    ) or 0
    if active_count <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the last remaining active company",
        )
    company = db.scalar(select(Company).where(Company.id == company_id, Company.deleted_at.is_(None)))
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    company.deleted_at = utcnow_naive()
    company.is_active = False
    record_audit_log(
        db,
        action="DELETE",
        module="companies",
        user_id=ctx.user.id,
        company_id=company.id,
        record_id=company.id,
    )
    db.commit()
    return {"success": True}
