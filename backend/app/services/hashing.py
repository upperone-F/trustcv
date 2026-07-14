from __future__ import annotations

import base64
import hashlib
import json
import secrets
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from cryptography.fernet import Fernet


HASH_ALGORITHM_VERSION = "sha256-jcs-lite-v1"
SCHEMA_VERSION = "trustcv-credential-v1"


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _normalize(value[key]) for key in sorted(value) if value[key] is not None}
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    if isinstance(value, datetime):
        aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return aware.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value).strip()
    return value


def canonical_json(value: Any) -> bytes:
    normalized = _normalize(value)
    return json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def hash_object(value: Any) -> str:
    return sha256_hex(canonical_json(value))


def derive_fernet(app_secret: str) -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(app_secret.encode("utf-8")).digest())
    return Fernet(key)


def create_encrypted_nonce(app_secret: str) -> bytes:
    return derive_fernet(app_secret).encrypt(secrets.token_bytes(32))


def decrypt_nonce(app_secret: str, ciphertext: bytes) -> str:
    return derive_fernet(app_secret).decrypt(ciphertext).hex()


def business_key_hash(
    *,
    institution_id: object,
    student_id: object,
    category_id: object,
    template_id: object,
    source_reference: str | None,
    issued_at: date | None,
    previous_credential_id: object | None = None,
    version: int = 1,
) -> str:
    # V1.1 root records use the documented six components. Corrected versions
    # include their lineage/version to coexist with the filtered root-only UQ.
    value: dict[str, Any] = {
        "institutionId": str(institution_id),
        "studentId": str(student_id),
        "categoryId": str(category_id),
        "templateId": str(template_id),
        "sourceReference": source_reference,
        "issuedAt": issued_at,
    }
    if previous_credential_id is not None:
        value.update(previousCredentialId=str(previous_credential_id), version=version)
    return hash_object(value)


def combined_evidence_hash(hashes: list[str]) -> str | None:
    return hash_object(sorted(hashes)) if hashes else None


def credential_canonical_hash(
    *,
    credential_id: object,
    institution_id: object,
    student_id: object,
    subject_salt: str,
    category_code: str,
    template_version: str,
    claims: dict[str, Any],
    evidence_hash: str | None,
    version: int,
    nonce_hex: str,
) -> str:
    subject_ref_hash = sha256_hex(f"{student_id}:{subject_salt}".encode("utf-8"))
    return hash_object(
        {
            "schemaVersion": SCHEMA_VERSION,
            "hashAlgorithmVersion": HASH_ALGORITHM_VERSION,
            "credentialId": str(credential_id),
            "institutionId": str(institution_id),
            "subjectRefHash": subject_ref_hash,
            "categoryCode": category_code,
            "templateVersion": template_version,
            "claims": claims,
            "evidenceHash": evidence_hash,
            "credentialVersion": version,
            "nonce": nonce_hex,
        }
    )

