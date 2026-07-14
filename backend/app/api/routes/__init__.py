"""Backend-B HTTP routers and static-path ordering guards."""

from importlib import import_module

from fastapi import Depends

from app.api.dependencies import require_permission
from app.core.errors import AppError
from app.integrations.contracts import Principal


# Register this static route on the first-included router so it takes priority
# over /credential-imports/{taskId}. The task/file contract belongs to A.
_templates = import_module("app.api.routes.templates")


@_templates.router.get("/credential-imports/template", status_code=503)
def credential_import_template_integration_point(
    principal: Principal = Depends(require_permission("credential:read")),
):
    raise AppError("INTEGRATION_NOT_READY", "导入模板等待 Backend-A 任务字段映射冻结", 503)

