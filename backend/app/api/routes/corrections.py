from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.api.dependencies import require_permission
from app.api.responses import ok
from app.api.service_dependency import get_backend_b_service
from app.integrations.container import idempotency_store
from app.integrations.contracts import Principal
from app.schemas.backend_b import (
    CorrectionCreate,
    CorrectionDecisionRequest,
    CorrectionRejectRequest,
    CorrectionRequestOut,
    CredentialDetail,
    RevocationCreate,
    RevocationOut,
    StudentCorrectionCreate,
)
from app.schemas.common import Envelope, PageData
from app.services.backend_b import BackendBService
from app.services.idempotency import run_idempotent


router = APIRouter(tags=["revocations-corrections"])


@router.post(
    "/credentials/{credential_id}/revocations",
    response_model=Envelope[RevocationOut],
    status_code=status.HTTP_201_CREATED,
)
def revoke_credential(
    credential_id: UUID,
    request: Request,
    payload: RevocationCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("credential:revoke")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = run_idempotent(
        idempotency_store(),
        principal=principal,
        method="POST",
        path=f"/api/v1/credentials/{credential_id}/revocations",
        key=idempotency_key,
        request=payload.model_dump(mode="json"),
        required=True,
        operation=lambda: service.revoke(principal, credential_id, payload),
    )
    return ok(request, result)


@router.post(
    "/credentials/{credential_id}/corrections",
    response_model=Envelope[CredentialDetail],
    status_code=status.HTTP_201_CREATED,
)
def create_correction(
    credential_id: UUID,
    request: Request,
    response: Response,
    payload: CorrectionCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("credential:correct")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = run_idempotent(
        idempotency_store(),
        principal=principal,
        method="POST",
        path=f"/api/v1/credentials/{credential_id}/corrections",
        key=idempotency_key,
        request=payload.model_dump(mode="json"),
        required=False,
        operation=lambda: service.create_correction(principal, credential_id, payload),
    )
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.get("/revocations", response_model=Envelope[PageData[RevocationOut]])
def list_revocations(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    principal: Principal = Depends(require_permission("credential:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    items, total = service.repo.list_revocations(
        principal.institution_id, page=page, page_size=page_size
    )
    return ok(
        request,
        PageData[RevocationOut].build(
            items=[RevocationOut.model_validate(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        ),
    )


@router.get(
    "/correction-requests", response_model=Envelope[PageData[CorrectionRequestOut]]
)
def list_correction_requests(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    principal: Principal = Depends(require_permission("correction:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    items, total = service.repo.list_corrections(
        principal.institution_id, status=status_filter, page=page, page_size=page_size
    )
    return ok(
        request,
        PageData[CorrectionRequestOut].build(
            items=[service.correction_out(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        ),
    )


@router.post(
    "/me/credentials/{credential_id}/correction-requests",
    response_model=Envelope[CorrectionRequestOut],
    status_code=status.HTTP_201_CREATED,
)
def request_correction(
    credential_id: UUID,
    request: Request,
    payload: StudentCorrectionCreate,
    principal: Principal = Depends(require_permission("correction:request")),
    service: BackendBService = Depends(get_backend_b_service),
):
    # Backend-A's production adapter maps user_id to student_id. The standalone
    # adapter uses the same UUID when exercising the student route.
    result = service.request_correction(
        principal, credential_id, principal.user_id, payload
    )
    return ok(request, result)


@router.post(
    "/correction-requests/{request_id}/approve",
    response_model=Envelope[CorrectionRequestOut],
)
def approve_correction_request(
    request_id: UUID,
    request: Request,
    response: Response,
    payload: CorrectionDecisionRequest,
    if_match: str = Header(alias="If-Match"),
    principal: Principal = Depends(require_permission("correction:approve")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.approve_correction(principal, request_id, payload, if_match)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.post(
    "/correction-requests/{request_id}/reject",
    response_model=Envelope[CorrectionRequestOut],
)
def reject_correction_request(
    request_id: UUID,
    request: Request,
    response: Response,
    payload: CorrectionRejectRequest,
    if_match: str = Header(alias="If-Match"),
    principal: Principal = Depends(require_permission("correction:reject")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.reject_correction(principal, request_id, payload, if_match)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)

