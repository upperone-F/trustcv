from __future__ import annotations

from typing import Iterable
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.backend_b import (
    CorrectionRequest,
    Credential,
    CredentialCategory,
    CredentialTemplate,
    EvidenceFile,
    ReviewRecord,
    RevocationRecord,
)


class BackendBRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_categories(self, institution_id: UUID) -> list[CredentialCategory]:
        return list(
            self.session.scalars(
                select(CredentialCategory)
                .where(
                    or_(
                        CredentialCategory.institution_id.is_(None),
                        CredentialCategory.institution_id == institution_id,
                    )
                )
                .order_by(CredentialCategory.sort_order, CredentialCategory.code)
            )
        )

    def get_category(self, category_id: UUID, institution_id: UUID) -> CredentialCategory | None:
        return self.session.scalar(
            select(CredentialCategory).where(
                CredentialCategory.id == category_id,
                or_(
                    CredentialCategory.institution_id.is_(None),
                    CredentialCategory.institution_id == institution_id,
                ),
            )
        )

    def list_templates(
        self,
        institution_id: UUID,
        *,
        status: str | None = None,
        category_id: UUID | None = None,
    ) -> list[CredentialTemplate]:
        statement = select(CredentialTemplate).where(
            CredentialTemplate.institution_id == institution_id
        )
        if status:
            statement = statement.where(CredentialTemplate.status == status)
        if category_id:
            statement = statement.where(CredentialTemplate.category_id == category_id)
        return list(self.session.scalars(statement.order_by(CredentialTemplate.created_at.desc())))

    def get_template(
        self, template_id: UUID, institution_id: UUID, *, for_update: bool = False
    ) -> CredentialTemplate | None:
        statement = select(CredentialTemplate).where(
            CredentialTemplate.id == template_id,
            CredentialTemplate.institution_id == institution_id,
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def template_code_version_exists(
        self, institution_id: UUID, code: str, version: str
    ) -> bool:
        return bool(
            self.session.scalar(
                select(func.count()).select_from(CredentialTemplate).where(
                    CredentialTemplate.institution_id == institution_id,
                    CredentialTemplate.code == code,
                    CredentialTemplate.version == version,
                )
            )
        )

    def template_is_used(self, template_id: UUID) -> bool:
        return bool(
            self.session.scalar(
                select(func.count()).select_from(Credential).where(
                    Credential.template_id == template_id
                )
            )
        )

    def get_credential(
        self, credential_id: UUID, institution_id: UUID, *, for_update: bool = False
    ) -> Credential | None:
        statement: Select[tuple[Credential]] = (
            select(Credential)
            .options(selectinload(Credential.evidence_files))
            .where(
                Credential.id == credential_id,
                Credential.institution_id == institution_id,
            )
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def list_credentials(
        self,
        institution_id: UUID,
        *,
        college_id: UUID | None,
        statuses: list[str] | None,
        category_code: str | None,
        keyword: str | None,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
    ) -> tuple[list[Credential], int]:
        filters = [Credential.institution_id == institution_id]
        if college_id:
            filters.append(Credential.college_id == college_id)
        if statuses:
            filters.append(Credential.status.in_(statuses))
        if category_code:
            filters.append(Credential.category.has(code=category_code))
        if keyword:
            filters.append(
                or_(Credential.title.contains(keyword), Credential.credential_no.contains(keyword))
            )
        total = int(
            self.session.scalar(select(func.count()).select_from(Credential).where(*filters)) or 0
        )
        sort_columns = {
            "createdAt": Credential.created_at,
            "updatedAt": Credential.updated_at,
            "issuedAt": Credential.issued_at,
            "title": Credential.title,
        }
        order = sort_columns[sort_by].desc() if sort_order == "desc" else sort_columns[sort_by].asc()
        items = list(
            self.session.scalars(
                select(Credential)
                .where(*filters)
                .order_by(order)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def business_key_exists(self, institution_id: UUID, digest: str) -> bool:
        return bool(
            self.session.scalar(
                select(func.count()).select_from(Credential).where(
                    Credential.institution_id == institution_id,
                    Credential.business_key_hash == digest,
                    Credential.previous_credential_id.is_(None),
                )
            )
        )

    def list_evidence(self, credential_id: UUID, *, include_deleted: bool = False) -> list[EvidenceFile]:
        statement = select(EvidenceFile).where(EvidenceFile.credential_id == credential_id)
        if not include_deleted:
            statement = statement.where(EvidenceFile.storage_status != "DELETED")
        return list(self.session.scalars(statement.order_by(EvidenceFile.created_at)))

    def get_evidence(self, file_id: UUID, *, for_update: bool = False) -> EvidenceFile | None:
        statement = select(EvidenceFile).where(EvidenceFile.id == file_id)
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def active_evidence_count(self, credential_id: UUID) -> int:
        return int(
            self.session.scalar(
                select(func.count()).select_from(EvidenceFile).where(
                    EvidenceFile.credential_id == credential_id,
                    EvidenceFile.storage_status == "ACTIVE",
                )
            )
            or 0
        )

    def next_review_round(self, credential_id: UUID) -> int:
        return int(
            self.session.scalar(
                select(func.coalesce(func.max(ReviewRecord.round_no), 0)).where(
                    ReviewRecord.credential_id == credential_id
                )
            )
            or 0
        ) + 1

    def get_review(
        self, review_id: UUID, institution_id: UUID, *, for_update: bool = False
    ) -> ReviewRecord | None:
        statement = (
            select(ReviewRecord)
            .join(ReviewRecord.credential)
            .where(
                ReviewRecord.id == review_id,
                Credential.institution_id == institution_id,
            )
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def list_reviews(
        self,
        institution_id: UUID,
        *,
        college_id: UUID | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ReviewRecord], int]:
        filters = [Credential.institution_id == institution_id]
        if college_id:
            filters.append(Credential.college_id == college_id)
        if status:
            filters.append(ReviewRecord.status == status)
        base = select(ReviewRecord).join(ReviewRecord.credential).where(*filters)
        total = int(
            self.session.scalar(
                select(func.count()).select_from(ReviewRecord).join(ReviewRecord.credential).where(*filters)
            )
            or 0
        )
        items = list(
            self.session.scalars(
                base.order_by(ReviewRecord.submitted_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_revocations(
        self, institution_id: UUID, *, page: int, page_size: int
    ) -> tuple[list[RevocationRecord], int]:
        filters = [Credential.institution_id == institution_id]
        total = int(
            self.session.scalar(
                select(func.count())
                .select_from(RevocationRecord)
                .join(Credential, Credential.id == RevocationRecord.credential_id)
                .where(*filters)
            )
            or 0
        )
        items = list(
            self.session.scalars(
                select(RevocationRecord)
                .join(Credential, Credential.id == RevocationRecord.credential_id)
                .where(*filters)
                .order_by(RevocationRecord.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def get_correction(
        self, request_id: UUID, institution_id: UUID, *, for_update: bool = False
    ) -> CorrectionRequest | None:
        statement = (
            select(CorrectionRequest)
            .join(Credential, Credential.id == CorrectionRequest.credential_id)
            .where(
                CorrectionRequest.id == request_id,
                Credential.institution_id == institution_id,
            )
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def pending_correction_exists(self, student_id: UUID, credential_id: UUID) -> bool:
        return bool(
            self.session.scalar(
                select(func.count()).select_from(CorrectionRequest).where(
                    CorrectionRequest.student_id == student_id,
                    CorrectionRequest.credential_id == credential_id,
                    CorrectionRequest.status == "PENDING",
                )
            )
        )

    def list_corrections(
        self, institution_id: UUID, *, status: str | None, page: int, page_size: int
    ) -> tuple[list[CorrectionRequest], int]:
        filters = [Credential.institution_id == institution_id]
        if status:
            filters.append(CorrectionRequest.status == status)
        count_statement = (
            select(func.count())
            .select_from(CorrectionRequest)
            .join(Credential, Credential.id == CorrectionRequest.credential_id)
            .where(*filters)
        )
        total = int(self.session.scalar(count_statement) or 0)
        items = list(
            self.session.scalars(
                select(CorrectionRequest)
                .join(Credential, Credential.id == CorrectionRequest.credential_id)
                .where(*filters)
                .order_by(CorrectionRequest.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def add_all(self, entities: Iterable[object]) -> None:
        self.session.add_all(list(entities))

