from __future__ import annotations

import warnings
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

with warnings.catch_warnings():
    warnings.simplefilter("ignore", UserWarning)
    from app.schemas.backend_b_legacy import *  # noqa: F401,F403

from app.core.enums import TemplateStatus
from app.schemas.common import ApiModel


class TemplateCreate(ApiModel):
    category_id: UUID
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=20)
    definition: dict[str, Any] = Field(alias="schema")
    disclosure_policy: dict[str, Any] | None = None
    effective_at: datetime | None = None

    @property
    def schema(self) -> dict[str, Any]:
        return self.definition


class TemplateUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    definition: dict[str, Any] | None = Field(default=None, alias="schema")
    disclosure_policy: dict[str, Any] | None = None
    effective_at: datetime | None = None

    @property
    def schema(self) -> dict[str, Any] | None:
        return self.definition

    def model_dump(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        result = super().model_dump(*args, **kwargs)
        if "definition" in result:
            result["schema"] = result.pop("definition")
        return result


class TemplateOut(ApiModel):
    id: UUID
    institution_id: UUID
    category_id: UUID
    category_code: str
    category_name: str
    code: str
    name: str
    version: str
    definition: dict[str, Any] = Field(alias="schema")
    disclosure_policy: dict[str, Any] | None
    status: TemplateStatus
    effective_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    row_version: str

    @property
    def schema(self) -> dict[str, Any]:
        return self.definition

