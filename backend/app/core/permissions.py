from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.core import Company, Permission, Role, RolePermission, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Resolved request security context enforcing tenant isolation and RBAC."""

    user: User
    company_id: int
    roles: list[str]
    permissions: set[str]

    def has_permission(self, module: str, action: str) -> bool:
        if self.user.is_super_admin:
            return True
        return f"{module}:{action}" in self.permissions


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.scalar(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or unavailable",
        )
    return user


def resolve_user_companies(db: Session, user: User) -> list[Company]:
    if user.is_super_admin:
        return list(
            db.scalars(
                select(Company)
                .where(Company.deleted_at.is_(None), Company.is_active.is_(True))
                .order_by(Company.id.asc())
            ).all()
        )
    return list(
        db.scalars(
            select(Company)
            .join(UserRole, UserRole.company_id == Company.id)
            .where(
                UserRole.user_id == user.id,
                Company.deleted_at.is_(None),
                Company.is_active.is_(True),
            )
            .distinct()
            .order_by(Company.id.asc())
        ).all()
    )


def resolve_company_roles_and_permissions(
    db: Session, user: User, company_id: int
) -> tuple[list[str], set[str]]:
    if user.is_super_admin:
        all_perms = set(db.scalars(select(Permission.code)).all())
        return ["super_admin"], all_perms

    rows = db.execute(
        select(Role.slug, Permission.code)
        .select_from(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, Permission.id == RolePermission.permission_id)
        .where(UserRole.user_id == user.id, UserRole.company_id == company_id)
    ).all()

    roles = sorted({r[0] for r in rows if r[0]})
    permissions = {r[1] for r in rows if r[1]}
    return roles, permissions


def get_auth_context(
    x_company_id: Optional[int] = Header(default=None, alias="X-Company-ID"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthContext:
    companies = resolve_user_companies(db, user)
    allowed_ids = {c.id for c in companies}

    target_company_id = x_company_id or user.default_company_id
    if target_company_id is None and companies:
        target_company_id = companies[0].id

    if target_company_id is None or target_company_id not in allowed_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for the requested company context",
        )

    roles, permissions = resolve_company_roles_and_permissions(db, user, target_company_id)
    if not roles and not user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active role assigned for this company",
        )

    return AuthContext(
        user=user,
        company_id=target_company_id,
        roles=roles,
        permissions=permissions,
    )


def require_permission(module: str, action: str):
    """Dependency enforcing module:action RBAC permission within the active company."""

    def _guard(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not ctx.has_permission(module, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {module}:{action}",
            )
        return ctx

    return _guard
