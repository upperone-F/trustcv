from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class AppError(Exception):
    code: str
    message: str
    status_code: int
    details: Any = None
    field_errors: list[dict[str, str]] = field(default_factory=list)


def not_found(code: str, message: str, **details: Any) -> AppError:
    return AppError(code, message, 404, details or None)


def conflict(code: str, message: str, **details: Any) -> AppError:
    return AppError(code, message, 409, details or None)


def forbidden(code: str = "PERMISSION_DENIED", message: str = "无权限执行该操作") -> AppError:
    return AppError(code, message, 403)

