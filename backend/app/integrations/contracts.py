from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.orm import Session


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    institution_id: UUID
    college_id: UUID | None
    roles: frozenset[str]
    permissions: frozenset[str]


@dataclass(frozen=True, slots=True)
class StudentDTO:
    id: UUID
    institution_id: UUID
    college_id: UUID
    student_no: str
    name: str
    college_name: str
    major: str | None = None
    enrollment_year: int | None = None
    status: str = "ACTIVE"


@dataclass(frozen=True, slots=True)
class MerklePlacementDTO:
    batch_id: UUID
    leaf_index: int


@dataclass(frozen=True, slots=True)
class VerifiableCredentialDTO:
    credential_id: UUID
    institution_id: UUID
    student_id: UUID
    category_code: str
    template_version: str
    title: str
    claims: dict[str, Any]
    canonical_hash: str
    evidence_hash: str | None
    status: str
    version: int


class StudentDirectory(Protocol):
    def get_student(self, student_id: UUID) -> StudentDTO | None: ...


class AuditWriter(Protocol):
    def append(
        self,
        session: Session,
        *,
        principal: Principal,
        action: str,
        object_type: str,
        object_id: UUID,
        before_hash: str | None = None,
        after_hash: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None: ...


class IdempotencyStore(Protocol):
    def get(self, *, user_id: UUID, method: str, path: str, key: str) -> tuple[str, Any] | None: ...
    def put(
        self,
        *,
        user_id: UUID,
        method: str,
        path: str,
        key: str,
        request_hash: str,
        response: Any,
    ) -> None: ...


class MerklePlacementReader(Protocol):
    def get_placement(self, credential_id: UUID) -> MerklePlacementDTO | None: ...


class VerificationCacheInvalidator(Protocol):
    def invalidate_credential(self, credential_id: UUID) -> None: ...


class ObjectStorage(Protocol):
    def put_temporary(self, object_key: str, content: bytes, content_type: str) -> None: ...
    def promote(self, temporary_key: str, final_key: str) -> None: ...
    def delete(self, object_key: str) -> None: ...
    def presigned_get(self, object_key: str, expires_seconds: int) -> str: ...


class CredentialReader(Protocol):
    def get_verifiable_credential(self, credential_id: UUID) -> VerifiableCredentialDTO: ...


class RootPublicationCredentialCommands(Protocol):
    def mark_anchored(
        self,
        session: Session,
        credential_ids: list[UUID],
        *,
        published_at: datetime,
    ) -> None: ...

