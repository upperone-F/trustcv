from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.core.enums import (
    CorrectionRequestStatus,
    CredentialStatus,
    ReviewDecision,
    ReviewStatus,
    TemplateStatus,
)
from app.schemas.common import ApiModel


class CategoryOut(ApiModel):
    id: UUID
    institution_id: UUID | None
    code: str
    name: str
    description: str | None
    sort_order: int
    status: str
    row_version: str


class TemplateCreate(ApiModel):
    category_id: UUID
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=20)
    schema: dict[str, Any]
    disclosure_policy: dict[str, Any] | None = None
    effective_at: datetime | None = None


class TemplateUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    schema: dict[str, Any] | None = None
    disclosure_policy: dict[str, Any] | None = None
    effective_at: datetime | None = None


class TemplateOut(ApiModel):
    id: UUID
    institution_id: UUID
    category_id: UUID
    category_code: str
    category_name: str
    code: str
    name: str
    version: str
    schema: dict[str, Any]
    disclosure_policy: dict[str, Any] | None
    status: TemplateStatus
    effective_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    row_version: str


class StudentSummary(ApiModel):
    id: UUID
    student_no: str
    name: str
    college_id: UUID
    college_name: str
    major: str | None = None
    enrollment_year: int | None = None
    status: str = "ACTIVE"


class CredentialCreate(ApiModel):
    student_id: UUID
    template_id: UUID
    title: str = Field(min_length=1, max_length=150)
    claims: dict[str, Any]
    source_reference: str | None = Field(default=None, max_length=100)


class CredentialUpdate(ApiModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    claims: dict[str, Any] | None = None
    source_reference: str | None = Field(default=None, max_length=100)


class CredentialSummary(ApiModel):
    id: UUID
    credential_no: str
    student: StudentSummary
    category_code: str
    category_name: str
    title: str
    status: CredentialStatus
    version: int
    issued_at: date | None
    reviewed_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    row_version: str


class CredentialDetail(ApiModel):
    id: UUID
    credential_no: str
    student_id: UUID
    institution_id: UUID
    category_id: UUID
    category_code: str
    template_id: UUID
    template_version: str
    title: str
    claims: dict[str, Any]
    source_reference: str | None
    status: CredentialStatus
    version: int
    previous_credential_id: UUID | None
    canonical_hash: str | None
    evidence_hash: str | None
    merkle_batch_id: UUID | None = None
    leaf_index: int | None = None
    created_by: UUID
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    row_version: str


class SubmitCredential(ApiModel):
    comment: str | None = Field(default=None, max_length=500)


class SubmitResult(ApiModel):
    credential_id: UUID
    review_id: UUID
    status: Literal["PENDING_REVIEW"]


class EvidenceOut(ApiModel):
    id: UUID
    credential_id: UUID
    file_name: str
    mime_type: str
    size: int
    sha256: str
    file_type: str
    description: str | None
    created_at: datetime
    row_version: str


class DownloadUrlOut(ApiModel):
    url: str
    expires_in: int


class ReviewDecisionRequest(ApiModel):
    comment: str | None = Field(default=None, max_length=500)
    review_row_version: str | None = None
    credential_row_version: str | None = None


class ReviewRejectRequest(ApiModel):
    reason_code: str = Field(min_length=1, max_length=64)
    comment: str = Field(min_length=5, max_length=500)
    review_row_version: str | None = None
    credential_row_version: str | None = None


class BatchApproveRequest(ApiModel):
    review_ids: list[UUID] = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=500)


class ReviewOut(ApiModel):
    id: UUID
    credential_id: UUID
    round_no: int
    status: ReviewStatus
    decision: ReviewDecision | None
    submitted_by: UUID
    submitted_at: datetime
    reviewer_id: UUID | None
    reason_code: str | None
    comment: str | None
    credential_snapshot_hash: str | None
    decided_at: datetime | None
    created_at: datetime
    row_version: str
    credential: CredentialDetail


class RevocationCreate(ApiModel):
    reason_code: str = Field(min_length=1, max_length=64)
    public_message: str = Field(min_length=1, max_length=255)
    internal_reason: str | None = Field(default=None, max_length=1000)


class RevocationOut(ApiModel):
    id: UUID
    credential_id: UUID
    action_type: str
    reason_code: str
    public_message: str
    internal_reason: str | None
    operator_id: UUID
    approved_by: UUID | None
    replacement_credential_id: UUID | None
    created_at: datetime


class CorrectionCreate(ApiModel):
    reason: str = Field(min_length=1, max_length=1000)
    corrected_title: str = Field(min_length=1, max_length=150)
    corrected_claims: dict[str, Any]


class StudentCorrectionCreate(ApiModel):
    reason: str = Field(min_length=1, max_length=1000)
    evidence_object_key: str | None = Field(default=None, max_length=255)


class CorrectionDecisionRequest(ApiModel):
    review_comment: str | None = Field(default=None, max_length=500)
    corrected_title: str | None = Field(default=None, min_length=1, max_length=150)
    corrected_claims: dict[str, Any] | None = None


class CorrectionRejectRequest(ApiModel):
    review_comment: str = Field(min_length=5, max_length=500)


class CorrectionRequestOut(ApiModel):
    id: UUID
    credential_id: UUID
    student_id: UUID
    reason: str
    evidence_object_key: str | None
    status: CorrectionRequestStatus
    reviewer_id: UUID | None
    review_comment: str | None
    replacement_credential_id: UUID | None
    created_at: datetime
    reviewed_at: datetime | None
    row_version: str


class CredentialQuery(ApiModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: str | None = None
    category_code: str | None = None
    keyword: str | None = Field(default=None, max_length=100)
    sort_by: Literal["createdAt", "updatedAt", "issuedAt", "title"] = "createdAt"
    sort_order: Literal["asc", "desc"] = "desc"

    @field_validator("status")
    @classmethod
    def validate_status_list(cls, value: str | None) -> str | None:
        if value:
            allowed = {item.value for item in CredentialStatus}
            invalid = set(value.split(",")) - allowed
            if invalid:
                raise ValueError(f"unknown credential status: {sorted(invalid)}")
        return value

