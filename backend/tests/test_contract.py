from app.main import app


def test_openapi_and_health_contract(client):
    response = client.get("/health")
    assert response.status_code == 200
    schema = app.openapi()
    expected = {
        "/api/v1/credential-categories",
        "/api/v1/credential-templates",
        "/api/v1/credentials",
        "/api/v1/credentials/{credential_id}",
        "/api/v1/reviews/{review_id}/approve",
        "/api/v1/credentials/{credential_id}/revocations",
        "/api/v1/credentials/{credential_id}/corrections",
    }
    assert expected <= set(schema["paths"])
    assert app.openapi_url == "/api/openapi.json"


def test_validation_error_uses_standard_envelope(client, template_id):
    response = client.post(
        "/api/v1/credentials",
        json={"studentId": "not-a-uuid", "templateId": str(template_id)},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["fieldErrors"]
    assert body["traceId"]


def test_permission_denied(client):
    response = client.get(
        "/api/v1/credential-categories",
        headers={"X-Permissions": "credential:read"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "PERMISSION_DENIED"

