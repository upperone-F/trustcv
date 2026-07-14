from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select

from app.models.backend_b import Credential, ReviewRecord
from tests.helpers import create_credential, credential_payload, submit_credential, upload_evidence


def test_create_upload_submit_approve_flow(client, template_id):
    credential = create_credential(client, template_id)
    assert credential["status"] == "DRAFT"
    assert credential["canonicalHash"] is None

    evidence = upload_evidence(client, credential["id"])
    assert evidence["mimeType"] == "application/pdf"
    assert len(evidence["sha256"]) == 64

    submitted = submit_credential(client, credential["id"])
    response = client.post(
        f"/api/v1/reviews/{submitted['reviewId']}/approve",
        headers={"Idempotency-Key": str(uuid4())},
        json={"comment": "材料完整，审核通过"},
    )
    assert response.status_code == 200, response.text
    review = response.json()["data"]
    assert review["decision"] == "APPROVE"
    assert review["credential"]["status"] == "APPROVED"
    assert len(review["credential"]["canonicalHash"]) == 64

    detail = client.get(f"/api/v1/credentials/{credential['id']}").json()["data"]
    assert detail["canonicalHash"] == review["credential"]["canonicalHash"]


def test_claims_reject_unknown_field(client, template_id):
    payload = credential_payload(template_id)
    payload["claims"]["unexpected"] = "leak"
    response = client.post("/api/v1/credentials", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "CLAIMS_SCHEMA_INVALID"


def test_duplicate_business_key(client, template_id):
    payload = credential_payload(template_id, source="SAME-SOURCE")
    first = client.post("/api/v1/credentials", json=payload)
    second = client.post("/api/v1/credentials", json=payload)
    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["code"] == "CREDENTIAL_DUPLICATE"


def test_update_requires_matching_etag(client, template_id):
    credential = create_credential(client, template_id)
    response = client.patch(
        f"/api/v1/credentials/{credential['id']}",
        headers={"If-Match": '"AAAAAAAAAAA="'},
        json={"title": "被并发覆盖的标题"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "RESOURCE_VERSION_CONFLICT"

    current = client.get(f"/api/v1/credentials/{credential['id']}")
    response = client.patch(
        f"/api/v1/credentials/{credential['id']}",
        headers={"If-Match": current.headers["ETag"]},
        json={"title": "更新后的标题"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["title"] == "更新后的标题"


def test_submit_requires_evidence(client, template_id):
    credential = create_credential(client, template_id)
    response = client.post(
        f"/api/v1/credentials/{credential['id']}/submit", json={"comment": "请审核"}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"

