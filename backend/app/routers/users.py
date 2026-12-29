from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import AuthContext, require_permission
from app.core.security import hash_password, utcnow_naive
from app.models.core import Permission, Role, RolePermission, User, UserRole
from app.schemas.auth import (
    PermissionResponse,
    RoleCreateRequest,
    RolePermissionsUpdateRequest,
    RoleResponse,
    UserCreateRequest,
    UserStatusPatchRequest,
    UserUpdateRequest,
    UserWithRolesResponse,
)
from app.services.audit_service import record_audit_log

users_router = APIRouter(prefix="/users", tags=["Users"])
roles_router = APIRouter(prefix="/roles", tags=["Roles & Permissions"])


def _serialize_user_with_roles(db: Session, user: User, company_id: int) -> UserWithRolesResponse:
    role_slugs = list(
        db.scalars(
            select(Role.slug)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id, UserRole.company_id == company_id)
        ).all()
    )
    return UserWithRolesResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        phone=user.phone,
        avatar_url=user.avatar_url,
        is_active=user.is_active,
        is_super_admin=user.is_super_admin,
        default_company_id=user.default_company_id,
        last_login_at=user.last_login_at,
        roles=sorted(role_slugs),
        created_at=user.created_at,
    )


def _resolve_roles_by_slug(db: Session, company_id: int, slugs: list[str], allow_super_admin: bool) -> list[Role]:
    roles = list(
        db.scalars(
            select(Role).where(
                Role.slug.in_(slugs),
                or_(Role.company_id.is_(None), Role.company_id == company_id),
            )
        ).all()
    )
    found_slugs = {r.slug for r in roles}
    missing = set(slugs) - found_slugs
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown roles: {sorted(missing)}",
        )
    if "super_admin" in found_slugs and not allow_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admins may assign the super_admin role",
        )
    return roles


