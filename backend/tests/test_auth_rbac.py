from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.seed import seed_initial_data
from app.main import app
from app.models.core import AuditLog, LoginActivity, PasswordResetToken, User, UserRole, UserSession
from app.services.auth_service import create_password_reset_request

client = TestClient(app)


@pytest.fixture(autouse=True)
def _disable_rate_limit_for_functional_tests():
    previous = app.state.limiter.enabled
    app.state.limiter.enabled = False
    yield
    app.state.limiter.enabled = previous


@pytest.fixture(scope="module", autouse=True)
def _ensure_seeded_data():
    with SessionLocal() as db:
        seed_initial_data(db)


def _cleanup_user_by_email(email: str):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            db.execute(delete(LoginActivity).where(LoginActivity.user_id == user.id))
            db.execute(delete(AuditLog).where(AuditLog.user_id == user.id))
            db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
            db.execute(delete(UserSession).where(UserSession.user_id == user.id))
            db.execute(delete(UserRole).where(UserRole.user_id == user.id))
            db.delete(user)
            db.commit()
        else:
            db.execute(delete(LoginActivity).where(LoginActivity.email_attempted == email))
            db.commit()


def test_register_login_refresh_profile_avatar_and_logout_flow():
    suffix = uuid4().hex[:8]
    email = f"viewer_{suffix}@example.com"
    username = f"viewer_{suffix}"
    password = "SecurePass@123"

    try:
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "username": username,
                "password": password,
                "full_name": "Test Viewer User",
                "phone": "+919876543210",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        reg_data = reg_res.json()
        assert reg_data["roles"] == ["viewer"]
        assert "dashboard:view" in reg_data["permissions"]
        assert "users:create" not in reg_data["permissions"]
        access_token = reg_data["access_token"]
        refresh_token = reg_data["refresh_token"]

        headers = {"Authorization": f"Bearer {access_token}"}
        me_res = client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 200
        assert me_res.json()["user"]["email"] == email

        upd_res = client.put(
            "/api/v1/auth/me",
            headers=headers,
            json={"full_name": "Updated Viewer Name", "phone": "+919999999999"},
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["full_name"] == "Updated Viewer Name"

        # Reject spoofed file upload
        bad_avatar = client.post(
            "/api/v1/auth/me/avatar",
            headers=headers,
            files={"file": ("evil.png", b"not-a-real-png-script", "image/png")},
        )
        assert bad_avatar.status_code == 400

        # Accept valid PNG header bytes
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        ok_avatar = client.post(
            "/api/v1/auth/me/avatar",
            headers=headers,
            files={"file": ("avatar.png", png_bytes, "image/png")},
        )
        assert ok_avatar.status_code == 200
        avatar_url = ok_avatar.json()["avatar_url"]
        fetched_avatar = client.get(avatar_url)
        assert fetched_avatar.status_code == 200

        # Clean up uploaded avatar file
        avatar_file = Path(get_settings().UPLOAD_DIR) / "avatars" / Path(avatar_url).name
        if avatar_file.exists():
            avatar_file.unlink()

        # Refresh token rotation
        ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        assert ref_res.status_code == 200
        new_refresh = ref_res.json()["refresh_token"]
        new_access = ref_res.json()["access_token"]
        assert new_refresh != refresh_token

        # Old refresh token cannot be reused
        reuse_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        assert reuse_res.status_code == 401

        # Sessions & login activity endpoints
        sess_res = client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {new_access}"})
        assert sess_res.status_code == 200
        assert len(sess_res.json()) >= 1

        act_res = client.get(
            "/api/v1/auth/login-activity", headers={"Authorization": f"Bearer {new_access}"}
        )
        assert act_res.status_code == 200
        assert len(act_res.json()) >= 1

        # Logout revokes refresh token
        out_res = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {new_access}"},
            json={"refresh_token": new_refresh},
        )
        assert out_res.status_code == 200
        assert out_res.json()["revoked_sessions"] == 1

        after_out = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert after_out.status_code == 401
    finally:
        _cleanup_user_by_email(email)


