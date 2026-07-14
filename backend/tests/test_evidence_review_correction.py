from __future__ import annotations

from uuid import UUID, uuid4

from app.core.time import utc_now
from app.models.backend_b import Credential
from tests.helpers import create_credential, submit_credential, upload_evidence


def test_disguised_file_is_rejected(client, template_id):
    credential = create_credential(client, template_id)
    response = client.post(
        f"/api/v1/credentials/{credential['id']}/evidence-files",
        files={"file": ("proof.pdf", b"MZ executable", "application/pdf")},
        data={"fileType": "CERTIFICATE"},
    )
    assert response.status_code == 415
    assert response.json()["code"] == "FILE_TYPE_NOT_ALLOWED"


def test_reject_then_edit_and_resubmit(client, template_id):
    credential = create_credential(client, template_id)
    upload_evidence(client, credential["id"])
    submitted = submit_credential(client, credential["id"])
    rejected = client.post(
        f"/api/v1/reviews/{submitted['reviewId']}/reject",
        json={"reasonCode": "EVIDENCE_INSUFFICIENT", "comment": "证明材料缺少公章"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["credential"]["status"] == "REJECTED"
    current = client.get(f"/api/v1/credentials/{credential['id']}")
    updated = client.patch(
        f"/api/v1/credentials/{credential['id']}",
        headers={"If-Match": current.headers["ETag"]},
        json={"title": "补充材料后的凭证"},
    )
    assert updated.status_code == 200
    assert submit_credential(client, credential["id"])["status"] == "PENDING_REVIEW"


def _mark_anchored(session_factory, credential_id: str, digest: str) -> None:
    with session_factory() as session:
        item = session.get(Credential, UUID(credential_id))
        assert item is not None
        item.status = "ANCHORED"
        item.canonical_hash = digest
        item.published_at = utc_now()
        session.commit()


def test_revoke_and_create_correction_rules(client, template_id, session_factory):
    credential = create_credential(client, template_id)
    before_anchor = client.post(
        f"/api/v1/credentials/{credential['id']}/revocations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"reasonCode": "INFORMATION_ERROR", "publicMessage": "信息错误"},
    )
    assert before_anchor.status_code == 409
    assert before_anchor.json()["code"] == "CREDENTIAL_NOT_ANCHORED"

    _mark_anchored(session_factory, credential["id"], "a" * 64)
    correction = client.post(
        f"/api/v1/credentials/{credential['id']}/corrections",
        json={
            "reason": "奖项等级更正",
            "correctedTitle": "数学建模竞赛省级一等奖",
            "correctedClaims": {
                "competitionName": "大学生数学建模竞赛",
                "awardLevel": "省级一等奖",
                "issuedAt": "2026-06-20",
            },
        },
    )
    assert correction.status_code == 201, correction.text
    replacement = correction.json()["data"]
    assert replacement["version"] == 2
    assert replacement["previousCredentialId"] == credential["id"]
    original = client.get(f"/api/v1/credentials/{credential['id']}").json()["data"]
    assert original["status"] == "ANCHORED"

    revoked = client.post(
        f"/api/v1/credentials/{credential['id']}/revocations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"reasonCode": "INFORMATION_ERROR", "publicMessage": "该凭证因信息错误已撤销", "internalReason": "测试撤销"},
    )
    assert revoked.status_code == 201
    assert client.get(f"/api/v1/credentials/{credential['id']}").json()["data"]["status"] == "REVOKED"


def test_required_idempotency_and_conflict(client, template_id, session_factory):
    credential = create_credential(client, template_id)
    _mark_anchored(session_factory, credential["id"], "b" * 64)
    payload = {"reasonCode": "OTHER", "publicMessage": "测试撤销"}
    missing = client.post(f"/api/v1/credentials/{credential['id']}/revocations", json=payload)
    assert missing.status_code == 422
    key = str(uuid4())
    first = client.post(f"/api/v1/credentials/{credential['id']}/revocations", headers={"Idempotency-Key": key}, json=payload)
    assert first.status_code == 201
    conflict = client.post(f"/api/v1/credentials/{credential['id']}/revocations", headers={"Idempotency-Key": key}, json={"reasonCode": "OTHER", "publicMessage": "不同请求"})
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_KEY_CONFLICT"

