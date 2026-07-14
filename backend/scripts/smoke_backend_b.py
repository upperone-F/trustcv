"""Exercise the documented Backend-B API chain against configured SQL Server."""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


STUDENT_ID = "33333333-3333-4333-8333-333333333333"
TEMPLATE_ID = "66666666-6666-4666-8666-666666666666"


def require_ok(response, expected: int = 200):
    body = response.json() if response.content else None
    if response.status_code != expected:
        raise RuntimeError(f"HTTP {response.status_code}: {body}")
    return body


def main() -> None:
    unique = uuid4().hex[:10]
    with TestClient(app) as client:
        require_ok(client.get("/health"))
        categories = require_ok(client.get("/api/v1/credential-categories"))["data"]
        assert len(categories) >= 5
        credential = require_ok(
            client.post(
                "/api/v1/credentials",
                headers={"Idempotency-Key": str(uuid4())},
                json={
                    "studentId": STUDENT_ID,
                    "templateId": TEMPLATE_ID,
                    "title": f"数学建模竞赛省级二等奖-{unique}",
                    "claims": {
                        "competitionName": "大学生数学建模竞赛",
                        "awardLevel": "省级二等奖",
                        "role": "队员",
                        "issuedAt": "2026-06-20",
                    },
                    "sourceReference": f"SMOKE-{unique}",
                },
            ),
            201,
        )["data"]
        credential_id = credential["id"]
        evidence = require_ok(
            client.post(
                f"/api/v1/credentials/{credential_id}/evidence-files",
                files={"file": ("certificate.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
                data={"fileType": "CERTIFICATE", "description": "冒烟测试证明"},
            ),
            201,
        )["data"]
        assert len(evidence["sha256"]) == 64
        submitted = require_ok(
            client.post(
                f"/api/v1/credentials/{credential_id}/submit",
                headers={"Idempotency-Key": str(uuid4())},
                json={"comment": "材料已核对，请审核"},
            )
        )["data"]
        review = require_ok(
            client.post(
                f"/api/v1/reviews/{submitted['reviewId']}/approve",
                headers={"Idempotency-Key": str(uuid4())},
                json={"comment": "材料完整，审核通过"},
            )
        )["data"]
        assert review["decision"] == "APPROVE"
        detail = require_ok(client.get(f"/api/v1/credentials/{credential_id}"))["data"]
        assert detail["status"] == "APPROVED" and len(detail["canonicalHash"]) == 64
    print(f"smoke passed: credentialId={credential_id} status=APPROVED")


if __name__ == "__main__":
    main()
