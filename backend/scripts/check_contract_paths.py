"""Fail when a Backend-B method/path from interface V1.0 is missing."""

from app.main import app


EXPECTED = {
    ("GET", "/api/v1/credential-categories"),
    ("GET", "/api/v1/credential-templates"),
    ("POST", "/api/v1/credential-templates"),
    ("GET", "/api/v1/credential-templates/{template_id}"),
    ("PATCH", "/api/v1/credential-templates/{template_id}"),
    ("POST", "/api/v1/credential-templates/{template_id}/enable"),
    ("POST", "/api/v1/credential-templates/{template_id}/disable"),
    ("GET", "/api/v1/credentials"),
    ("POST", "/api/v1/credentials"),
    ("GET", "/api/v1/credentials/{credential_id}"),
    ("PATCH", "/api/v1/credentials/{credential_id}"),
    ("POST", "/api/v1/credentials/{credential_id}/submit"),
    ("POST", "/api/v1/credential-imports"),
    ("GET", "/api/v1/credential-imports/{task_id}"),
    ("GET", "/api/v1/credential-imports/template"),
    ("POST", "/api/v1/credentials/{credential_id}/evidence-files"),
    ("GET", "/api/v1/credentials/{credential_id}/evidence-files"),
    ("GET", "/api/v1/evidence-files/{file_id}/download-url"),
    ("DELETE", "/api/v1/evidence-files/{file_id}"),
    ("GET", "/api/v1/reviews"),
    ("GET", "/api/v1/reviews/{review_id}"),
    ("POST", "/api/v1/reviews/{review_id}/approve"),
    ("POST", "/api/v1/reviews/{review_id}/reject"),
    ("POST", "/api/v1/reviews/{review_id}/return"),
    ("POST", "/api/v1/reviews/batch-approve"),
    ("POST", "/api/v1/credentials/{credential_id}/revocations"),
    ("POST", "/api/v1/credentials/{credential_id}/corrections"),
    ("GET", "/api/v1/revocations"),
    ("GET", "/api/v1/correction-requests"),
    ("POST", "/api/v1/correction-requests/{request_id}/approve"),
    ("POST", "/api/v1/correction-requests/{request_id}/reject"),
    ("POST", "/api/v1/me/credentials/{credential_id}/correction-requests"),
}


def main() -> None:
    actual = {
        (method, path)
        for path, item in app.openapi()["paths"].items()
        for method in (name.upper() for name in item)
    }
    missing = EXPECTED - actual
    if missing:
        raise SystemExit(f"missing contract operations: {sorted(missing)}")
    print(f"contract paths ready: {len(EXPECTED)}/32")


if __name__ == "__main__":
    main()
