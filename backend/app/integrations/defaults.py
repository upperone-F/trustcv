from __future__ import annotations

import copy
import logging
import threading
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.integrations.contracts import (
    MerklePlacementDTO,
    Principal,
    StudentDTO,
)


DEMO_INSTITUTION_ID = UUID("11111111-1111-4111-8111-111111111111")
DEMO_COLLEGE_ID = UUID("22222222-2222-4222-8222-222222222222")
DEMO_STUDENT_ID = UUID("33333333-3333-4333-8333-333333333333")
DEMO_ADMIN_ID = UUID("44444444-4444-4444-8444-444444444444")
DEMO_REVIEWER_ID = UUID("55555555-5555-4555-8555-555555555555")


class DemoStudentDirectory:
    def __init__(self) -> None:
        self._students = {
            DEMO_STUDENT_ID: StudentDTO(
                id=DEMO_STUDENT_ID,
                institution_id=DEMO_INSTITUTION_ID,
                college_id=DEMO_COLLEGE_ID,
                student_no="20260001",
                name="张三",
                college_name="计算机学院",
                major="软件工程",
                enrollment_year=2024,
            )
        }

    def get_student(self, student_id: UUID) -> StudentDTO | None:
        return self._students.get(student_id)


class StructuredLogAuditWriter:
    def __init__(self) -> None:
        self.logger = logging.getLogger("trustcv.audit.integration")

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
    ) -> None:
        self.logger.info(
            "audit_pending_common_adapter",
            extra={
                "user_id": str(principal.user_id),
                "institution_id": str(principal.institution_id),
                "action": action,
                "object_type": object_type,
                "object_id": str(object_id),
                "before_hash": before_hash,
                "after_hash": after_hash,
                "details": details or {},
            },
        )


class MemoryIdempotencyStore:
    def __init__(self) -> None:
        self._items: dict[tuple[UUID, str, str, str], tuple[str, Any]] = {}
        self._lock = threading.RLock()

    def get(self, *, user_id: UUID, method: str, path: str, key: str) -> tuple[str, Any] | None:
        with self._lock:
            item = self._items.get((user_id, method, path, key))
            return copy.deepcopy(item) if item else None

    def put(
        self,
        *,
        user_id: UUID,
        method: str,
        path: str,
        key: str,
        request_hash: str,
        response: Any,
    ) -> None:
        with self._lock:
            self._items[(user_id, method, path, key)] = (request_hash, copy.deepcopy(response))


class NullMerklePlacementReader:
    def get_placement(self, credential_id: UUID) -> MerklePlacementDTO | None:
        return None


class NullVerificationCacheInvalidator:
    def invalidate_credential(self, credential_id: UUID) -> None:
        return None


class LocalObjectStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_key: str) -> Path:
        target = (self.root / object_key).resolve()
        if self.root not in target.parents:
            raise ValueError("invalid object key")
        return target

    def put_temporary(self, object_key: str, content: bytes, content_type: str) -> None:
        target = self._path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def promote(self, temporary_key: str, final_key: str) -> None:
        source = self._path(temporary_key)
        target = self._path(final_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)

    def delete(self, object_key: str) -> None:
        target = self._path(object_key)
        if target.exists():
            target.unlink()

    def presigned_get(self, object_key: str, expires_seconds: int) -> str:
        # Development adapter only. The MinIO adapter returns an actual signed URL.
        return f"/api/v1/_local-storage/{object_key}?expiresIn={expires_seconds}"


class MinioObjectStorage:
    def __init__(
        self,
        *,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool,
    ) -> None:
        from minio import Minio

        self.client = Minio(
            endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )
        self.bucket = bucket
        if not self.client.bucket_exists(bucket):
            self.client.make_bucket(bucket)

    def put_temporary(self, object_key: str, content: bytes, content_type: str) -> None:
        from io import BytesIO

        self.client.put_object(
            self.bucket, object_key, BytesIO(content), len(content), content_type=content_type
        )

    def promote(self, temporary_key: str, final_key: str) -> None:
        from minio.commonconfig import CopySource

        self.client.copy_object(self.bucket, final_key, CopySource(self.bucket, temporary_key))
        self.client.remove_object(self.bucket, temporary_key)

    def delete(self, object_key: str) -> None:
        self.client.remove_object(self.bucket, object_key)

    def presigned_get(self, object_key: str, expires_seconds: int) -> str:
        from datetime import timedelta

        return self.client.presigned_get_object(
            self.bucket, object_key, expires=timedelta(seconds=expires_seconds)
        )

