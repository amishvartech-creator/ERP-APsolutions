from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import (
    AuthContext,
    get_auth_context,
    get_current_user,
    resolve_user_companies,
)
from app.core.rate_limit import limiter
from app.core.security import utcnow_naive
from app.models.core import LoginActivity, User, UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    AuthTokenResponse,
    ChangePasswordRequest,
    CompanySummary,
    ForgotPasswordRequest,
    LoginActivityResponse,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserSummary,
)
from app.services.auth_service import (
    change_user_password,
    create_password_reset_request,
    login_user,
    logout_user,
    refresh_user_session,
    register_user,
    reset_password_with_token,
    save_user_avatar,
)

settings = get_settings()
router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def register(request: Request, payload: RegisterRequest, db: Session = Depends(get_db)):
    return register_user(
        db,
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/login", response_model=AuthTokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)):
    return login_user(
        db,
        identifier=payload.email,
        password=payload.password,
        company_id=payload.company_id,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_token(
    request: Request,
    payload: RefreshTokenRequest,
    x_company_id: Optional[int] = Header(default=None, alias="X-Company-ID"),
    db: Session = Depends(get_db),
):
    return refresh_user_session(
        db,
        raw_refresh_token=payload.refresh_token,
        company_id=x_company_id,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    revoked = logout_user(
        db,
        user=user,
        raw_refresh_token=payload.refresh_token,
        all_sessions=payload.all_sessions,
    )
    return {"success": True, "revoked_sessions": revoked}


@router.post("/forgot-password")
@limiter.limit(settings.RATE_LIMIT_AUTH)
def forgot_password(
    request: Request, payload: ForgotPasswordRequest, db: Session = Depends(get_db)
):
    create_password_reset_request(db, payload.email)
    return {
        "success": True,
        "message": "If an account with that email exists, password reset instructions have been issued.",
    }


@router.post("/reset-password")
@limiter.limit(settings.RATE_LIMIT_AUTH)
def reset_password(
    request: Request, payload: ResetPasswordRequest, db: Session = Depends(get_db)
):
    reset_password_with_token(db, payload.token, payload.new_password)
    return {"success": True, "message": "Password has been reset successfully."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    change_user_password(db, user, payload.current_password, payload.new_password)
    return {"success": True, "message": "Password updated successfully."}


@router.get("/me", response_model=MeResponse)
def get_me(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    companies = resolve_user_companies(db, ctx.user)
    active = next((c for c in companies if c.id == ctx.company_id), companies[0])
    return MeResponse(
        user=UserSummary.model_validate(ctx.user),
        active_company=CompanySummary.model_validate(active),
        companies=[CompanySummary.model_validate(c) for c in companies],
        roles=ctx.roles,
        permissions=sorted(ctx.permissions),
    )


@router.put("/me", response_model=UserSummary)
def update_me(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.full_name = payload.full_name.strip()
    user.phone = payload.phone
    if payload.default_company_id is not None:
        allowed_ids = {c.id for c in resolve_user_companies(db, user)}
        if payload.default_company_id not in allowed_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot set default company outside assigned companies",
            )
        user.default_company_id = payload.default_company_id
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    avatar_url = await save_user_avatar(db, user, file)
    return {"success": True, "avatar_url": avatar_url}


@router.get("/avatars/{filename}")
def get_avatar(filename: str):
    safe_name = Path(filename).name
    target = (Path(settings.UPLOAD_DIR) / "avatars" / safe_name).resolve()
    base_dir = (Path(settings.UPLOAD_DIR) / "avatars").resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found")
    return FileResponse(target)


@router.get("/sessions", response_model=list[AuthSessionResponse])
def list_my_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .order_by(UserSession.created_at.desc())
            .limit(20)
        ).all()
    )


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess = db.scalar(
        select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id)
    )
    if not sess:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    sess.revoked_at = utcnow_naive()
    db.commit()
    return {"success": True}


@router.get("/login-activity", response_model=list[LoginActivityResponse])
def list_login_activity(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(LoginActivity)
            .where(LoginActivity.user_id == user.id)
            .order_by(LoginActivity.created_at.desc())
            .limit(50)
        ).all()
    )
