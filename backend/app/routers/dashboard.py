from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.schemas.dashboard import DashboardRangePreset, DashboardResponse
from app.services.dashboard_service import get_dashboard_data

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    range_preset: DashboardRangePreset = Query(default="this_month", alias="range"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    ctx: AuthContext = Depends(require_permission("dashboard", "view")),
    db: Session = Depends(get_db),
):
    return get_dashboard_data(
        db=db,
        company_id=ctx.company_id,
        preset=range_preset,
        start_date=start_date,
        end_date=end_date,
    )
