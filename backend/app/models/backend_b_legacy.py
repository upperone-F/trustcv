from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    CategoryStatus,
    CorrectionRequestStatus,
    CredentialStatus,
    EvidenceStorageStatus,
    ReviewDecision,
    ReviewStatus,
    RevocationAction,
    TemplateStatus,
)
from app.db.base import Base, RowVersionMixin, TimestampMixin, UUIDPrimaryKeyMixin


def _json_check(name: str, column: str) -> CheckConstraint:
    return CheckConstraint(f"ISJSON({column}) = 1", name=name).ddl_if(dialect="mssql")


class CredentialCategory(UUIDPrimaryKeyMixin, TimestampMixin, RowVersionMixin, Base):
    __tablename__ = "credential_categories"
    __table_args__ = (
        UniqueConstraint("institution_id", "code", name="uq_credential_categories_institution_code"),
        Index("ix_credential_categories_status_sort", "status", "sort_order"),
    )

    institution_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=CategoryStatus.ACTIVE.value, nullable=False
    )


class CredentialTemplate(UUIDPrimaryKeyMixin, TimestampMixin, RowVersionMixin, Base):
    __tablename__ = "credential_templates"
    __table_args__ = (
        UniqueConstraint(
            "institution_id", "code", "version", name="uq_credential_templates_institution_code_version"
        ),
        _json_check("ck_credential_templates_schema_json", "schema_json"),
        _json_check("ck_credential_templates_disclosure_policy_json", "disclosure_policy_json"),
        Index("ix_credential_templates_institution_status", "institution_id", "status"),
    )

    institution_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("credential_categories.id", ondelete="NO ACTION"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    disclosure_policy_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=TemplateStatus.DRAFT.value, nullable=False
    )
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)

    category: Mapped[CredentialCategory] = relationship(lazy="joined")


class Credential(UUIDPrimaryKeyMixin, TimestampMixin, RowVersionMixin, Base):
    __tablename__ = "credentials"
    __table_args__ = (
        UniqueConstraint("credential_no", name="uq_credentials_credential_no"),
        UniqueConstraint(
            "institution_id", "business_key_hash", name="uq_credentials_institution_business_key_hash"
        ),
        CheckConstraint("version >= 1", name="ck_credentials_version_positive"),
        CheckConstraint("previous_credential_id IS NULL OR previous_credential_id <> id", name="ck_credentials_previous_not_self"),
        _json_check("ck_credentials_claims_json", "claims_json"),
        Index("ix_credentials_student_status", "student_id", "status"),
        Index("ix_credentials_institution_status_category", "institution_id", "status", "category_id"),
        Index("ix_credentials_college_status", "college_id", "status"),
        Index("ix_credentials_previous", "previous_credential_id"),
        Index("ix_credentials_correction_request", "correction_request_id"),
        Index("ix_credentials_canonical_hash", "canonical_hash"),
        Index("ix_credentials_created_at", "created_at"),
    )

    credential_no: Mapped[str] = mapped_column(String(50), nullable=False)
    institution_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    student_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    college_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("credential_categories.id", ondelete="NO ACTION"), nullable=False
    )
    template_id: Mapped[UUID] = mapped_column(
        ForeignKey("credential_templates.id", ondelete="NO ACTION"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    claims_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    business_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    canonical_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nonce_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    previous_credential_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=True
    )
    correction_request_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=CredentialStatus.DRAFT.value, nullable=False
    )
    issued_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)

    category: Mapped[CredentialCategory] = relationship(lazy="joined")
    template: Mapped[CredentialTemplate] = relationship(lazy="joined")
    evidence_files: Mapped[list[EvidenceFile]] = relationship(
        back_populates="credential", lazy="selectin"
    )
    reviews: Mapped[list[ReviewRecord]] = relationship(back_populates="credential")


class EvidenceFile(UUIDPrimaryKeyMixin, RowVersionMixin, Base):
    __tablename__ = "evidence_files"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_evidence_files_object_key"),
        CheckConstraint("file_size > 0", name="ck_evidence_files_size_positive"),
        Index("ix_evidence_files_credential_status", "credential_id", "storage_status"),
    )

    credential_id: Mapped[UUID] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=False
    )
    object_key: Mapped[str] = mapped_column(String(255), nullable=False)
    original_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_status: Mapped[str] = mapped_column(
        String(32), default=EvidenceStorageStatus.TEMPORARY.value, nullable=False
    )
    uploaded_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    credential: Mapped[Credential] = relationship(back_populates="evidence_files")


class ReviewRecord(UUIDPrimaryKeyMixin, RowVersionMixin, Base):
    __tablename__ = "review_records"
    __table_args__ = (
        UniqueConstraint("credential_id", "round_no", name="uq_review_records_credential_round"),
        CheckConstraint("round_no >= 1", name="ck_review_records_round_positive"),
        Index("ix_review_records_status_submitted", "status", "submitted_at"),
        Index("ix_review_records_reviewer_status", "reviewer_id", "status"),
    )

    credential_id: Mapped[UUID] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=False
    )
    round_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=ReviewStatus.PENDING.value, nullable=False)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    submitted_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    credential_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    credential: Mapped[Credential] = relationship(back_populates="reviews", lazy="joined")


class RevocationRecord(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "revocation_records"
    __table_args__ = (Index("ix_revocation_records_credential", "credential_id", "created_at"),)

    credential_id: Mapped[UUID] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(String(32), default=RevocationAction.REVOKE.value, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    public_message: Mapped[str] = mapped_column(String(255), nullable=False)
    internal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    replacement_credential_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CorrectionRequest(UUIDPrimaryKeyMixin, RowVersionMixin, Base):
    __tablename__ = "correction_requests"
    __table_args__ = (Index("ix_correction_requests_status_created", "status", "created_at"),)

    credential_id: Mapped[UUID] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=False
    )
    student_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_object_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=CorrectionRequestStatus.PENDING.value, nullable=False
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    replacement_credential_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="NO ACTION"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

