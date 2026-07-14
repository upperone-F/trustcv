from enum import StrEnum


class CredentialStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_REVIEW = "PENDING_REVIEW"
    REJECTED = "REJECTED"
    APPROVED = "APPROVED"
    ANCHORED = "ANCHORED"
    REVOKED = "REVOKED"
    REPLACED = "REPLACED"


class CategoryStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class TemplateStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class EvidenceStorageStatus(StrEnum):
    TEMPORARY = "TEMPORARY"
    ACTIVE = "ACTIVE"
    DELETED = "DELETED"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"


class ReviewDecision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    RETURN_FOR_COMPLETION = "RETURN_FOR_COMPLETION"


class CorrectionRequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class RevocationAction(StrEnum):
    REVOKE = "REVOKE"
    REPLACE = "REPLACE"


class CredentialCategoryCode(StrEnum):
    COURSE = "COURSE"
    COMPETITION = "COMPETITION"
    POSITION = "POSITION"
    RESEARCH = "RESEARCH"
    TRAINING = "TRAINING"

