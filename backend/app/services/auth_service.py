from datetime import timedelta
from pathlib import Path
from typing import Optional
from uuid import uuid4

import jwt
from fastapi import UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.permissions import (
    resolve_company_roles_and_permissions,
    resolve_user_companies,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    utcnow_naive,
    verify_password,
)
from app.models.core import (
    Company,
    LoginActivity,
    PasswordResetToken,
    Role,
    User,
    UserRole,
    UserSession,
)
from app.schemas.auth import (
    AuthTokenResponse,
    CompanySummary,
    RegisterRequest,
    UserSummary,
)
from app.services.audit_service import record_audit_log

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _build_token_response(
    db: Session,
    user: User,
    company_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    existing_session: Optional[UserSession] = None,
) -> AuthTokenResponse:
    settings = get_settings()
    companies = resolve_user_companies(db, user)
    if not companies:
        raise AppException(
            "User does not belong to any active company",
            status_code=status.HTTP_403_FORBIDDEN,
            code="NO_COMPANY_ACCESS",
        )

    company_by_id = {c.id: c for c in companies}
    target_id = company_id or user.default_company_id or companies[0].id
    if target_id not in company_by_id:
        target_id = companies[0].id
    active_company = company_by_id[target_id]

    roles, permissions = resolve_company_roles_and_permissions(db, user, active_company.id)
    if not roles and not user.is_super_admin:
        raise AppException(
            "No active role assigned for this company",
            status_code=status.HTTP_403_FORBIDDEN,
            code="NO_ROLE_ASSIGNED",
        )

    now = utcnow_naive()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    if existing_session is None:
        session_row = UserSession(
            user_id=user.id,
            refresh_token_hash="pending",
            ip_address=ip_address,
            user_agent=user_agent[:255] if user_agent else None,
            expires_at=expires_at,
        )
        db.add(session_row)
        db.flush()
    else:
        session_row = existing_session
        session_row.expires_at = expires_at
        session_row.ip_address = ip_address or session_row.ip_address
        session_row.user_agent = (user_agent[:255] if user_agent else session_row.user_agent)

    refresh_token = create_refresh_token(user.id, session_id=session_row.id)
    session_row.refresh_token_hash = hash_token(refresh_token)

    access_token = create_access_token(
        user.id,
        extra_claims={"cid": active_company.id, "roles": roles},
    )

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserSummary.model_validate(user),
        active_company=CompanySummary.model_validate(active_company),
        companies=[CompanySummary.model_validate(c) for c in companies],
        roles=roles,
        permissions=sorted(permissions),
    )


