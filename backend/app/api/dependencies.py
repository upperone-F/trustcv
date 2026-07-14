from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.errors import AppError, forbidden
from app.integrations.contracts import Principal
from app.integrations.defaults import (
    DEMO_ADMIN_ID,
    DEMO_COLLEGE_ID,
    DEMO_INSTITUTION_ID,
)


ALL_BACKEND_B_PERMISSIONS = frozenset(
    {
        "credential-category:read",
        "credential-template:read",
        "credential-template:create",
        "credential-template:update",
        "credential:create",
        "credential:read",
        "credential:update",
        "credential:submit",
        "credential:revoke",
        "credential:correct",
        "evidence:upload",
        "evidence:read",
        "evidence:delete",
        "review:read",
        "review:approve",
        "review:reject",
        "review:return",
        "correction:read",
        "correction:approve",
        "correction:reject",
        "correction:request",
    }
)


def get_current_principal(
    settings: Settings = Depends(get_settings),
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_user_id: UUID | None = Header(default=None, alias="X-User-Id"),
    x_institution_id: UUID | None = Header(default=None, alias="X-Institution-Id"),
    x_college_id: UUID | None = Header(default=None, alias="X-College-Id"),
    x_roles: str | None = Header(default=None, alias="X-Roles"),
    x_permissions: str | None = Header(default=None, alias="X-Permissions"),
) -> Principal:
    if not settings.allow_dev_auth:
        # Backend-A replaces this dependency with its JWT/RBAC implementation.
        if not authorization:
            raise AppError("TOKEN_INVALID", "缺少访问令牌", 401)
        raise AppError("TOKEN_INVALID", "Backend-A 认证适配器尚未接入", 401)

    return Principal(
        user_id=x_user_id or DEMO_ADMIN_ID,
        institution_id=x_institution_id or DEMO_INSTITUTION_ID,
        college_id=x_college_id if x_college_id is not None else DEMO_COLLEGE_ID,
        roles=frozenset((x_roles or "SCHOOL_ADMIN").split(",")),
        permissions=(
            frozenset(item for item in x_permissions.split(",") if item)
            if x_permissions is not None
            else ALL_BACKEND_B_PERMISSIONS
        ),
    )


def require_permission(permission: str):
    def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if permission not in principal.permissions:
            raise forbidden()
        return principal

    return dependency

