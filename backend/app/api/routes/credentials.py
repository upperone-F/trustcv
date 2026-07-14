from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.api.dependencies import require_permission
from app.api.responses import ok
from app.api.service_dependency import get_backend_b_service
from app.core.errors import AppError, not_found
from app.integrations.container import idempotency_store
from app.integrations.contracts import Principal
from app.schemas.backend_b import (
    CredentialCreate,
    CredentialDetail,
    CredentialQuery,
    CredentialSummary,
    CredentialUpdate,
    SubmitCredential,
    SubmitResult,
)
from app.schemas.common import Envelope, PageData
from app.services.backend_b import BackendBService
from app.services.idempotency import run_idempotent


router = APIRouter(tags=["credentials"])


@router.get("/credentials", response_model=Envelope[PageData[CredentialSummary]])
def list_credentials(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    category_code: str | None = Query(default=None, alias="categoryCode"),
    keyword: str | None = Query(default=None, max_length=100),
    sort_by: str = Query(default="createdAt", alias="sortBy"),
    sort_order: str = Query(default="desc", alias="sortOrder"),
    principal: Principal = Depends(require_permission("credential:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    query = CredentialQuery(
        page=page,
        page_size=page_size,
        status=status_filter,
        category_code=category_code,
        keyword=keyword,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    college_scope = principal.college_id if "COLLEGE_REVIEWER" in principal.roles else None
    items, total = service.repo.list_credentials(
        principal.institution_id,
        college_id=college_scope,
        statuses=query.status.split(",") if query.status else None,
        category_code=query.category_code,
        keyword=query.keyword,
        page=query.page,
        page_size=query.page_size,
        sort_by=query.sort_by,
        sort_order=query.sort_order,
    )
    data = PageData[CredentialSummary].build(
        items=[service.credential_summary(item) for item in items],
        page=query.page,
        page_size=query.page_size,
        total=total,
    )
    return ok(request, data)


@router.post(
    "/credentials", response_model=Envelope[CredentialDetail], status_code=status.HTTP_201_CREATED
)
def create_credential(
    request: Request,
    response: Response,
    payload: CredentialCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("credential:create")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = run_idempotent(
        idempotency_store(),
        principal=principal,
        method="POST",
        path="/api/v1/credentials",
        key=idempotency_key,
        request=payload.model_dump(mode="json"),
        required=False,
        operation=lambda: service.create_credential(principal, payload),
    )
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.get("/credentials/{credential_id}", response_model=Envelope[CredentialDetail])
def get_credential(
    credential_id: UUID,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_permission("credential:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    credential = service.repo.get_credential(credential_id, principal.institution_id)
    if not credential:
        raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
    service._assert_scope(principal, credential)
    result = service.credential_detail(credential)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.patch("/credentials/{credential_id}", response_model=Envelope[CredentialDetail])
def update_credential(
    credential_id: UUID,
    request: Request,
    response: Response,
    payload: CredentialUpdate,
    if_match: str = Header(alias="If-Match"),
    principal: Principal = Depends(require_permission("credential:update")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.update_credential(principal, credential_id, payload, if_match)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.post("/credentials/{credential_id}/submit", response_model=Envelope[SubmitResult])
def submit_credential(
    credential_id: UUID,
    request: Request,
    payload: SubmitCredential,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("credential:submit")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = run_idempotent(
        idempotency_store(),
        principal=principal,
        method="POST",
        path=f"/api/v1/credentials/{credential_id}/submit",
        key=idempotency_key,
        request=payload.model_dump(mode="json"),
        required=False,
        operation=lambda: service.submit_credential(principal, credential_id, payload),
    )
    return ok(request, result, "已提交审核")


@router.post("/credential-imports", status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
def create_credential_import(
    principal: Principal = Depends(require_permission("credential:create")),
):
    raise AppError(
        "INTEGRATION_NOT_READY",
        "凭证导入任务等待 Backend-A 的 task_records/幂等接口接入",
        503,
    )


@router.get("/credential-imports/{task_id}", status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
def get_credential_import(
    task_id: UUID,
    principal: Principal = Depends(require_permission("credential:read")),
):
    raise AppError("INTEGRATION_NOT_READY", "任务查询等待 Backend-A 接口接入", 503)


@router.get("/credential-imports/template", status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
def credential_import_template(
    principal: Principal = Depends(require_permission("credential:read")),
):
    raise AppError("INTEGRATION_NOT_READY", "导入模板等待任务模块字段映射冻结", 503)

