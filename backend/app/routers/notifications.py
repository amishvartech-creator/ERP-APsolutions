from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.models.core import Notification
from app.schemas.system import NotificationCreateRequest, NotificationReadToggleRequest
from app.services.notification_service import (
    create_system_notification,
    list_notifications,
    mark_all_notifications_read,
    scan_live_notifications,
    toggle_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["Notification Center"])


@router.get("")
def get_notifications(
    category: Optional[str] = Query(default=None),
    is_read: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("notifications", "view")),
    db: Session = Depends(get_db),
):
    return list_notifications(
        db,
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        category=category,
        is_read=is_read,
        search=search,
    )


@router.post("/scan")
def scan_alerts(
    ctx: AuthContext = Depends(require_permission("notifications", "view")),
    db: Session = Depends(get_db),
):
    return scan_live_notifications(db, company_id=ctx.company_id)


@router.post("/read-all")
def mark_all_read(
    ctx: AuthContext = Depends(require_permission("notifications", "edit")),
    db: Session = Depends(get_db),
):
    updated = mark_all_notifications_read(db, company_id=ctx.company_id, user_id=ctx.user.id)
    return {"marked_count": updated}


@router.post("", status_code=status.HTTP_201_CREATED)
def post_system_notification(
    payload: NotificationCreateRequest,
    ctx: AuthContext = Depends(require_permission("notifications", "edit")),
    db: Session = Depends(get_db),
):
    n = create_system_notification(db, company_id=ctx.company_id, payload=payload)
    return {"id": n.id, "category": n.category, "title": n.title}


@router.post("/{notif_id}/read")
def toggle_read(
    notif_id: int,
    payload: NotificationReadToggleRequest,
    ctx: AuthContext = Depends(require_permission("notifications", "edit")),
    db: Session = Depends(get_db),
):
    n = toggle_notification_read(
        db, company_id=ctx.company_id, user_id=ctx.user.id, notif_id=notif_id, is_read=payload.is_read
    )
    return {"id": n.id, "is_read": n.is_read}


@router.delete("/{notif_id}")
def delete_notification(
    notif_id: int,
    ctx: AuthContext = Depends(require_permission("notifications", "edit")),
    db: Session = Depends(get_db),
):
    n = db.scalar(
        select(Notification).where(
            Notification.id == notif_id,
            Notification.company_id == ctx.company_id,
            or_(Notification.user_id.is_(None), Notification.user_id == ctx.user.id),
        )
    )
    if not n:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    db.delete(n)
    db.commit()
    return {"success": True}