def register_user(
    db: Session,
    payload: RegisterRequest,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuthTokenResponse:
    existing = db.scalar(
        select(User).where(
            or_(User.email == payload.email.lower(), User.username == payload.username)
        )
    )
    if existing:
        raise AppException(
            "An account with this email or username already exists",
            status_code=status.HTTP_409_CONFLICT,
            code="USER_EXISTS",
        )

    default_company = db.scalar(
        select(Company)
        .where(Company.deleted_at.is_(None), Company.is_active.is_(True))
        .order_by(Company.id.asc())
    )
    if not default_company:
        raise AppException(
            "System is not initialized with an active company",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="NO_DEFAULT_COMPANY",
        )

    default_role = db.scalar(
        select(Role).where(Role.company_id.is_(None), Role.slug == "viewer")
    )
    if not default_role:
        raise AppException(
            "Default RBAC roles are not seeded",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="ROLES_NOT_SEEDED",
        )

    user = User(
        email=payload.email.lower(),
        username=payload.username,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        is_active=True,
        is_verified=True,
        is_super_admin=False,
        default_company_id=default_company.id,
        last_login_at=utcnow_naive(),
    )
    db.add(user)
    db.flush()

    db.add(UserRole(user_id=user.id, role_id=default_role.id, company_id=default_company.id))
    db.flush()
    db.add(
        LoginActivity(
            user_id=user.id,
            company_id=default_company.id,
            email_attempted=user.email,
            ip_address=ip_address,
            user_agent=user_agent[:255] if user_agent else None,
            status="SUCCESS",
        )
    )
    record_audit_log(
        db,
        action="REGISTER",
        module="auth",
        user_id=user.id,
        company_id=default_company.id,
        record_id=user.id,
        new_values={"email": user.email, "username": user.username, "role": "viewer"},
        ip_address=ip_address,
        user_agent=user_agent,
    )

    resp = _build_token_response(
        db, user, company_id=default_company.id, ip_address=ip_address, user_agent=user_agent
    )
    db.commit()
    return resp


def login_user(
    db: Session,
    identifier: str,
    password: str,
    company_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuthTokenResponse:
    ident = identifier.strip()
    user = db.scalar(
        select(User).where(
            User.deleted_at.is_(None),
            or_(User.email == ident.lower(), User.username == ident),
        )
    )
    now = utcnow_naive()

    if not user:
        db.add(
            LoginActivity(
                user_id=None,
                company_id=company_id,
                email_attempted=ident,
                ip_address=ip_address,
                user_agent=user_agent[:255] if user_agent else None,
                status="FAILED",
                failure_reason="Unknown account",
            )
        )
        db.commit()
        raise AppException(
            "Invalid email/username or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
        )

    if user.locked_until and user.locked_until > now:
        db.add(
            LoginActivity(
                user_id=user.id,
                company_id=user.default_company_id,
                email_attempted=ident,
                ip_address=ip_address,
                user_agent=user_agent[:255] if user_agent else None,
                status="LOCKED",
                failure_reason="Account temporarily locked",
            )
        )
        db.commit()
        raise AppException(
            "Account temporarily locked due to repeated failed attempts. Try again later.",
            status_code=status.HTTP_423_LOCKED,
            code="ACCOUNT_LOCKED",
        )

    if not user.is_active:
        db.add(
            LoginActivity(
                user_id=user.id,
                company_id=user.default_company_id,
                email_attempted=ident,
                ip_address=ip_address,
                user_agent=user_agent[:255] if user_agent else None,
                status="FAILED",
                failure_reason="Account deactivated",
            )
        )
        db.commit()
        raise AppException(
            "User account is deactivated. Contact your administrator.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="ACCOUNT_INACTIVE",
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.add(
            LoginActivity(
                user_id=user.id,
                company_id=user.default_company_id,
                email_attempted=ident,
                ip_address=ip_address,
                user_agent=user_agent[:255] if user_agent else None,
                status="FAILED",
                failure_reason="Invalid password",
            )
        )
        db.commit()
        raise AppException(
            "Invalid email/username or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    resp = _build_token_response(
        db, user, company_id=company_id, ip_address=ip_address, user_agent=user_agent
    )
    db.add(
        LoginActivity(
            user_id=user.id,
            company_id=resp.active_company.id,
            email_attempted=user.email,
            ip_address=ip_address,
            user_agent=user_agent[:255] if user_agent else None,
            status="SUCCESS",
        )
    )
    db.commit()
    return resp


def refresh_user_session(
    db: Session,
    raw_refresh_token: str,
    company_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuthTokenResponse:
    try:
        payload = decode_refresh_token(raw_refresh_token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppException(
            "Invalid or expired refresh token",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_REFRESH_TOKEN",
        ) from exc

    token_digest = hash_token(raw_refresh_token)
    session_row = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_digest)
    )
    now = utcnow_naive()

    if not session_row:
        raise AppException(
            "Session not found or already rotated",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="SESSION_NOT_FOUND",
        )

    if session_row.revoked_at is not None or session_row.expires_at <= now:
        raise AppException(
            "Refresh session expired or revoked",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="SESSION_REVOKED",
        )

    user = db.scalar(
        select(User).where(User.id == user_id, User.deleted_at.is_(None), User.is_active.is_(True))
    )
    if not user:
        raise AppException(
            "User account unavailable",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="USER_UNAVAILABLE",
        )

    session_row.revoked_at = now
    resp = _build_token_response(
        db,
        user,
        company_id=company_id,
        ip_address=ip_address,
        user_agent=user_agent,
        existing_session=None,
    )
    db.commit()
    return resp


def logout_user(
    db: Session,
    user: User,
    raw_refresh_token: Optional[str] = None,
    all_sessions: bool = False,
) -> int:
    now = utcnow_naive()
    revoked_count = 0
    if all_sessions or not raw_refresh_token:
        sessions = db.scalars(
            select(UserSession).where(
                UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
            )
        ).all()
        for sess in sessions:
            sess.revoked_at = now
            revoked_count += 1
    else:
        digest = hash_token(raw_refresh_token)
        sess = db.scalar(
            select(UserSession).where(
                UserSession.user_id == user.id,
                UserSession.refresh_token_hash == digest,
                UserSession.revoked_at.is_(None),
            )
        )
        if sess:
            sess.revoked_at = now
            revoked_count = 1
    db.commit()
    return revoked_count


def create_password_reset_request(db: Session, email: str) -> Optional[str]:
    user = db.scalar(
        select(User).where(User.email == email.lower(), User.deleted_at.is_(None))
    )
    if not user:
        return None

    raw_token = generate_secure_token(32)
    reset_row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=utcnow_naive() + timedelta(minutes=15),
    )
    db.add(reset_row)
    record_audit_log(
        db,
        action="FORGOT_PASSWORD",
        module="auth",
        user_id=user.id,
        company_id=user.default_company_id,
        record_id=user.id,
    )
    db.commit()
    return raw_token


def reset_password_with_token(db: Session, raw_token: str, new_password: str) -> None:
    digest = hash_token(raw_token)
    now = utcnow_naive()
    token_row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == digest)
    )
    if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
        raise AppException(
            "Password reset token is invalid or expired",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_RESET_TOKEN",
        )

    user = db.scalar(select(User).where(User.id == token_row.user_id, User.deleted_at.is_(None)))
    if not user:
        raise AppException("User account not found", status_code=status.HTTP_404_NOT_FOUND)

    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    token_row.used_at = now

    active_sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now

    record_audit_log(
        db,
        action="RESET_PASSWORD",
        module="auth",
        user_id=user.id,
        company_id=user.default_company_id,
        record_id=user.id,
    )
    db.commit()