def test_rbac_enforcement_and_user_management_and_company_isolation():
    settings = get_settings()
    suffix = uuid4().hex[:8]
    viewer_email = f"rbac_viewer_{suffix}@example.com"
    sales_email = f"rbac_sales_{suffix}@example.com"

    try:
        v_reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": viewer_email,
                "username": f"rv_{suffix}",
                "password": "Password@123",
                "full_name": "RBAC Viewer",
            },
        )
        assert v_reg.status_code == 201
        v_token = v_reg.json()["access_token"]

        # Viewer denied users:view and users:create
        assert client.get("/api/v1/users", headers={"Authorization": f"Bearer {v_token}"}).status_code == 403
        assert (
            client.post(
                "/api/v1/users",
                headers={"Authorization": f"Bearer {v_token}"},
                json={
                    "email": sales_email,
                    "username": f"se_{suffix}",
                    "password": "Password@123",
                    "full_name": "Sales User",
                    "role_slugs": ["sales_executive"],
                },
            ).status_code
            == 403
        )

        # Login as Super Admin
        sa_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.FIRST_SUPERADMIN_EMAIL,
                "password": settings.FIRST_SUPERADMIN_PASSWORD,
            },
        )
        assert sa_login.status_code == 200, sa_login.text
        sa_token = sa_login.json()["access_token"]
        sa_headers = {"Authorization": f"Bearer {sa_token}"}

        # Invalid X-Company-ID denied
        bad_co = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {sa_token}", "X-Company-ID": "999999"},
        )
        assert bad_co.status_code == 403

        # Super Admin lists roles & permissions
        roles_res = client.get("/api/v1/roles", headers=sa_headers)
        assert roles_res.status_code == 200
        assert len(roles_res.json()) >= 10

        perms_res = client.get("/api/v1/roles/permissions", headers=sa_headers)
        assert perms_res.status_code == 200
        assert len(perms_res.json()) == 126

        # Super Admin creates Sales Executive
        create_res = client.post(
            "/api/v1/users",
            headers=sa_headers,
            json={
                "email": sales_email,
                "username": f"se_{suffix}",
                "password": "SalesPass@123",
                "full_name": "Sales Executive One",
                "role_slugs": ["sales_executive"],
            },
        )
        assert create_res.status_code == 201
        created_user = create_res.json()
        assert created_user["roles"] == ["sales_executive"]

        # Deactivate user blocks login
        patch_res = client.patch(
            f"/api/v1/users/{created_user['id']}/status",
            headers=sa_headers,
            json={"is_active": False},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["is_active"] is False

        blocked_login = client.post(
            "/api/v1/auth/login",
            json={"email": sales_email, "password": "SalesPass@123"},
        )
        assert blocked_login.status_code == 403
    finally:
        _cleanup_user_by_email(viewer_email)
        _cleanup_user_by_email(sales_email)


def test_password_reset_and_change_and_lockout():
    suffix = uuid4().hex[:8]
    email = f"pwd_{suffix}@example.com"
    try:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "username": f"pwd_{suffix}",
                "password": "InitialPass@123",
                "full_name": "Password Test User",
            },
        )
        assert reg.status_code == 201

        # Trigger password reset token via service and verify endpoint resets password
        forgot_res = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert forgot_res.status_code == 200
        with SessionLocal() as db:
            raw_token = create_password_reset_request(db, email)
            assert raw_token is not None

        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": raw_token, "new_password": "ResetPass@456"},
        )
        assert reset_res.status_code == 200

        login_after_reset = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "ResetPass@456"},
        )
        assert login_after_reset.status_code == 200
        access = login_after_reset.json()["access_token"]

        # Change password
        chg_res = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {access}"},
            json={"current_password": "ResetPass@456", "new_password": "FinalPass@789"},
        )
        assert chg_res.status_code == 200

        # Brute-force lockout after 5 wrong attempts
        for _ in range(5):
            bad = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword!"})
            assert bad.status_code == 401
        locked = client.post("/api/v1/auth/login", json={"email": email, "password": "FinalPass@789"})
        assert locked.status_code == 423
    finally:
        _cleanup_user_by_email(email)
