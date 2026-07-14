"""Backend-B ORM with SQL Server V1.1 physical type calibration.

The class mappings live in ``backend_b_legacy`` to keep the domain declaration
readable. This module applies dialect-exact SQL Server types before the mappings
are used by a Session. Alembic remains the authoritative DDL source.
"""

from __future__ import annotations

from sqlalchemy import CHAR, DateTime, LargeBinary, Unicode, UnicodeText
from sqlalchemy.dialects import mssql

from app.models.backend_b_legacy import *  # noqa: F401,F403


DATETIME2_3 = DateTime(timezone=False).with_variant(mssql.DATETIME2(precision=3), "mssql")
VARBINARY_MAX = LargeBinary().with_variant(mssql.VARBINARY(None), "mssql")
ROWVERSION = LargeBinary(8).with_variant(mssql.ROWVERSION(convert_int=False), "mssql")


def _type(model: type, column: str, value) -> None:
    model.__table__.c[column].type = value


for model in (
    CredentialCategory,
    CredentialTemplate,
    Credential,
    EvidenceFile,
    ReviewRecord,
    CorrectionRequest,
):
    _type(model, "row_version", ROWVERSION)

for model, columns in {
    CredentialCategory: ("created_at", "updated_at"),
    CredentialTemplate: ("effective_at", "created_at", "updated_at"),
    Credential: ("submitted_at", "reviewed_at", "published_at", "created_at", "updated_at"),
    EvidenceFile: ("created_at",),
    ReviewRecord: ("submitted_at", "decided_at", "created_at"),
    RevocationRecord: ("created_at",),
    CorrectionRequest: ("created_at", "reviewed_at"),
}.items():
    for column in columns:
        _type(model, column, DATETIME2_3)

for model, columns in {
    CredentialCategory: {"name": 50, "description": 255},
    CredentialTemplate: {"code": 50, "name": 100, "version": 20},
    Credential: {"credential_no": 50, "title": 150, "source_reference": 100},
    EvidenceFile: {"object_key": 255, "original_file_name": 255, "mime_type": 100, "description": 255},
    ReviewRecord: {"comment": 500},
    RevocationRecord: {"public_message": 255, "internal_reason": 1000},
    CorrectionRequest: {"reason": 1000, "evidence_object_key": 255, "review_comment": 500},
}.items():
    for column, length in columns.items():
        _type(model, column, Unicode(length))

for model, columns in {
    Credential: ("business_key_hash", "evidence_hash", "canonical_hash"),
    EvidenceFile: ("sha256",),
    ReviewRecord: ("credential_snapshot_hash",),
}.items():
    for column in columns:
        _type(model, column, CHAR(64))

_type(Credential, "nonce_ciphertext", VARBINARY_MAX)

__all__ = [
    "CredentialCategory",
    "CredentialTemplate",
    "Credential",
    "EvidenceFile",
    "ReviewRecord",
    "RevocationRecord",
    "CorrectionRequest",
]