def change_user_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise AppException(
            "Current password is incorrect",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INCORRECT_PASSWORD",
        )
    if current_password == new_password:
        raise AppException(
            "New password must differ from the current password",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="PASSWORD_UNCHANGED",
        )

    user.password_hash = hash_password(new_password)
    now = utcnow_naive()
    for sess in db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).all():
        sess.revoked_at = now

    record_audit_log(
        db,
        action="CHANGE_PASSWORD",
        module="auth",
        user_id=user.id,
        company_id=user.default_company_id,
        record_id=user.id,
    )
    db.commit()


def _detect_image_extension(content: bytes) -> Optional[str]:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


async def save_user_avatar(db: Session, user: User, file: UploadFile) -> str:
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise AppException(
            f"Avatar exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            code="FILE_TOO_LARGE",
        )

    ext = _detect_image_extension(raw_bytes)
    if not ext:
        raise AppException(
            "Unsupported image file. Only valid PNG, JPEG, or WebP images are permitted.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_IMAGE_FORMAT",
        )

    avatar_dir = Path(settings.UPLOAD_DIR) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}.{ext}"
    target_path = avatar_dir / filename
    target_path.write_bytes(raw_bytes)

    avatar_url = f"{settings.API_V1_PREFIX}/auth/avatars/{filename}"
    user.avatar_url = avatar_url
    db.commit()
    return avatar_url
