"""Backend-A task contract reserved for credential Excel imports."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.integrations.contracts import Principal


class CredentialImportTaskPort(Protocol):
    def create_credential_import(
        self,
        *,
        principal: Principal,
        source_object_key: str,
        idempotency_key: str,
    ) -> UUID: ...

    def get_task(self, *, principal: Principal, task_id: UUID) -> object: ...

    def render_template(self, *, institution_id: UUID) -> bytes: ...

