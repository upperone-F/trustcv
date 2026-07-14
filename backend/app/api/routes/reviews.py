from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.api.dependencies import require_permission
from app.api.responses import ok
from app.api.service_dependency import get_backend_b_service
from app.core.enums import ReviewDecision
from app.core.errors import conflict
from app.integrations.container import idempotency_store
from app.integrations.contracts import Principal
from app.schemas.backend_b import (
    BatchApproveRequest,
    ReviewDecisionRequest,
    ReviewOut,
    ReviewRejectRequest,
)
from app.schemas.common import Envelope, PageData
from app.services.backend_b import BackendBService
from app.services.idempotency import run_idempotent


router = APIRouter(tags=["reviews"])


@router.get("/reviews", response_model=Envelope[PageData[ReviewOut]])
def list_reviews(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    principal: Principal = Depends(require_permission("review:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    college_scope = principal.college_id if "COLLEGE_REVIEWER" in principal.roles else None
    items, total = service.repo.list_reviews(
        principal.institution_id,
        college_id=college_scope,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return ok(
        request,
        PageData[ReviewOut].build(
            items=[service.review_out(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        ),
    )


@router.get("/reviews/{review_id}", response_model=Envelope[ReviewOut])
def get_review(
    review_id: UUID,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_permission("review:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    review = service.repo.get_review(review_id, principal.institution_id)
    if not review:
        from app.core.errors import not_found

        raise not_found("RESOURCE_NOT_FOUND", "审核任务不存在")
    service._assert_scope(principal, review.credential)
    result = service.review_out(review)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


def _decide(
    *,
    review_id: UUID,
    request: Request,
    payload: ReviewDecisionRequest | ReviewRejectRequest,
    decision: ReviewDecision,
    principal: Principal,
    service: BackendBService,
    idempotency_key: str | None,
):
    reason_code = payload.reason_code if isinstance(payload, ReviewRejectRequest) else None
    path_action = {
        ReviewDecision.APPROVE: "approve",
        ReviewDecision.REJECT: "reject",
        ReviewDecision.RETURN_FOR_COMPLETION: "return",
    }[decision]
    result = run_idempotent(
        idempotency_store(),
        principal=principal,
        method="POST",
        path=f"/api/v1/reviews/{review_id}/{path_action}",
        key=idempotency_key,
        request=payload.model_dump(mode="json"),
        required=False,
        operation=lambda: service.decide_review(
            principal,
            review_id,
            decision=decision,
            comment=payload.comment,
            reason_code=reason_code,
            review_row_version=payload.review_row_version,
            credential_row_version=payload.credential_row_version,
        ),
    )
    return ok(request, result)


@router.post("/reviews/{review_id}/approve", response_model=Envelope[ReviewOut])
def approve_review(
    review_id: UUID,
    request: Request,
    payload: ReviewDecisionRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("review:approve")),
    service: BackendBService = Depends(get_backend_b_service),
):
    return _decide(
        review_id=review_id,
        request=request,
        payload=payload,
        decision=ReviewDecision.APPROVE,
        principal=principal,
        service=service,
        idempotency_key=idempotency_key,
    )


@router.post("/reviews/{review_id}/reject", response_model=Envelope[ReviewOut])
def reject_review(
    review_id: UUID,
    request: Request,
    payload: ReviewRejectRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("review:reject")),
    service: BackendBService = Depends(get_backend_b_service),
):
    return _decide(
        review_id=review_id,
        request=request,
        payload=payload,
        decision=ReviewDecision.REJECT,
        principal=principal,
        service=service,
        idempotency_key=idempotency_key,
    )


@router.post("/reviews/{review_id}/return", response_model=Envelope[ReviewOut])
def return_review(
    review_id: UUID,
    request: Request,
    payload: ReviewRejectRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("review:return")),
    service: BackendBService = Depends(get_backend_b_service),
):
    return _decide(
        review_id=review_id,
        request=request,
        payload=payload,
        decision=ReviewDecision.RETURN_FOR_COMPLETION,
        principal=principal,
        service=service,
        idempotency_key=idempotency_key,
    )


@router.post("/reviews/batch-approve", response_model=Envelope[list[ReviewOut]])
def batch_approve(
    request: Request,
    payload: BatchApproveRequest,
    principal: Principal = Depends(require_permission("review:approve")),
    service: BackendBService = Depends(get_backend_b_service),
):
    results: list[ReviewOut] = []
    for review_id in payload.review_ids:
        results.append(
            service.decide_review(
                principal,
                review_id,
                decision=ReviewDecision.APPROVE,
                comment=payload.comment,
                reason_code=None,
                review_row_version=None,
                credential_row_version=None,
            )
        )
    return ok(request, results)

