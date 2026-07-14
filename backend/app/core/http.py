from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError


def _error_body(
    request: Request,
    *,
    code: str,
    message: str,
    details: object = None,
    field_errors: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    return {
        "code": code,
        "message": message,
        "details": details,
        "fieldErrors": field_errors or [],
        "traceId": str(getattr(request.state, "trace_id", uuid4())),
        "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }


def install_http_conventions(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        supplied = request.headers.get("X-Request-Id")
        try:
            request.state.trace_id = UUID(supplied) if supplied else uuid4()
        except ValueError:
            request.state.trace_id = uuid4()
        response = await call_next(request)
        response.headers["X-Request-Id"] = str(request.state.trace_id)
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(
                request,
                code=exc.code,
                message=exc.message,
                details=exc.details,
                field_errors=exc.field_errors,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        field_errors = [
            {
                "field": ".".join(str(part) for part in error["loc"] if part not in {"body", "query", "path"}),
                "reason": error["type"],
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_body(
                request,
                code="VALIDATION_ERROR",
                message="请求参数不合法",
                field_errors=field_errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = "RESOURCE_NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(request, code=code, message=str(exc.detail)),
        )

