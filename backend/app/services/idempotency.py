from __future__ import annotations

from typing import Any, Callable, TypeVar

from app.core.errors import AppError
from app.integrations.contracts import IdempotencyStore, Principal
from app.services.hashing import hash_object


T = TypeVar("T")


def run_idempotent(
    store: IdempotencyStore,
    *,
    principal: Principal,
    method: str,
    path: str,
    key: str | None,
    request: Any,
    required: bool,
    operation: Callable[[], T],
) -> T:
    if required and not key:
        raise AppError("VALIDATION_ERROR", "缺少 Idempotency-Key", 422)
    if not key:
        return operation()
    request_hash = hash_object(request)
    cached = store.get(user_id=principal.user_id, method=method, path=path, key=key)
    if cached:
        cached_hash, response = cached
        if cached_hash != request_hash:
            raise AppError(
                "IDEMPOTENCY_KEY_CONFLICT",
                "同一 Idempotency-Key 对应了不同请求体",
                409,
            )
        return response
    response = operation()
    store.put(
        user_id=principal.user_id,
        method=method,
        path=path,
        key=key,
        request_hash=request_hash,
        response=response,
    )
    return response

