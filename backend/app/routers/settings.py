from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.core import BackupLog, DocumentSequence, FinancialYear
from app.schemas.system import (
    BackupCreateRequest,
    DocumentSequenceUpdateRequest,
    FinancialYearCreateRequest,
    FinancialYearResponse,
    SettingGroup,
    SystemSettingUpdateRequest,
)
from app.services.settings_service import (
    activate_financial_year,
    close_financial_year,
    create_company_backup,
    create_financial_year,
    get_all_settings,
    list_audit_logs,
    list_login_activities,
    update_document_sequence,
    update_setting_group,
)
from app.utils.files import resolve_safe_upload

router = APIRouter(prefix="/settings", tags=["System Settings"])


@router.get("")
def read_settings(
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    return get_all_settings(db, company_id=ctx.company_id)


@router.get("/financial-years", response_model=list[FinancialYearResponse])
def list_financial_years(
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(FinancialYear)
            .where(FinancialYear.company_id == ctx.company_id)
            .order_by(FinancialYear.start_date.desc())
        ).all()
    )


@router.post("/financial-years", response_model=FinancialYearResponse, status_code=status.HTTP_201_CREATED)
def add_financial_year(
    payload: FinancialYearCreateRequest,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    return create_financial_year(db, company_id=ctx.company_id, user_id=ctx.user.id, payload=payload)


@router.post("/financial-years/{fy_id}/activate", response_model=FinancialYearResponse)
def set_active_financial_year(
    fy_id: int,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    return activate_financial_year(db, company_id=ctx.company_id, user_id=ctx.user.id, fy_id=fy_id)


@router.post("/financial-years/{fy_id}/close", response_model=FinancialYearResponse)
def mark_financial_year_closed(
    fy_id: int,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    return close_financial_year(db, company_id=ctx.company_id, user_id=ctx.user.id, fy_id=fy_id)


@router.get("/sequences")
def list_sequences(
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(DocumentSequence)
            .where(DocumentSequence.company_id == ctx.company_id)
            .order_by(DocumentSequence.doc_type.asc())
        ).all()
    )
    return [
        {
            "id": s.id,
            "doc_type": s.doc_type,
            "prefix": s.prefix,
            "current_number": s.current_number,
            "padding_length": s.padding_length,
        }
        for s in rows
    ]


@router.put("/sequences/{seq_id}")
def edit_sequence(
    seq_id: int,
    payload: DocumentSequenceUpdateRequest,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    s = update_document_sequence(
        db, company_id=ctx.company_id, user_id=ctx.user.id, seq_id=seq_id, payload=payload
    )
    return {
        "id": s.id,
        "doc_type": s.doc_type,
        "prefix": s.prefix,
        "current_number": s.current_number,
        "padding_length": s.padding_length,
    }


@router.get("/backups")
def list_backups(
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(BackupLog)
            .where(BackupLog.company_id == ctx.company_id)
            .order_by(BackupLog.id.desc())
        ).all()
    )
    return [
        {
            "id": b.id,
            "backup_filename": b.backup_filename,
            "size_bytes": b.size_bytes,
            "status": b.status,
            "notes": b.notes,
            "created_at": b.created_at,
        }
        for b in rows
    ]


@router.post("/backups", status_code=status.HTTP_201_CREATED)
def generate_backup(
    payload: BackupCreateRequest,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    b = create_company_backup(db, company_id=ctx.company_id, user_id=ctx.user.id, notes=payload.notes)
    return {
        "id": b.id,
        "backup_filename": b.backup_filename,
        "size_bytes": b.size_bytes,
        "status": b.status,
        "created_at": b.created_at,
    }


@router.get("/backups/{backup_id}/download")
def download_backup(
    backup_id: int,
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    b = db.scalar(
        select(BackupLog).where(BackupLog.id == backup_id, BackupLog.company_id == ctx.company_id)
    )
    if not b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup not found")
    safe_path = resolve_safe_upload("backups", b.backup_filename)
    return FileResponse(safe_path, filename=b.backup_filename, media_type="application/json")


@router.get("/audit-logs")
def get_audit_logs(
    module: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    return list_audit_logs(
        db, company_id=ctx.company_id, module=module, action=action, search=search
    )


@router.get("/login-activities")
def get_login_activities(
    ctx: AuthContext = Depends(require_permission("settings", "view")),
    db: Session = Depends(get_db),
):
    return list_login_activities(db, company_id=ctx.company_id)


@router.put("/{group}")
def save_setting_group(
    group: SettingGroup,
    payload: SystemSettingUpdateRequest,
    ctx: AuthContext = Depends(require_permission("settings", "edit")),
    db: Session = Depends(get_db),
):
    return update_setting_group(
        db, company_id=ctx.company_id, user_id=ctx.user.id, group=group, values=payload.values
    )
