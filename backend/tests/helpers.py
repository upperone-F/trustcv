from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.integrations.defaults import DEMO_STUDENT_ID


def credential_payload(template_id, *, source: str | None = None):
    return {
        "studentId": str(DEMO_STUDENT_ID),
        "templateId": str(template_id),
        "title": "大学生数学建模竞赛省级二等奖",
        "claims": {
            "competitionName": "大学生数学建模竞赛",
            "awardLevel": "省级二等奖",
            "issuedAt": "2026-06-20",
        },
        "sourceReference": source or f"SRC-{uuid4().hex[:8]}",
    }


def create_credential(client: TestClient, template_id):
    response = client.post(
        "/api/v1/credentials",
        headers={"Idempotency-Key": str(uuid4())},
        json=credential_payload(template_id),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def upload_evidence(client: TestClient, credential_id: str):
    response = client.post(
        f"/api/v1/credentials/{credential_id}/evidence-files",
        files={"file": ("proof.pdf", b"%PDF-1.4\nproof\n%%EOF", "application/pdf")},
        data={"fileType": "CERTIFICATE", "description": "获奖证明"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def submit_credential(client: TestClient, credential_id: str):
    response = client.post(
        f"/api/v1/credentials/{credential_id}/submit",
        headers={"Idempotency-Key": str(uuid4())},
        json={"comment": "材料已核对，请审核"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]

