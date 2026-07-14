from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response, status

from app.api.dependencies import require_permission
from app.api.responses import ok
from app.api.service_dependency import get_backend_b_service
from app.core.enums import TemplateStatus
from app.integrations.contracts import Principal
from app.schemas.backend_b import CategoryOut, TemplateCreate, TemplateOut, TemplateUpdate
from app.schemas.common import Envelope
from app.services.backend_b import BackendBService


router = APIRouter(tags=["credential-templates"])


@router.get("/credential-categories", response_model=Envelope[list[CategoryOut]])
def list_categories(
    request: Request,
    principal: Principal = Depends(require_permission("credential-category:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    return ok(request, service.list_categories(principal))


@router.get("/credential-templates", response_model=Envelope[list[TemplateOut]])
def list_templates(
    request: Request,
    status_filter: str | None = None,
    category_id: UUID | None = None,
    principal: Principal = Depends(require_permission("credential-template:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    items = service.repo.list_templates(
        principal.institution_id, status=status_filter, category_id=category_id
    )
    return ok(request, [service.template_out(item) for item in items])


@router.post(
    "/credential-templates",
    response_model=Envelope[TemplateOut],
    status_code=status.HTTP_201_CREATED,
)
def create_template(
    request: Request,
    response: Response,
    payload: TemplateCreate,
    principal: Principal = Depends(require_permission("credential-template:create")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.create_template(principal, payload)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.get("/credential-templates/{template_id}", response_model=Envelope[TemplateOut])
def get_template(
    template_id: UUID,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_permission("credential-template:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    template = service.repo.get_template(template_id, principal.institution_id)
    if not template:
        from app.core.errors import not_found

        raise not_found("RESOURCE_NOT_FOUND", "凭证模板不存在")
    result = service.template_out(template)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.patch("/credential-templates/{template_id}", response_model=Envelope[TemplateOut])
def update_template(
    template_id: UUID,
    request: Request,
    response: Response,
    payload: TemplateUpdate,
    if_match: str = Header(alias="If-Match"),
    principal: Principal = Depends(require_permission("credential-template:update")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.update_template(principal, template_id, payload, if_match)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.post("/credential-templates/{template_id}/enable", response_model=Envelope[TemplateOut])
def enable_template(
    template_id: UUID,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_permission("credential-template:update")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.set_template_status(principal, template_id, TemplateStatus.ACTIVE)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)


@router.post("/credential-templates/{template_id}/disable", response_model=Envelope[TemplateOut])
def disable_template(
    template_id: UUID,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_permission("credential-template:update")),
    service: BackendBService = Depends(get_backend_b_service),
):
    result = service.set_template_status(principal, template_id, TemplateStatus.DISABLED)
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result)

