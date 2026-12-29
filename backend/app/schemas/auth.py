from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CompanySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    currency: str
    currency_symbol: str
    financial_year: str
    logo_url: Optional[str] = None


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    username: str
    full_name: str
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    is_active: bool
    is_super_admin: bool
    default_company_id: Optional[int] = None
    last_login_at: Optional[datetime] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=191, description="Email or username")
    password: str = Field(min_length=1, max_length=128)
    company_id: Optional[int] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None
    all_sessions: bool = False


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=32)
    default_company_id: Optional[int] = None


class AuthSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    created_at: datetime


class LoginActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int] = None
    company_id: Optional[int] = None
    email_attempted: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    status: str
    failure_reason: Optional[str] = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary
    active_company: CompanySummary
    companies: list[CompanySummary]
    roles: list[str]
    permissions: list[str]


class MeResponse(BaseModel):
    user: UserSummary
    active_company: CompanySummary
    companies: list[CompanySummary]
    roles: list[str]
    permissions: list[str]


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    module: str
    action: str
    code: str
    description: Optional[str] = None


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: Optional[int] = None
    name: str
    slug: str
    description: Optional[str] = None
    is_system: bool
    permissions: list[str] = []


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    description: Optional[str] = Field(default=None, max_length=255)
    permission_codes: list[str] = []


class RolePermissionsUpdateRequest(BaseModel):
    permission_codes: list[str]


class UserWithRolesResponse(BaseModel):
    id: int
    email: EmailStr
    username: str
    full_name: str
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    is_active: bool
    is_super_admin: bool
    default_company_id: Optional[int] = None
    last_login_at: Optional[datetime] = None
    roles: list[str] = []
    created_at: datetime


class UserCreateRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=32)
    role_slugs: list[str] = Field(min_length=1)
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=32)
    is_active: bool = True
    role_slugs: Optional[list[str]] = None


class UserStatusPatchRequest(BaseModel):
    is_active: bool
