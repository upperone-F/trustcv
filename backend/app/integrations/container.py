from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.integrations.defaults import (
    DemoStudentDirectory,
    LocalObjectStorage,
    MemoryIdempotencyStore,
    MinioObjectStorage,
    NullMerklePlacementReader,
    NullVerificationCacheInvalidator,
    StructuredLogAuditWriter,
)


@lru_cache
def student_directory() -> DemoStudentDirectory:
    return DemoStudentDirectory()


@lru_cache
def audit_writer() -> StructuredLogAuditWriter:
    return StructuredLogAuditWriter()


@lru_cache
def idempotency_store() -> MemoryIdempotencyStore:
    return MemoryIdempotencyStore()


@lru_cache
def merkle_placement_reader() -> NullMerklePlacementReader:
    return NullMerklePlacementReader()


@lru_cache
def verification_cache_invalidator() -> NullVerificationCacheInvalidator:
    return NullVerificationCacheInvalidator()


@lru_cache
def object_storage() -> LocalObjectStorage | MinioObjectStorage:
    settings = get_settings()
    if settings.storage_backend.lower() == "minio":
        return MinioObjectStorage(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            bucket=settings.minio_bucket,
            secure=settings.minio_secure,
        )
    return LocalObjectStorage(settings.resolved_local_storage_path())

