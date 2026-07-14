"""Backend-B seven-table baseline aligned to database V1.1.

Revision ID: 20260714_0001
Revises: None
"""

from __future__ import annotations

from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import mssql


revision = "20260714_0001"
down_revision = None
branch_labels = ("backend_b",)
depends_on = None


TABLES = (
    "credential_categories",
    "credential_templates",
    "credentials",
    "evidence_files",
    "review_records",
    "correction_requests",
    "revocation_records",
)


def uuid_col(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, mssql.UNIQUEIDENTIFIER(), nullable=nullable)


def timestamps(include_updated: bool = True) -> list[sa.Column]:
    columns = [
        sa.Column(
            "created_at",
            mssql.DATETIME2(precision=3),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()"),
        )
    ]
    if include_updated:
        columns.append(
            sa.Column(
                "updated_at",
                mssql.DATETIME2(precision=3),
                nullable=False,
                server_default=sa.text("SYSUTCDATETIME()"),
            )
        )
    return columns


def row_version() -> sa.Column:
    return sa.Column("row_version", mssql.ROWVERSION(), nullable=False)


def upgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    existing = {name for name in TABLES if inspector.has_table(name)}
    if existing:
        if existing != set(TABLES):
            missing = sorted(set(TABLES) - existing)
            raise RuntimeError(f"Partial Backend-B schema detected; missing tables: {missing}")
        # The supplied TrustCV database already contains the approved 26-table
        # baseline. Alembic records this revision without rebuilding data.
        return

    op.create_table(
        "credential_categories",
        uuid_col("id"),
        uuid_col("institution_id", nullable=True),
        sa.Column("code", mssql.VARCHAR(32), nullable=False),
        sa.Column("name", mssql.NVARCHAR(50), nullable=False),
        sa.Column("description", mssql.NVARCHAR(255), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", mssql.VARCHAR(32), nullable=False, server_default="ACTIVE"),
        *timestamps(),
        row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_credential_categories"),
        sa.CheckConstraint("sort_order >= 0", name="ck_credential_categories_sort_order"),
        sa.CheckConstraint("status IN ('ACTIVE','DISABLED')", name="ck_credential_categories_status"),
    )
    op.create_index(
        "uq_credential_categories_system_code",
        "credential_categories",
        ["code"],
        unique=True,
        mssql_where=sa.text("institution_id IS NULL"),
    )
    op.create_index(
        "uq_credential_categories_institution_code",
        "credential_categories",
        ["institution_id", "code"],
        unique=True,
        mssql_where=sa.text("institution_id IS NOT NULL"),
    )

    op.create_table(
        "credential_templates",
        uuid_col("id"),
        uuid_col("institution_id"),
        uuid_col("category_id"),
        sa.Column("code", mssql.NVARCHAR(50), nullable=False),
        sa.Column("name", mssql.NVARCHAR(100), nullable=False),
        sa.Column("version", mssql.NVARCHAR(20), nullable=False),
        sa.Column("schema_json", mssql.NVARCHAR(None), nullable=False),
        sa.Column("disclosure_policy_json", mssql.NVARCHAR(None), nullable=True),
        sa.Column("status", mssql.VARCHAR(32), nullable=False, server_default="DRAFT"),
        sa.Column("effective_at", mssql.DATETIME2(precision=3), nullable=True),
        uuid_col("created_by"),
        *timestamps(),
        row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_credential_templates"),
        sa.ForeignKeyConstraint(
            ["category_id"], ["credential_categories.id"], name="fk_credential_templates_category_id_credential_categories"
        ),
        sa.UniqueConstraint(
            "institution_id", "code", "version", name="uq_credential_templates_institution_code_version"
        ),
        sa.CheckConstraint("ISJSON(schema_json)=1", name="ck_credential_templates_schema_json"),
        sa.CheckConstraint(
            "disclosure_policy_json IS NULL OR ISJSON(disclosure_policy_json)=1",
            name="ck_credential_templates_disclosure_policy_json",
        ),
        sa.CheckConstraint("status IN ('DRAFT','ACTIVE','DISABLED')", name="ck_credential_templates_status"),
    )

    op.create_table(
        "credentials",
        uuid_col("id"),
        sa.Column("credential_no", mssql.NVARCHAR(50), nullable=False),
        uuid_col("institution_id"), uuid_col("student_id"), uuid_col("college_id"),
        uuid_col("category_id"), uuid_col("template_id"),
        sa.Column("title", mssql.NVARCHAR(150), nullable=False),
        sa.Column("claims_json", mssql.NVARCHAR(None), nullable=False),
        sa.Column("source_reference", mssql.NVARCHAR(100), nullable=True),
        sa.Column("business_key_hash", mssql.CHAR(64), nullable=False),
        sa.Column("evidence_hash", mssql.CHAR(64), nullable=True),
        sa.Column("canonical_hash", mssql.CHAR(64), nullable=True),
        sa.Column("nonce_ciphertext", mssql.VARBINARY(None), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        uuid_col("previous_credential_id", nullable=True),
        uuid_col("correction_request_id", nullable=True),
        sa.Column("status", mssql.VARCHAR(32), nullable=False, server_default="DRAFT"),
        sa.Column("issued_at", sa.Date(), nullable=True),
        sa.Column("submitted_at", mssql.DATETIME2(precision=3), nullable=True),
        uuid_col("reviewed_by", nullable=True),
        sa.Column("reviewed_at", mssql.DATETIME2(precision=3), nullable=True),
        sa.Column("published_at", mssql.DATETIME2(precision=3), nullable=True),
        uuid_col("created_by"),
        *timestamps(), row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_credentials"),
        sa.ForeignKeyConstraint(["category_id"], ["credential_categories.id"], name="fk_credentials_category_id_credential_categories"),
        sa.ForeignKeyConstraint(["template_id"], ["credential_templates.id"], name="fk_credentials_template_id_credential_templates"),
        sa.ForeignKeyConstraint(["previous_credential_id"], ["credentials.id"], name="fk_credentials_previous_credential_id_credentials"),
        sa.UniqueConstraint("credential_no", name="uq_credentials_credential_no"),
        sa.CheckConstraint("ISJSON(claims_json)=1", name="ck_credentials_claims_json"),
        sa.CheckConstraint("version >= 1", name="ck_credentials_version"),
        sa.CheckConstraint("previous_credential_id IS NULL OR previous_credential_id <> id", name="ck_credentials_previous_not_self"),
        sa.CheckConstraint(
            "status IN ('DRAFT','PENDING_REVIEW','REJECTED','APPROVED','ANCHORED','REVOKED','REPLACED')",
            name="ck_credentials_status",
        ),
        sa.CheckConstraint(
            "status NOT IN ('APPROVED','ANCHORED','REVOKED','REPLACED') OR canonical_hash IS NOT NULL",
            name="ck_credentials_approved_hash",
        ),
    )
    op.create_index("uq_credentials_root_business_key", "credentials", ["institution_id", "business_key_hash"], unique=True, mssql_where=sa.text("previous_credential_id IS NULL"))
    op.create_index("uq_credentials_previous_version", "credentials", ["previous_credential_id", "version"], unique=True, mssql_where=sa.text("previous_credential_id IS NOT NULL"))
    for name, cols in (
        ("ix_credentials_student_status", ["student_id", "status"]),
        ("ix_credentials_institution_status_category", ["institution_id", "status", "category_id"]),
        ("ix_credentials_college_status", ["college_id", "status"]),
        ("ix_credentials_previous_credential_id", ["previous_credential_id"]),
        ("ix_credentials_correction_request_id", ["correction_request_id"]),
        ("ix_credentials_canonical_hash", ["canonical_hash"]),
        ("ix_credentials_created_at", ["created_at"]),
    ):
        op.create_index(name, "credentials", cols)

    op.create_table(
        "evidence_files",
        uuid_col("id"), uuid_col("credential_id"),
        sa.Column("object_key", mssql.NVARCHAR(255), nullable=False),
        sa.Column("original_file_name", mssql.NVARCHAR(255), nullable=False),
        sa.Column("mime_type", mssql.NVARCHAR(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", mssql.CHAR(64), nullable=False),
        sa.Column("file_type", mssql.VARCHAR(32), nullable=False),
        sa.Column("description", mssql.NVARCHAR(255), nullable=True),
        sa.Column("storage_status", mssql.VARCHAR(32), nullable=False, server_default="TEMPORARY"),
        uuid_col("uploaded_by"), *timestamps(include_updated=False), row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_files"),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], name="fk_evidence_files_credential_id_credentials"),
        sa.UniqueConstraint("object_key", name="uq_evidence_files_object_key"),
        sa.CheckConstraint("file_size > 0", name="ck_evidence_files_file_size"),
        sa.CheckConstraint("file_type IN ('CERTIFICATE','TRANSCRIPT','OTHER')", name="ck_evidence_files_file_type"),
        sa.CheckConstraint("storage_status IN ('TEMPORARY','ACTIVE','DELETED')", name="ck_evidence_files_storage_status"),
    )

    op.create_table(
        "review_records",
        uuid_col("id"), uuid_col("credential_id"),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("status", mssql.VARCHAR(32), nullable=False, server_default="PENDING"),
        sa.Column("decision", mssql.VARCHAR(32), nullable=True),
        uuid_col("submitted_by"),
        sa.Column("submitted_at", mssql.DATETIME2(precision=3), nullable=False),
        uuid_col("reviewer_id", nullable=True),
        sa.Column("reason_code", mssql.VARCHAR(64), nullable=True),
        sa.Column("comment", mssql.NVARCHAR(500), nullable=True),
        sa.Column("credential_snapshot_hash", mssql.CHAR(64), nullable=True),
        sa.Column("decided_at", mssql.DATETIME2(precision=3), nullable=True),
        *timestamps(include_updated=False), row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_review_records"),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], name="fk_review_records_credential_id_credentials"),
        sa.UniqueConstraint("credential_id", "round_no", name="uq_review_records_credential_round"),
        sa.CheckConstraint("round_no >= 1", name="ck_review_records_round_no"),
        sa.CheckConstraint("status IN ('PENDING','COMPLETED')", name="ck_review_records_status"),
        sa.CheckConstraint("decision IS NULL OR decision IN ('APPROVE','REJECT','RETURN_FOR_COMPLETION')", name="ck_review_records_decision"),
        sa.CheckConstraint("decision NOT IN ('REJECT','RETURN_FOR_COMPLETION') OR LEN(comment) >= 5", name="ck_review_records_comment_required"),
    )
    op.create_index("uq_review_records_one_pending", "review_records", ["credential_id"], unique=True, mssql_where=sa.text("status='PENDING'"))

    op.create_table(
        "correction_requests",
        uuid_col("id"), uuid_col("credential_id"), uuid_col("student_id"),
        sa.Column("reason", mssql.NVARCHAR(1000), nullable=False),
        sa.Column("evidence_object_key", mssql.NVARCHAR(255), nullable=True),
        sa.Column("status", mssql.VARCHAR(32), nullable=False, server_default="PENDING"),
        uuid_col("reviewer_id", nullable=True),
        sa.Column("review_comment", mssql.NVARCHAR(500), nullable=True),
        uuid_col("replacement_credential_id", nullable=True),
        *timestamps(include_updated=False),
        sa.Column("reviewed_at", mssql.DATETIME2(precision=3), nullable=True), row_version(),
        sa.PrimaryKeyConstraint("id", name="pk_correction_requests"),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], name="fk_correction_requests_credential_id_credentials"),
        sa.ForeignKeyConstraint(["replacement_credential_id"], ["credentials.id"], name="fk_correction_requests_replacement_credential_id_credentials"),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','CANCELLED')", name="ck_correction_requests_status"),
        sa.CheckConstraint("LEN(LTRIM(RTRIM(reason))) > 0", name="ck_correction_requests_reason"),
        sa.CheckConstraint("status <> 'APPROVED' OR replacement_credential_id IS NOT NULL", name="ck_correction_requests_approved_replacement"),
    )
    op.create_index("uq_correction_requests_one_pending", "correction_requests", ["student_id", "credential_id"], unique=True, mssql_where=sa.text("status='PENDING'"))

    op.create_table(
        "revocation_records",
        uuid_col("id"), uuid_col("credential_id"),
        sa.Column("action_type", mssql.VARCHAR(32), nullable=False),
        sa.Column("reason_code", mssql.VARCHAR(64), nullable=False),
        sa.Column("public_message", mssql.NVARCHAR(255), nullable=False),
        sa.Column("internal_reason", mssql.NVARCHAR(1000), nullable=True),
        uuid_col("operator_id"), uuid_col("approved_by", nullable=True),
        uuid_col("replacement_credential_id", nullable=True),
        *timestamps(include_updated=False),
        sa.PrimaryKeyConstraint("id", name="pk_revocation_records"),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], name="fk_revocation_records_credential_id_credentials"),
        sa.ForeignKeyConstraint(["replacement_credential_id"], ["credentials.id"], name="fk_revocation_records_replacement_credential_id_credentials"),
        sa.CheckConstraint("action_type IN ('REVOKE','REPLACE')", name="ck_revocation_records_action_type"),
        sa.CheckConstraint("action_type <> 'REPLACE' OR replacement_credential_id IS NOT NULL", name="ck_revocation_records_replacement"),
        sa.CheckConstraint("LEN(LTRIM(RTRIM(public_message))) > 0", name="ck_revocation_records_public_message"),
    )

    op.create_foreign_key(
        "fk_credentials_correction_request_id_correction_requests",
        "credentials", "correction_requests", ["correction_request_id"], ["id"]
    )

    external_fks = (
        ("credential_templates", "institution_id", "institutions", "fk_credential_templates_institution_id_institutions"),
        ("credential_templates", "created_by", "users", "fk_credential_templates_created_by_users"),
        ("credentials", "institution_id", "institutions", "fk_credentials_institution_id_institutions"),
        ("credentials", "student_id", "students", "fk_credentials_student_id_students"),
        ("credentials", "college_id", "colleges", "fk_credentials_college_id_colleges"),
        ("credentials", "created_by", "users", "fk_credentials_created_by_users"),
        ("credentials", "reviewed_by", "users", "fk_credentials_reviewed_by_users"),
        ("evidence_files", "uploaded_by", "users", "fk_evidence_files_uploaded_by_users"),
        ("review_records", "submitted_by", "users", "fk_review_records_submitted_by_users"),
        ("review_records", "reviewer_id", "users", "fk_review_records_reviewer_id_users"),
        ("correction_requests", "student_id", "students", "fk_correction_requests_student_id_students"),
        ("correction_requests", "reviewer_id", "users", "fk_correction_requests_reviewer_id_users"),
        ("revocation_records", "operator_id", "users", "fk_revocation_records_operator_id_users"),
        ("revocation_records", "approved_by", "users", "fk_revocation_records_approved_by_users"),
    )
    for source, column, target, name in external_fks:
        if inspector.has_table(target):
            op.create_foreign_key(name, source, target, [column], ["id"])

    categories = sa.table(
        "credential_categories",
        sa.column("id", mssql.UNIQUEIDENTIFIER()),
        sa.column("institution_id", mssql.UNIQUEIDENTIFIER()),
        sa.column("code", mssql.VARCHAR(32)),
        sa.column("name", mssql.NVARCHAR(50)),
        sa.column("sort_order", sa.Integer()),
        sa.column("status", mssql.VARCHAR(32)),
    )
    seeds = (
        ("a1111111-1111-4111-8111-111111111111", "COURSE", "课程成绩", 1),
        ("a2222222-2222-4222-8222-222222222222", "COMPETITION", "竞赛获奖", 2),
        ("a3333333-3333-4333-8333-333333333333", "POSITION", "学生任职", 3),
        ("a4444444-4444-4444-8444-444444444444", "RESEARCH", "科研训练", 4),
        ("a5555555-5555-4555-8555-555555555555", "TRAINING", "实训经历", 5),
    )
    op.bulk_insert(
        categories,
        [
            {"id": UUID(identifier), "institution_id": None, "code": code, "name": name, "sort_order": order, "status": "ACTIVE"}
            for identifier, code, name, order in seeds
        ],
    )


def downgrade() -> None:
    # Baseline may have been stamped onto the supplied 26-table database.
    # Destructive downgrade is deliberately disabled to protect trusted history.
    raise RuntimeError("Backend-B baseline downgrade is intentionally disabled")

