"""Authentication, CSRF, 401 behaviour and the response envelope (PRD §18.1, §18.3, §21)."""

from rest_framework.test import APIClient

from tests.conftest import data


def test_register_login_logout_me_flow(db):
    api = APIClient()
    response = api.post("/api/auth/register/", {"email": "New@Example.com", "password": "Good-pass-2026!", "full_name": "New Owner"}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "success" and body["request_id"] and body["errors"] == []
    assert body["data"]["email"] == "new@example.com"
    assert data(api.get("/api/auth/me/"))["full_name"] == "New Owner"
    assert api.post("/api/auth/logout/").status_code == 200
    assert api.get("/api/auth/me/").status_code == 401
    assert api.post("/api/auth/login/", {"email": "new@example.com", "password": "wrong-password"}, format="json").status_code == 401
    assert api.post("/api/auth/login/", {"email": "new@example.com", "password": "Good-pass-2026!"}, format="json").status_code == 200
    assert api.get("/api/auth/me/").status_code == 200


def test_registration_validation(db):
    api = APIClient()
    weak = api.post("/api/auth/register/", {"email": "a@b.com", "password": "12345678"}, format="json")
    assert weak.status_code == 400
    assert weak.json()["status"] == "error"
    bad_email = api.post("/api/auth/register/", {"email": "not-an-email", "password": "Good-pass-2026!"}, format="json")
    assert bad_email.status_code == 400
    api.post("/api/auth/register/", {"email": "dup@example.com", "password": "Good-pass-2026!"}, format="json")
    dup = APIClient().post("/api/auth/register/", {"email": "dup@example.com", "password": "Good-pass-2026!"}, format="json")
    assert dup.status_code == 400 and "already exists" in dup.json()["errors"][0]["message"]


def test_unauthenticated_requests_get_401(db):
    api = APIClient()
    for path in ("/api/businesses/", "/api/system/status/", "/api/notifications/", "/api/requirements-library/"):
        response = api.get(path)
        assert response.status_code == 401, path
        assert response.json()["status"] == "error"


def test_csrf_enforced_for_session_requests(user):
    api = APIClient(enforce_csrf_checks=True)
    api.force_login(user)
    blocked = api.post("/api/businesses/", {"name": "No token"}, format="json")
    assert blocked.status_code == 403
    token = data(api.get("/api/auth/csrf/"))["csrf_token"]
    allowed = api.post("/api/businesses/", {"name": "With token"}, format="json", HTTP_X_CSRFTOKEN=token)
    assert allowed.status_code == 201


def test_login_requires_csrf_token(user):
    api = APIClient(enforce_csrf_checks=True)
    response = api.post("/api/auth/login/", {"email": user.email, "password": "Str0ng!pass-123"}, format="json")
    assert response.status_code == 403
    token = data(api.get("/api/auth/csrf/"))["csrf_token"]
    response = api.post("/api/auth/login/", {"email": user.email, "password": "Str0ng!pass-123"}, format="json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200


def test_request_id_header_round_trip(client):
    response = client.get("/api/health/", HTTP_X_REQUEST_ID="test-request-0001")
    assert response["X-Request-ID"] == "test-request-0001"
    assert response.json()["request_id"] == "test-request-0001"


def test_password_change(client):
    response = client.post("/api/auth/password/", {"current_password": "Str0ng!pass-123", "new_password": "An0ther-strong-pass"}, format="json")
    assert response.status_code == 200
    assert client.get("/api/auth/me/").status_code == 200  # session kept
    wrong = client.post("/api/auth/password/", {"current_password": "nope", "new_password": "An0ther-strong-pass2"}, format="json")
    assert wrong.status_code == 400