@users_router.get("")
def list_users(
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("users", "view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(UserRole.company_id == ctx.company_id, User.deleted_at.is_(None))
        .distinct()
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.username.ilike(like),
            )
        )
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = list(
        db.scalars(
            stmt.order_by(User.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
    )
    return {
        "items": [_serialize_user_with_roles(db, u, ctx.company_id) for u in users],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@users_router.post("", response_model=UserWithRolesResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    ctx: AuthContext = Depends(require_permission("users", "create")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(User).where(or_(User.email == payload.email.lower(), User.username == payload.username))
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email or username already exists")

    roles = _resolve_roles_by_slug(db, ctx.company_id, payload.role_slugs, ctx.user.is_super_admin)

    user = User(
        email=payload.email.lower(),
        username=payload.username,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        is_active=payload.is_active,
        is_verified=True,
        is_super_admin=False,
        default_company_id=ctx.company_id,
    )
    db.add(user)
    db.flush()

    for r in roles:
        db.add(UserRole(user_id=user.id, role_id=r.id, company_id=ctx.company_id))

    record_audit_log(
        db,
        action="CREATE",
        module="users",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=user.id,
        new_values={"email": user.email, "roles": [r.slug for r in roles]},
    )
    db.commit()
    db.refresh(user)
    return _serialize_user_with_roles(db, user, ctx.company_id)


@users_router.get("/{user_id}", response_model=UserWithRolesResponse)
def get_user(
    user_id: int,
    ctx: AuthContext = Depends(require_permission("users", "view")),
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(User.id == user_id, UserRole.company_id == ctx.company_id, User.deleted_at.is_(None))
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found in company")
    return _serialize_user_with_roles(db, user, ctx.company_id)


@users_router.put("/{user_id}", response_model=UserWithRolesResponse)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    ctx: AuthContext = Depends(require_permission("users", "edit")),
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(User.id == user_id, UserRole.company_id == ctx.company_id, User.deleted_at.is_(None))
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.full_name = payload.full_name.strip()
    user.phone = payload.phone
    user.is_active = payload.is_active

    if payload.role_slugs is not None:
        roles = _resolve_roles_by_slug(db, ctx.company_id, payload.role_slugs, ctx.user.is_super_admin)
        old_assignments = db.scalars(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.company_id == ctx.company_id)
        ).all()
        for ur in old_assignments:
            db.delete(ur)
        db.flush()
        for r in roles:
            db.add(UserRole(user_id=user.id, role_id=r.id, company_id=ctx.company_id))

    record_audit_log(
        db,
        action="UPDATE",
        module="users",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=user.id,
        new_values={"full_name": user.full_name, "is_active": user.is_active},
    )
    db.commit()
    db.refresh(user)
    return _serialize_user_with_roles(db, user, ctx.company_id)


@users_router.patch("/{user_id}/status", response_model=UserWithRolesResponse)
def toggle_user_status(
    user_id: int,
    payload: UserStatusPatchRequest,
    ctx: AuthContext = Depends(require_permission("users", "edit")),
    db: Session = Depends(get_db),
):
    if user_id == ctx.user.id and not payload.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate yourself")
    user = db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(User.id == user_id, UserRole.company_id == ctx.company_id, User.deleted_at.is_(None))
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_active = payload.is_active
    record_audit_log(
        db,
        action="STATUS_CHANGE",
        module="users",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=user.id,
        new_values={"is_active": payload.is_active},
    )
    db.commit()
    db.refresh(user)
    return _serialize_user_with_roles(db, user, ctx.company_id)


@users_router.delete("/{user_id}")
def delete_user(
    user_id: int,
    ctx: AuthContext = Depends(require_permission("users", "delete")),
    db: Session = Depends(get_db),
):
    if user_id == ctx.user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete yourself")
    user = db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .where(User.id == user_id, UserRole.company_id == ctx.company_id, User.deleted_at.is_(None))
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.is_super_admin and not ctx.user.is_super_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete Super Admin")

    user.deleted_at = utcnow_naive()
    user.is_active = False
    record_audit_log(
        db,
        action="DELETE",
        module="users",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=user.id,
    )
    db.commit()
    return {"success": True}


@roles_router.get("/permissions", response_model=list[PermissionResponse])
def list_permissions(
    _: AuthContext = Depends(require_permission("roles", "view")),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Permission).order_by(Permission.module, Permission.action)).all())


@roles_router.get("", response_model=list[RoleResponse])
def list_roles(
    ctx: AuthContext = Depends(require_permission("roles", "view")),
    db: Session = Depends(get_db),
):
    roles = list(
        db.scalars(
            select(Role)
            .where(or_(Role.company_id.is_(None), Role.company_id == ctx.company_id))
            .order_by(Role.id.asc())
        ).all()
    )
    results: list[RoleResponse] = []
    for role in roles:
        codes = list(
            db.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .where(RolePermission.role_id == role.id)
            ).all()
        )
        results.append(
            RoleResponse(
                id=role.id,
                company_id=role.company_id,
                name=role.name,
                slug=role.slug,
                description=role.description,
                is_system=role.is_system,
                permissions=sorted(codes),
            )
        )
    return results


@roles_router.post("", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreateRequest,
    ctx: AuthContext = Depends(require_permission("roles", "create")),
    db: Session = Depends(get_db),
):
    exists = db.scalar(
        select(Role).where(
            Role.slug == payload.slug,
            or_(Role.company_id.is_(None), Role.company_id == ctx.company_id),
        )
    )
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Role slug already exists")

    role = Role(
        company_id=ctx.company_id,
        name=payload.name.strip(),
        slug=payload.slug,
        description=payload.description,
        is_system=False,
    )
    db.add(role)
    db.flush()

    perms = list(db.scalars(select(Permission).where(Permission.code.in_(payload.permission_codes))).all())
    for p in perms:
        db.add(RolePermission(role_id=role.id, permission_id=p.id))

    db.commit()
    return RoleResponse(
        id=role.id,
        company_id=role.company_id,
        name=role.name,
        slug=role.slug,
        description=role.description,
        is_system=role.is_system,
        permissions=sorted([p.code for p in perms]),
    )


@roles_router.put("/{role_id}/permissions", response_model=RoleResponse)
def update_role_permissions(
    role_id: int,
    payload: RolePermissionsUpdateRequest,
    ctx: AuthContext = Depends(require_permission("roles", "edit")),
    db: Session = Depends(get_db),
):
    role = db.scalar(
        select(Role).where(
            Role.id == role_id,
            or_(Role.company_id.is_(None), Role.company_id == ctx.company_id),
        )
    )
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.slug == "super_admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="System super_admin permissions cannot be modified",
        )

    perms = list(db.scalars(select(Permission).where(Permission.code.in_(payload.permission_codes))).all())
    existing_rps = db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
    for rp in existing_rps:
        db.delete(rp)
    db.flush()
    for p in perms:
        db.add(RolePermission(role_id=role.id, permission_id=p.id))

    record_audit_log(
        db,
        action="UPDATE_PERMISSIONS",
        module="roles",
        user_id=ctx.user.id,
        company_id=ctx.company_id,
        record_id=role.id,
        new_values={"permissions": sorted([p.code for p in perms])},
    )
    db.commit()
    return RoleResponse(
        id=role.id,
        company_id=role.company_id,
        name=role.name,
        slug=role.slug,
        description=role.description,
        is_system=role.is_system,
        permissions=sorted([p.code for p in perms]),
    )
