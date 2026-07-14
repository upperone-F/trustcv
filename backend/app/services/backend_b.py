from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import (
    CorrectionRequestStatus,
    CredentialStatus,
    EvidenceStorageStatus,
    ReviewDecision,
    ReviewStatus,
    RevocationAction,
    TemplateStatus,
)
from app.core.errors import AppError, conflict, not_found
from app.core.time import utc_now
from app.integrations.contracts import (
    AuditWriter,
    MerklePlacementReader,
    ObjectStorage,
    Principal,
    StudentDTO,
    StudentDirectory,
    VerificationCacheInvalidator,
    VerifiableCredentialDTO,
)
from app.models.backend_b import (
    CorrectionRequest,
    Credential,
    CredentialCategory,
    CredentialTemplate,
    EvidenceFile,
    ReviewRecord,
    RevocationRecord,
)
from app.repositories.backend_b import BackendBRepository
from app.schemas.backend_b import (
    CategoryOut,
    CorrectionCreate,
    CorrectionDecisionRequest,
    CorrectionRequestOut,
    CorrectionRejectRequest,
    CredentialCreate,
    CredentialDetail,
    CredentialSummary,
    CredentialUpdate,
    DownloadUrlOut,
    EvidenceOut,
    ReviewDecisionRequest,
    ReviewOut,
    ReviewRejectRequest,
    RevocationCreate,
    RevocationOut,
    StudentCorrectionCreate,
    StudentSummary,
    SubmitCredential,
    SubmitResult,
    TemplateCreate,
    TemplateOut,
    TemplateUpdate,
)
from app.schemas.common import PageData, decode_row_version, encode_row_version
from app.services.hashing import (
    business_key_hash,
    combined_evidence_hash,
    create_encrypted_nonce,
    credential_canonical_hash,
    decrypt_nonce,
    hash_object,
)


