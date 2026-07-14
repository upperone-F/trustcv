from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Request, Response, UploadFile, status

from app.api.dependencies import require_permission
from app.api.responses import ok
from app.api.service_dependency import get_backend_b_service
from app.core.errors import AppError, not_found
from app.integrations.contracts import Principal
from app.schemas.backend_b import DownloadUrlOut, EvidenceOut
from app.schemas.common import Envelope
from app.services.backend_b import BackendBService


router = APIRouter(tags=["evidence-files"])


@router.post(
    "/credentials/{credential_id}/evidence-files",
    response_model=Envelope[EvidenceOut],
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    credential_id: UUID,
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    file_type: str = Form(..., alias="fileType"),
    description: str | None = Form(default=None),
    principal: Principal = Depends(require_permission("evidence:upload")),
    service: BackendBService = Depends(get_backend_b_service),
):
    content = await file.read(service.settings.max_evidence_bytes + 1)
    result = service.upload_evidence(
        principal,
        credential_id,
        filename=file.filename or "unnamed",
        content_type=file.content_type or "application/octet-stream",
        content=content,
        file_type=file_type,
        description=description,
    )
    response.headers["ETag"] = f'"{result.row_version}"'
    return ok(request, result, "上传成功")


@router.get(
    "/credentials/{credential_id}/evidence-files", response_model=Envelope[list[EvidenceOut]]
)
def list_evidence(
    credential_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("evidence:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    credential = service.repo.get_credential(credential_id, principal.institution_id)
    if not credential:
        raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
    service._assert_scope(principal, credential)
    return ok(
        request,
        [service.evidence_out(item) for item in service.repo.list_evidence(credential_id)],
    )


@router.get("/evidence-files/{file_id}/download-url", response_model=Envelope[DownloadUrlOut])
def evidence_download_url(
    file_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("evidence:read")),
    service: BackendBService = Depends(get_backend_b_service),
):
    item = service.repo.get_evidence(file_id)
    if not item or item.storage_status != "ACTIVE":
        raise not_found("RESOURCE_NOT_FOUND", "证据文件不存在")
    credential = service.repo.get_credential(item.credential_id, principal.institution_id)
    if not credential:
        raise AppError("DATA_SCOPE_DENIED", "无权访问该文件", 403)
    service._assert_scope(principal, credential)
    return ok(
        request,
        DownloadUrlOut(url=service.storage.presigned_get(item.object_key, 300), expires_in=300),
    )


@router.delete("/evidence-files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence(
    file_id: UUID,
    if_match: str = Header(alias="If-Match"),
    principal: Principal = Depends(require_permission("evidence:delete")),
    service: BackendBService = Depends(get_backend_b_service),
):
    service.delete_evidence(principal, file_id, if_match)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