class BackendBService:
    def __init__(
        self,
        session: Session,
        *,
        settings: Settings,
        students: StudentDirectory,
        audit: AuditWriter,
        storage: ObjectStorage,
        merkle: MerklePlacementReader,
        cache: VerificationCacheInvalidator,
    ) -> None:
        self.session = session
        self.settings = settings
        self.students = students
        self.audit = audit
        self.storage = storage
        self.merkle = merkle
        self.cache = cache
        self.repo = BackendBRepository(session)

    @staticmethod
    def _assert_row_version(actual: bytes, expected: str | None) -> None:
        if expected is None:
            raise AppError("VALIDATION_ERROR", "必须提供 If-Match", 422)
        try:
            decoded = decode_row_version(expected)
        except ValueError as exc:
            raise AppError("VALIDATION_ERROR", "If-Match 不是有效 rowVersion", 422) from exc
        if decoded != actual:
            raise conflict("RESOURCE_VERSION_CONFLICT", "资源已被其他请求更新")

    @staticmethod
    def _assert_scope(principal: Principal, credential: Credential) -> None:
        if credential.institution_id != principal.institution_id:
            raise AppError("DATA_SCOPE_DENIED", "资源不属于当前机构", 403)
        if "COLLEGE_REVIEWER" in principal.roles and credential.college_id != principal.college_id:
            raise AppError("DATA_SCOPE_DENIED", "资源不属于当前学院", 403)

    @staticmethod
    def _issued_at(claims: dict[str, Any]) -> date | None:
        value = claims.get("issuedAt") or claims.get("issued_at")
        if value is None:
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError as exc:
            raise AppError(
                "CLAIMS_SCHEMA_INVALID",
                "claims.issuedAt 必须是 YYYY-MM-DD",
                422,
                field_errors=[
                    {"field": "claims.issuedAt", "reason": "format", "message": "日期格式不合法"}
                ],
            ) from exc

    @staticmethod
    def _validate_schema_definition(schema: dict[str, Any]) -> None:
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise AppError("VALIDATION_ERROR", "模板 Schema 不合法", 422, {"error": exc.message}) from exc

    @staticmethod
    def _validate_claims(template: CredentialTemplate, claims: dict[str, Any]) -> None:
        schema = dict(template.schema_json)
        schema["additionalProperties"] = False
        errors = sorted(
            Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(claims),
            key=lambda error: list(error.path),
        )
        if errors:
            field_errors = [
                {
                    "field": "claims" + ("." + ".".join(map(str, error.path)) if error.path else ""),
                    "reason": error.validator or "schema",
                    "message": error.message,
                }
                for error in errors
            ]
            raise AppError(
                "CLAIMS_SCHEMA_INVALID", "动态字段不符合模板", 422, field_errors=field_errors
            )

    def _student(self, student_id: UUID, institution_id: UUID) -> StudentDTO:
        student = self.students.get_student(student_id)
        if not student or student.institution_id != institution_id:
            raise not_found("STUDENT_NOT_FOUND", "学生不存在")
        if student.status not in {"ACTIVE", "GRADUATED"}:
            raise conflict("INVALID_STATE_TRANSITION", "学生状态不可创建凭证")
        return student

    @staticmethod
    def _student_out(student: StudentDTO) -> StudentSummary:
        return StudentSummary(
            id=student.id,
            student_no=student.student_no,
            name=student.name,
            college_id=student.college_id,
            college_name=student.college_name,
            major=student.major,
            enrollment_year=student.enrollment_year,
            status=student.status,
        )

    def category_out(self, category: CredentialCategory) -> CategoryOut:
        return CategoryOut(
            id=category.id,
            institution_id=category.institution_id,
            code=category.code,
            name=category.name,
            description=category.description,
            sort_order=category.sort_order,
            status=category.status,
            row_version=encode_row_version(category.row_version),
        )

    def template_out(self, template: CredentialTemplate) -> TemplateOut:
        return TemplateOut(
            id=template.id,
            institution_id=template.institution_id,
            category_id=template.category_id,
            category_code=template.category.code,
            category_name=template.category.name,
            code=template.code,
            name=template.name,
            version=template.version,
            schema=template.schema_json,
            disclosure_policy=template.disclosure_policy_json,
            status=template.status,
            effective_at=template.effective_at,
            created_by=template.created_by,
            created_at=template.created_at,
            updated_at=template.updated_at,
            row_version=encode_row_version(template.row_version),
        )

    def credential_detail(self, credential: Credential) -> CredentialDetail:
        placement = self.merkle.get_placement(credential.id)
        return CredentialDetail(
            id=credential.id,
            credential_no=credential.credential_no,
            student_id=credential.student_id,
            institution_id=credential.institution_id,
            category_id=credential.category_id,
            category_code=credential.category.code,
            template_id=credential.template_id,
            template_version=credential.template.version,
            title=credential.title,
            claims=credential.claims_json,
            source_reference=credential.source_reference,
            status=credential.status,
            version=credential.version,
            previous_credential_id=credential.previous_credential_id,
            canonical_hash=credential.canonical_hash,
            evidence_hash=credential.evidence_hash,
            merkle_batch_id=placement.batch_id if placement else None,
            leaf_index=placement.leaf_index if placement else None,
            created_by=credential.created_by,
            reviewed_by=credential.reviewed_by,
            reviewed_at=credential.reviewed_at,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
            row_version=encode_row_version(credential.row_version),
        )

    def credential_summary(self, credential: Credential) -> CredentialSummary:
        student = self._student(credential.student_id, credential.institution_id)
        return CredentialSummary(
            id=credential.id,
            credential_no=credential.credential_no,
            student=self._student_out(student),
            category_code=credential.category.code,
            category_name=credential.category.name,
            title=credential.title,
            status=credential.status,
            version=credential.version,
            issued_at=credential.issued_at,
            reviewed_at=credential.reviewed_at,
            published_at=credential.published_at,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
            row_version=encode_row_version(credential.row_version),
        )

    def evidence_out(self, item: EvidenceFile) -> EvidenceOut:
        return EvidenceOut(
            id=item.id,
            credential_id=item.credential_id,
            file_name=item.original_file_name,
            mime_type=item.mime_type,
            size=item.file_size,
            sha256=item.sha256,
            file_type=item.file_type,
            description=item.description,
            created_at=item.created_at,
            row_version=encode_row_version(item.row_version),
        )

    def correction_out(self, item: CorrectionRequest) -> CorrectionRequestOut:
        return CorrectionRequestOut(
            id=item.id,
            credential_id=item.credential_id,
            student_id=item.student_id,
            reason=item.reason,
            evidence_object_key=item.evidence_object_key,
            status=item.status,
            reviewer_id=item.reviewer_id,
            review_comment=item.review_comment,
            replacement_credential_id=item.replacement_credential_id,
            created_at=item.created_at,
            reviewed_at=item.reviewed_at,
            row_version=encode_row_version(item.row_version),
        )

    def review_out(self, review: ReviewRecord) -> ReviewOut:
        return ReviewOut(
            id=review.id,
            credential_id=review.credential_id,
            round_no=review.round_no,
            status=review.status,
            decision=review.decision,
            submitted_by=review.submitted_by,
            submitted_at=review.submitted_at,
            reviewer_id=review.reviewer_id,
            reason_code=review.reason_code,
            comment=review.comment,
            credential_snapshot_hash=review.credential_snapshot_hash,
            decided_at=review.decided_at,
            created_at=review.created_at,
            row_version=encode_row_version(review.row_version),
            credential=self.credential_detail(review.credential),
        )

    def list_categories(self, principal: Principal) -> list[CategoryOut]:
        return [self.category_out(item) for item in self.repo.list_categories(principal.institution_id)]

    def create_template(self, principal: Principal, payload: TemplateCreate) -> TemplateOut:
        self._validate_schema_definition(payload.schema)
        category = self.repo.get_category(payload.category_id, principal.institution_id)
        if not category:
            raise not_found("RESOURCE_NOT_FOUND", "凭证分类不存在")
        if category.status != "ACTIVE":
            raise conflict("INVALID_STATE_TRANSITION", "凭证分类已停用")
        if self.repo.template_code_version_exists(principal.institution_id, payload.code, payload.version):
            raise conflict("DUPLICATE_RESOURCE", "模板代码和版本已存在")
        template = CredentialTemplate(
            institution_id=principal.institution_id,
            category_id=payload.category_id,
            code=payload.code,
            name=payload.name,
            version=payload.version,
            schema_json=payload.schema,
            disclosure_policy_json=payload.disclosure_policy,
            status=TemplateStatus.DRAFT.value,
            effective_at=payload.effective_at,
            created_by=principal.user_id,
        )
        self.session.add(template)
        self.session.commit()
        self.session.refresh(template)
        return self.template_out(template)

    def update_template(
        self, principal: Principal, template_id: UUID, payload: TemplateUpdate, if_match: str
    ) -> TemplateOut:
        template = self.repo.get_template(template_id, principal.institution_id, for_update=True)
        if not template:
            raise not_found("RESOURCE_NOT_FOUND", "凭证模板不存在")
        self._assert_row_version(template.row_version, if_match)
        if template.status != TemplateStatus.DRAFT.value or self.repo.template_is_used(template.id):
            raise conflict("INVALID_STATE_TRANSITION", "已启用或已被使用的模板必须创建新版本")
        changes = payload.model_dump(exclude_unset=True)
        if "schema" in changes:
            self._validate_schema_definition(changes["schema"])
            template.schema_json = changes["schema"]
        if "disclosure_policy" in changes:
            template.disclosure_policy_json = changes["disclosure_policy"]
        if "name" in changes:
            template.name = changes["name"]
        if "effective_at" in changes:
            template.effective_at = changes["effective_at"]
        self.session.commit()
        self.session.refresh(template)
        return self.template_out(template)

    def set_template_status(
        self, principal: Principal, template_id: UUID, status: TemplateStatus
    ) -> TemplateOut:
        template = self.repo.get_template(template_id, principal.institution_id, for_update=True)
        if not template:
            raise not_found("RESOURCE_NOT_FOUND", "凭证模板不存在")
        if status == TemplateStatus.ACTIVE:
            self._validate_schema_definition(template.schema_json)
            template.effective_at = template.effective_at or utc_now()
        template.status = status.value
        self.session.commit()
        self.session.refresh(template)
        return self.template_out(template)

    def create_credential(self, principal: Principal, payload: CredentialCreate) -> CredentialDetail:
        student = self._student(payload.student_id, principal.institution_id)
        template = self.repo.get_template(payload.template_id, principal.institution_id)
        if not template:
            raise not_found("RESOURCE_NOT_FOUND", "凭证模板不存在")
        if template.status != TemplateStatus.ACTIVE.value:
            raise conflict("TEMPLATE_DISABLED", "模板未启用")
        self._validate_claims(template, payload.claims)
        issued_at = self._issued_at(payload.claims)
        digest = business_key_hash(
            institution_id=principal.institution_id,
            student_id=student.id,
            category_id=template.category_id,
            template_id=template.id,
            source_reference=payload.source_reference,
            issued_at=issued_at,
        )
        if self.repo.business_key_exists(principal.institution_id, digest):
            raise conflict("CREDENTIAL_DUPLICATE", "业务唯一键重复")
        now = utc_now()
        credential = Credential(
            credential_no=f"CRD-{now:%Y%m%d}-{uuid4().hex[:12].upper()}",
            institution_id=principal.institution_id,
            student_id=student.id,
            college_id=student.college_id,
            category_id=template.category_id,
            template_id=template.id,
            title=payload.title,
            claims_json=payload.claims,
            source_reference=payload.source_reference,
            business_key_hash=digest,
            nonce_ciphertext=create_encrypted_nonce(self.settings.app_secret),
            version=1,
            status=CredentialStatus.DRAFT.value,
            issued_at=issued_at,
            created_by=principal.user_id,
        )
        self.session.add(credential)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise conflict("CREDENTIAL_DUPLICATE", "凭证业务键已存在") from exc
        self.session.refresh(credential)
        self.audit.append(
            self.session,
            principal=principal,
            action="CREDENTIAL_CREATE",
            object_type="CREDENTIAL",
            object_id=credential.id,
        )
        return self.credential_detail(credential)

    def update_credential(
        self,
        principal: Principal,
        credential_id: UUID,
        payload: CredentialUpdate,
        if_match: str,
    ) -> CredentialDetail:
        credential = self.repo.get_credential(credential_id, principal.institution_id, for_update=True)
        if not credential:
            raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
        self._assert_scope(principal, credential)
        self._assert_row_version(credential.row_version, if_match)
        if credential.status not in {CredentialStatus.DRAFT.value, CredentialStatus.REJECTED.value}:
            raise conflict("CREDENTIAL_STATUS_NOT_EDITABLE", "当前状态不可编辑")
        changes = payload.model_dump(exclude_unset=True)
        claims = changes.get("claims", credential.claims_json)
        self._validate_claims(credential.template, claims)
        if "title" in changes:
            credential.title = changes["title"]
        if "claims" in changes:
            credential.claims_json = changes["claims"]
            credential.issued_at = self._issued_at(changes["claims"])
        if "source_reference" in changes:
            credential.source_reference = changes["source_reference"]
        credential.business_key_hash = business_key_hash(
            institution_id=credential.institution_id,
            student_id=credential.student_id,
            category_id=credential.category_id,
            template_id=credential.template_id,
            source_reference=credential.source_reference,
            issued_at=credential.issued_at,
            previous_credential_id=credential.previous_credential_id,
            version=credential.version,
        )
        credential.canonical_hash = None
        self.session.commit()
        self.session.refresh(credential)
        return self.credential_detail(credential)

    def submit_credential(
        self, principal: Principal, credential_id: UUID, payload: SubmitCredential
    ) -> SubmitResult:
        credential = self.repo.get_credential(credential_id, principal.institution_id, for_update=True)
        if not credential:
            raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
        self._assert_scope(principal, credential)
        if credential.status not in {CredentialStatus.DRAFT.value, CredentialStatus.REJECTED.value}:
            raise conflict("INVALID_STATE_TRANSITION", "当前凭证不能提交审核")
        self._validate_claims(credential.template, credential.claims_json)
        if self.repo.active_evidence_count(credential.id) < 1:
            raise AppError("VALIDATION_ERROR", "提交审核前至少上传一个有效证据文件", 422)
        now = utc_now()
        review = ReviewRecord(
            credential_id=credential.id,
            round_no=self.repo.next_review_round(credential.id),
            status=ReviewStatus.PENDING.value,
            submitted_by=principal.user_id,
            submitted_at=now,
            comment=payload.comment,
            created_at=now,
        )
        credential.status = CredentialStatus.PENDING_REVIEW.value
        credential.submitted_at = now
        self.session.add(review)
        self.audit.append(
            self.session,
            principal=principal,
            action="CREDENTIAL_SUBMIT",
            object_type="CREDENTIAL",
            object_id=credential.id,
        )
        self.session.commit()
        return SubmitResult(
            credential_id=credential.id, review_id=review.id, status="PENDING_REVIEW"
        )

    @staticmethod
    def _detect_mime(content: bytes) -> str | None:
        if content.startswith(b"%PDF-"):
            return "application/pdf"
        if content.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        return None

    def upload_evidence(
        self,
        principal: Principal,
        credential_id: UUID,
        *,
        filename: str,
        content_type: str,
        content: bytes,
        file_type: str,
        description: str | None,
    ) -> EvidenceOut:
        credential = self.repo.get_credential(credential_id, principal.institution_id, for_update=True)
        if not credential:
            raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
        self._assert_scope(principal, credential)
        if credential.status not in {CredentialStatus.DRAFT.value, CredentialStatus.REJECTED.value}:
            raise conflict("CREDENTIAL_STATUS_NOT_EDITABLE", "当前状态不可上传证据")
        if len(content) > self.settings.max_evidence_bytes:
            raise AppError("FILE_TOO_LARGE", "文件超过 20MB", 413)
        if not content:
            raise AppError("FILE_TYPE_NOT_ALLOWED", "空文件不允许上传", 415)
        detected = self._detect_mime(content)
        allowed_extensions = {
            ".pdf": "application/pdf",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
        }
        expected = allowed_extensions.get(Path(filename).suffix.lower())
        if detected is None or expected != detected or content_type.lower() != detected:
            raise AppError("FILE_TYPE_NOT_ALLOWED", "文件扩展名、MIME 与内容不一致", 415)
        if file_type not in {"CERTIFICATE", "TRANSCRIPT", "OTHER"}:
            raise AppError("VALIDATION_ERROR", "fileType 不合法", 422)
        if self.repo.active_evidence_count(credential.id) >= self.settings.max_evidence_files:
            raise conflict("DUPLICATE_RESOURCE", "每条凭证最多上传 10 个证据文件")
        file_id = uuid4()
        temporary_key = f"temporary/{credential.id}/{file_id}"
        final_key = f"evidence/{credential.institution_id}/{credential.id}/{file_id}"
        digest = hashlib.sha256(content).hexdigest()
        try:
            self.storage.put_temporary(temporary_key, content, detected)
            item = EvidenceFile(
                id=file_id,
                credential_id=credential.id,
                object_key=temporary_key,
                original_file_name=Path(filename).name,
                mime_type=detected,
                file_size=len(content),
                sha256=digest,
                file_type=file_type,
                description=description,
                storage_status=EvidenceStorageStatus.TEMPORARY.value,
                uploaded_by=principal.user_id,
                created_at=utc_now(),
            )
            self.session.add(item)
            self.session.commit()
            self.storage.promote(temporary_key, final_key)
            item.object_key = final_key
            item.storage_status = EvidenceStorageStatus.ACTIVE.value
            self.session.commit()
            self.session.refresh(item)
            return self.evidence_out(item)
        except AppError:
            raise
        except Exception as exc:
            self.session.rollback()
            try:
                self.storage.delete(temporary_key)
            except Exception:
                pass
            raise AppError("STORAGE_UNAVAILABLE", "对象存储暂时不可用", 502) from exc

    def delete_evidence(
        self, principal: Principal, file_id: UUID, if_match: str
    ) -> None:
        item = self.repo.get_evidence(file_id, for_update=True)
        if not item:
            raise not_found("RESOURCE_NOT_FOUND", "证据文件不存在")
        credential = self.repo.get_credential(item.credential_id, principal.institution_id)
        if not credential:
            raise AppError("DATA_SCOPE_DENIED", "无权访问该文件", 403)
        self._assert_scope(principal, credential)
        self._assert_row_version(item.row_version, if_match)
        if credential.status not in {CredentialStatus.DRAFT.value, CredentialStatus.REJECTED.value}:
            raise conflict("CREDENTIAL_STATUS_NOT_EDITABLE", "已提交或已发布证据不可删除")
        self.storage.delete(item.object_key)
        item.storage_status = EvidenceStorageStatus.DELETED.value
        self.session.commit()

    def decide_review(
        self,
        principal: Principal,
        review_id: UUID,
        *,
        decision: ReviewDecision,
        comment: str | None,
        reason_code: str | None,
        review_row_version: str | None,
        credential_row_version: str | None,
    ) -> ReviewOut:
        review = self.repo.get_review(review_id, principal.institution_id, for_update=True)
        if not review:
            raise not_found("RESOURCE_NOT_FOUND", "审核任务不存在")
        credential = review.credential
        self._assert_scope(principal, credential)
        if review_row_version:
            self._assert_row_version(review.row_version, review_row_version)
        if credential_row_version:
            self._assert_row_version(credential.row_version, credential_row_version)
        if review.status != ReviewStatus.PENDING.value or credential.status != CredentialStatus.PENDING_REVIEW.value:
            raise conflict("INVALID_STATE_TRANSITION", "审核任务已处理或凭证状态不匹配")
        now = utc_now()
        review.status = ReviewStatus.COMPLETED.value
        review.decision = decision.value
        review.reviewer_id = principal.user_id
        review.reason_code = reason_code
        review.comment = comment
        review.decided_at = now
        if decision == ReviewDecision.APPROVE:
            active_files = self.repo.list_evidence(credential.id)
            credential.evidence_hash = combined_evidence_hash(
                [item.sha256 for item in active_files if item.storage_status == "ACTIVE"]
            )
            if not credential.nonce_ciphertext:
                credential.nonce_ciphertext = create_encrypted_nonce(self.settings.app_secret)
            credential.canonical_hash = credential_canonical_hash(
                credential_id=credential.id,
                institution_id=credential.institution_id,
                student_id=credential.student_id,
                subject_salt=self.settings.app_secret,
                category_code=credential.category.code,
                template_version=credential.template.version,
                claims=credential.claims_json,
                evidence_hash=credential.evidence_hash,
                version=credential.version,
                nonce_hex=decrypt_nonce(self.settings.app_secret, credential.nonce_ciphertext),
            )
            credential.status = CredentialStatus.APPROVED.value
            credential.reviewed_by = principal.user_id
            credential.reviewed_at = now
            review.credential_snapshot_hash = credential.canonical_hash
        else:
            if not comment or len(comment) < 5:
                raise AppError("VALIDATION_ERROR", "驳回或退回意见至少 5 个字符", 422)
            credential.status = CredentialStatus.REJECTED.value
        self.audit.append(
            self.session,
            principal=principal,
            action=f"REVIEW_{decision.value}",
            object_type="REVIEW",
            object_id=review.id,
            after_hash=credential.canonical_hash,
        )
        self.session.commit()
        self.session.refresh(review)
        return self.review_out(review)

    def revoke(
        self, principal: Principal, credential_id: UUID, payload: RevocationCreate
    ) -> RevocationOut:
        credential = self.repo.get_credential(credential_id, principal.institution_id, for_update=True)
        if not credential:
            raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
        self._assert_scope(principal, credential)
        if credential.status != CredentialStatus.ANCHORED.value:
            raise conflict("CREDENTIAL_NOT_ANCHORED", "仅已发布凭证可撤销")
        now = utc_now()
        credential.status = CredentialStatus.REVOKED.value
        record = RevocationRecord(
            credential_id=credential.id,
            action_type=RevocationAction.REVOKE.value,
            reason_code=payload.reason_code,
            public_message=payload.public_message,
            internal_reason=payload.internal_reason,
            operator_id=principal.user_id,
            created_at=now,
        )
        self.session.add(record)
        self.audit.append(
            self.session,
            principal=principal,
            action="CREDENTIAL_REVOKE",
            object_type="CREDENTIAL",
            object_id=credential.id,
        )
        self.session.commit()
        self.cache.invalidate_credential(credential.id)
        return RevocationOut.model_validate(record)

    def _create_corrected_credential(
        self,
        principal: Principal,
        original: Credential,
        *,
        title: str,
        claims: dict[str, Any],
        correction_request_id: UUID | None,
    ) -> Credential:
        self._validate_claims(original.template, claims)
        version = original.version + 1
        issued_at = self._issued_at(claims)
        now = utc_now()
        replacement = Credential(
            credential_no=f"CRD-{now:%Y%m%d}-{uuid4().hex[:12].upper()}",
            institution_id=original.institution_id,
            student_id=original.student_id,
            college_id=original.college_id,
            category_id=original.category_id,
            template_id=original.template_id,
            title=title,
            claims_json=claims,
            source_reference=original.source_reference,
            business_key_hash=business_key_hash(
                institution_id=original.institution_id,
                student_id=original.student_id,
                category_id=original.category_id,
                template_id=original.template_id,
                source_reference=original.source_reference,
                issued_at=issued_at,
                previous_credential_id=original.id,
                version=version,
            ),
            nonce_ciphertext=create_encrypted_nonce(self.settings.app_secret),
            version=version,
            previous_credential_id=original.id,
            correction_request_id=correction_request_id,
            status=CredentialStatus.DRAFT.value,
            issued_at=issued_at,
            created_by=principal.user_id,
        )
        self.session.add(replacement)
        return replacement

    def create_correction(
        self, principal: Principal, credential_id: UUID, payload: CorrectionCreate
    ) -> CredentialDetail:
        original = self.repo.get_credential(credential_id, principal.institution_id, for_update=True)
        if not original:
            raise not_found("CREDENTIAL_NOT_FOUND", "凭证不存在")
        self._assert_scope(principal, original)
        if original.status != CredentialStatus.ANCHORED.value:
            raise conflict("CREDENTIAL_NOT_ANCHORED", "仅已发布凭证可创建更正版本")
        replacement = self._create_corrected_credential(
            principal,
            original,
            title=payload.corrected_title,
            claims=payload.corrected_claims,
            correction_request_id=None,
        )
        self.audit.append(
            self.session,
            principal=principal,
            action="CREDENTIAL_CORRECTION_CREATE",
            object_type="CREDENTIAL",
            object_id=original.id,
            details={"reason": payload.reason},
        )
        self.session.commit()
        self.session.refresh(replacement)
        return self.credential_detail(replacement)

    def request_correction(
        self,
        principal: Principal,
        credential_id: UUID,
        student_id: UUID,
        payload: StudentCorrectionCreate,
    ) -> CorrectionRequestOut:
        original = self.repo.get_credential(credential_id, principal.institution_id)
        if not original or original.student_id != student_id:
            raise not_found("CREDENTIAL_NOT_FOUND", "本人凭证不存在")
        if self.repo.pending_correction_exists(student_id, credential_id):
            raise conflict("DUPLICATE_RESOURCE", "该凭证已有待处理更正申请")
        item = CorrectionRequest(
            credential_id=credential_id,
            student_id=student_id,
            reason=payload.reason,
            evidence_object_key=payload.evidence_object_key,
            status=CorrectionRequestStatus.PENDING.value,
            created_at=utc_now(),
        )
        self.session.add(item)
        self.session.commit()
        self.session.refresh(item)
        return self.correction_out(item)

    def approve_correction(
        self,
        principal: Principal,
        request_id: UUID,
        payload: CorrectionDecisionRequest,
        if_match: str,
    ) -> CorrectionRequestOut:
        item = self.repo.get_correction(request_id, principal.institution_id, for_update=True)
        if not item:
            raise not_found("RESOURCE_NOT_FOUND", "更正申请不存在")
        self._assert_row_version(item.row_version, if_match)
        if item.status != CorrectionRequestStatus.PENDING.value:
            raise conflict("INVALID_STATE_TRANSITION", "更正申请已处理")
        original = self.repo.get_credential(item.credential_id, principal.institution_id, for_update=True)
        assert original is not None
        replacement = self._create_corrected_credential(
            principal,
            original,
            title=payload.corrected_title or original.title,
            claims=payload.corrected_claims or original.claims_json,
            correction_request_id=item.id,
        )
        self.session.flush()
        item.status = CorrectionRequestStatus.APPROVED.value
        item.reviewer_id = principal.user_id
        item.review_comment = payload.review_comment
        item.replacement_credential_id = replacement.id
        item.reviewed_at = utc_now()
        self.session.commit()
        self.session.refresh(item)
        return self.correction_out(item)

    def reject_correction(
        self,
        principal: Principal,
        request_id: UUID,
        payload: CorrectionRejectRequest,
        if_match: str,
    ) -> CorrectionRequestOut:
        item = self.repo.get_correction(request_id, principal.institution_id, for_update=True)
        if not item:
            raise not_found("RESOURCE_NOT_FOUND", "更正申请不存在")
        self._assert_row_version(item.row_version, if_match)
        if item.status != CorrectionRequestStatus.PENDING.value:
            raise conflict("INVALID_STATE_TRANSITION", "更正申请已处理")
        item.status = CorrectionRequestStatus.REJECTED.value
        item.reviewer_id = principal.user_id
        item.review_comment = payload.review_comment
        item.reviewed_at = utc_now()
        self.session.commit()
        self.session.refresh(item)
        return self.correction_out(item)

    def get_verifiable_credential(self, credential_id: UUID) -> VerifiableCredentialDTO:
        credential = self.session.get(Credential, credential_id)
        if not credential or not credential.canonical_hash:
            raise not_found("CREDENTIAL_NOT_FOUND", "可验证凭证不存在")
        return VerifiableCredentialDTO(
            credential_id=credential.id,
            institution_id=credential.institution_id,
            student_id=credential.student_id,
            category_code=credential.category.code,
            template_version=credential.template.version,
            title=credential.title,
            claims=dict(credential.claims_json),
            canonical_hash=credential.canonical_hash,
            evidence_hash=credential.evidence_hash,
            status=credential.status,
            version=credential.version,
        )

    def mark_anchored(
        self, credential_ids: list[UUID], *, published_at: Any
    ) -> None:
        credentials = list(
            self.session.query(Credential)
            .filter(Credential.id.in_(credential_ids))
            .with_for_update()
        )
        if len(credentials) != len(set(credential_ids)):
            raise not_found("CREDENTIAL_NOT_FOUND", "待发布凭证不完整")
        for credential in credentials:
            if credential.status != CredentialStatus.APPROVED.value:
                raise conflict("CREDENTIAL_NOT_APPROVED", "仅审核通过凭证可发布")
            credential.status = CredentialStatus.ANCHORED.value
            credential.published_at = published_at

