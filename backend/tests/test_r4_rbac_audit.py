"""R4: Role-Based Access Control, Mentor Collaboration, Audit Logging, Sanitization & Rate Limiting tests."""

from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.audit_service import REDACTED, audit_table_available, record_audit, sanitize_metadata
from apps.accounts.models import AuditLog, MentorWorkspaceAccess, User
from apps.accounts.role_service import ROLE_ADMIN, ROLE_ENTREPRENEUR, ROLE_MENTOR, assign_role, get_user_roles
from apps.reports.models import BusinessReport
from tests.conftest import data


@pytest.fixture
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _authed(email: str, role: str, password: str = "StrongPass#2026") -> tuple[User, APIClient]:
    user = User.objects.create_user(email=email, password=password, full_name=email.split("@")[0])
    assign_role(user, role)
    c = APIClient()
    c.force_authenticate(user=user)
    return user, c


@pytest.mark.django_db
def test_role_assignment_and_registration_rules():
    c = APIClient()
    # Public registration assigns entrepreneur only
    reg = c.post("/api/auth/register/", {"email": "newent@example.com", "password": "StrongPass#2026", "full_name": "New Ent"}, format="json")
    assert reg.status_code == 201
    user_data = data(reg)
    assert user_data["roles"] == [ROLE_ENTREPRENEUR]
    assert "password" not in user_data

    # Public registration cannot assign mentor or admin
    bad_mentor = c.post("/api/auth/register/", {"email": "m2@example.com", "password": "StrongPass#2026", "role": "mentor"}, format="json")
    assert bad_mentor.status_code == 400
    bad_admin = c.post("/api/auth/register/", {"email": "a2@example.com", "password": "StrongPass#2026", "roles": ["admin"]}, format="json")
    assert bad_admin.status_code == 400

    # Entrepreneur and mentor cannot assign roles (403)
    ent, ent_c = _authed("ent1@example.com", ROLE_ENTREPRENEUR)
    mentor, mentor_c = _authed("mentor1@example.com", ROLE_MENTOR)
    _, admin_c = _authed("admin1@example.com", ROLE_ADMIN)

    assert ent_c.post(f"/api/admin/users/{mentor.id}/roles/", {"action": "assign", "role": "admin"}, format="json").status_code == 403
    assert mentor_c.post(f"/api/admin/users/{ent.id}/roles/", {"action": "assign", "role": "admin"}, format="json").status_code == 403

    # Admin can assign approved roles, invalid role rejected, role changes audited
    ok = admin_c.post(f"/api/admin/users/{ent.id}/roles/", {"action": "assign", "role": "mentor"}, format="json")
    assert ok.status_code == 200
    assert ROLE_MENTOR in get_user_roles(ent)
    assert AuditLog.objects.filter(action="role.assigned", outcome="success", target_id=str(ent.id)).exists()

    bad = admin_c.post(f"/api/admin/users/{ent.id}/roles/", {"action": "assign", "role": "supergod"}, format="json")
    assert bad.status_code == 400

    # Only admin can create a mentor account directly via /api/admin/users/
    assert ent_c.post("/api/admin/users/", {"email": "m_by_ent@example.com", "password": "StrongPass#2026", "role": "mentor"}, format="json").status_code == 403
    assert mentor_c.post("/api/admin/users/", {"email": "m_by_m@example.com", "password": "StrongPass#2026", "role": "mentor"}, format="json").status_code == 403
    created_mentor = admin_c.post(
        "/api/admin/users/",
        {"email": "created_mentor@example.com", "password": "StrongPass#2026", "full_name": "Created Mentor", "role": "mentor"},
        format="json",
    )
    assert created_mentor.status_code == 201
    cm_data = data(created_mentor)
    assert cm_data["roles"] == [ROLE_MENTOR]
    assert "password" not in cm_data


@pytest.mark.django_db
def test_ownership_isolation_and_nested_resources():
    ent1, c1 = _authed("owner1@example.com", ROLE_ENTREPRENEUR)
    _, c2 = _authed("owner2@example.com", ROLE_ENTREPRENEUR)

    ws = data(c1.post("/api/businesses/", {"name": "Owner1 Bakery"}, format="json"))
    ws_id = ws["id"]

    # Owner can view owned workspace
    assert c1.get(f"/api/businesses/{ws_id}/").status_code == 200
    # Cross-owner private access returns 404
    assert c2.get(f"/api/businesses/{ws_id}/").status_code == 404

    # Nested financial record cannot bypass ownership
    rec = data(c1.post(f"/api/businesses/{ws_id}/financial-records/", {"kind": "sale", "amount": "1500", "occurred_on": "2026-12-10"}, format="json"))
    assert c2.get(f"/api/businesses/{ws_id}/financial-records/").status_code == 404
    assert c2.patch(f"/api/financial-records/{rec['id']}/", {"amount": "1"}, format="json").status_code == 404

    # Report download enforces ownership
    report = BusinessReport.objects.create(workspace_id=ws_id, version=1, title="Test Report", sections={})
    assert c2.get(f"/api/reports/{report.id}/pdf/").status_code == 404


@pytest.mark.django_db
def test_mentor_access_permissions_revocation_comments_and_recommendations():
    ent, ent_c = _authed("ent_m@example.com", ROLE_ENTREPRENEUR)
    mentor, mentor_c = _authed("mentor_m@example.com", ROLE_MENTOR)
    ws_shared = data(ent_c.post("/api/businesses/", {"name": "Shared Bakery"}, format="json"))["id"]
    ws_private = data(ent_c.post("/api/businesses/", {"name": "Unshared Cafe"}, format="json"))["id"]

    # Unshared workspace -> 404
    assert mentor_c.get(f"/api/businesses/{ws_private}/").status_code == 404

    # Grant mentor access with can_view_financials=False
    grant = data(
        ent_c.post(
            f"/api/businesses/{ws_shared}/mentor-access/",
            {"mentor_email": mentor.email, "can_view_financials": False},
            format="json",
        )
    )
    access_id = grant["id"]
    assert AuditLog.objects.filter(action="mentor.access_granted", workspace_id=ws_shared).exists()

    # Mentor can view shared workspace
    assert mentor_c.get(f"/api/businesses/{ws_shared}/").status_code == 200
    # Mentor cannot modify business profile -> 403
    assert mentor_c.patch(f"/api/businesses/{ws_shared}/", {"name": "Hacked"}, format="json").status_code == 403
    # Mentor cannot modify financial records -> 403 (and audited)
    assert mentor_c.post(f"/api/businesses/{ws_shared}/financial-records/", {"kind": "sale", "amount": "100", "occurred_on": "2026-12-10"}, format="json").status_code == 403
    assert AuditLog.objects.filter(action="access.denied", outcome="denied", workspace_id=ws_shared).exists()
    # Mentor with can_view_financials=False cannot view financial details -> 403
    assert mentor_c.get(f"/api/businesses/{ws_shared}/financial-records/").status_code == 403

    # Update to can_view_financials=True -> mentor can view permitted summaries
    assert ent_c.patch(f"/api/mentor-access/{access_id}/", {"can_view_financials": True}, format="json").status_code == 200
    assert mentor_c.get(f"/api/businesses/{ws_shared}/performance/").status_code == 200

    # Mentor can add comment & recommendation; mentor cannot approve own recommendation -> 403
    assert mentor_c.post(f"/api/businesses/{ws_shared}/mentor-comments/", {"target_type": "roadmap", "comment": "Focus on FSSAI first"}, format="json").status_code == 201
    rec = data(mentor_c.post(f"/api/businesses/{ws_shared}/mentor-recommendations/", {"title": "Add wholesale", "rationale": "Higher margin"}, format="json"))
    assert mentor_c.post(f"/api/mentor-recommendations/{rec['id']}/review/", {"decision": "accept"}, format="json").status_code == 403
    # Owner approves recommendation -> 200
    approved = data(ent_c.post(f"/api/mentor-recommendations/{rec['id']}/review/", {"decision": "accept"}, format="json"))
    assert approved["status"] == "accepted"

    # Revoking mentor access stops access immediately and preserves history
    assert ent_c.post(f"/api/mentor-access/{access_id}/revoke/", format="json").status_code == 200
    assert MentorWorkspaceAccess.objects.filter(id=access_id, status="revoked").exists()
    assert AuditLog.objects.filter(action="mentor.access_revoked", workspace_id=ws_shared).exists()
    assert mentor_c.get(f"/api/businesses/{ws_shared}/").status_code == 404


@pytest.mark.django_db
def test_admin_audit_api_and_sanitization():
    _, ent_c = _authed("ent_a@example.com", ROLE_ENTREPRENEUR)
    _, mentor_c = _authed("mentor_a@example.com", ROLE_MENTOR)
    admin_u, admin_c = _authed("admin_a@example.com", ROLE_ADMIN)

    # Non-admins receive 403
    assert ent_c.get("/api/admin/audit-logs/").status_code == 403
    assert mentor_c.get("/api/admin/audit-logs/").status_code == 403

    # Audit API is read-only
    assert admin_c.post("/api/admin/audit-logs/", {}, format="json").status_code == 405
    assert admin_c.delete("/api/admin/audit-logs/").status_code == 405

    # Recursive metadata sanitization
    dirty = {
        "Password": "secret123",
        "nested": {"api_key": "sk-test", "Authorization": "Bearer abc", "items": [{"token": "t1", "safe": "ok"}]},
        "cookie": "sess=xyz",
    }
    clean = sanitize_metadata(dirty)
    assert clean["Password"] == REDACTED
    assert clean["nested"]["api_key"] == REDACTED
    assert clean["nested"]["Authorization"] == REDACTED
    assert clean["nested"]["items"][0]["token"] == REDACTED
    assert clean["nested"]["items"][0]["safe"] == "ok"
    assert clean["cookie"] == REDACTED

    record_audit("test.sanitized", actor=admin_u, metadata=dirty)
    logs = data(admin_c.get("/api/admin/audit-logs/?action=test.sanitized&page=1&page_size=10"))
    assert logs["pagination"]["total"] == 1
    assert logs["results"][0]["metadata"]["Password"] == REDACTED
    assert audit_table_available() is True


@pytest.mark.django_db
def test_auth_auditing_failure_safety_and_password_security():
    user = User.objects.create_user(email="sec@example.com", password="StrongPass#2026", full_name="Sec User")
    assign_role(user, ROLE_ENTREPRENEUR)
    assert user.password != "StrongPass#2026"
    assert "$" in user.password
    assert user.check_password("StrongPass#2026") is True

    c = APIClient()
    # Failed login is audited
    bad = c.post("/api/auth/login/", {"email": "sec@example.com", "password": "WrongPassword!"}, format="json")
    assert bad.status_code in (401, 403)
    assert AuditLog.objects.filter(action="auth.login_failed", outcome="failed", actor_identifier="sec@example.com").exists()

    # Audit failure must not mask authentication response
    with patch("apps.accounts.audit_service.AuditLog.objects.create", side_effect=RuntimeError("db down")):
        bad2 = c.post("/api/auth/login/", {"email": "sec@example.com", "password": "WrongPassword!"}, format="json")
        assert bad2.status_code in (401, 403)

    # Successful login is audited and password hash is never serialized
    ok = c.post("/api/auth/login/", {"email": "sec@example.com", "password": "StrongPass#2026"}, format="json")
    assert ok.status_code == 200
    assert "password" not in str(ok.json())
    assert AuditLog.objects.filter(action="auth.login_success", outcome="success", actor=user).exists()


@pytest.mark.django_db
def test_rate_limits_return_429(clear_throttle_cache, monkeypatch):
    from apps.common.throttles import AuthLoginThrottle, UserScopedThrottle

    rates = {
        **UserScopedThrottle.THROTTLE_RATES,
        "auth_login": "2/min",
        "analysis": "2/min",
        "exports": "2/min",
        "admin_audit": "2/min",
        "audit": "2/min",
    }
    monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", rates)
    monkeypatch.setattr(UserScopedThrottle, "THROTTLE_RATES", rates)

    c = APIClient()
    for _ in range(2):
        c.post("/api/auth/login/", {"email": "nobody@example.com", "password": "WrongPassword!"}, format="json")
    throttled_login = c.post("/api/auth/login/", {"email": "nobody@example.com", "password": "WrongPassword!"}, format="json")
    assert throttled_login.status_code == 429

    _, admin_c = _authed("admin_rl@example.com", ROLE_ADMIN)
    for _ in range(2):
        assert admin_c.get("/api/admin/audit-logs/").status_code == 200
    assert admin_c.get("/api/admin/audit-logs/").status_code == 429

    ent, ent_c = _authed("ent_rl@example.com", ROLE_ENTREPRENEUR)
    ws = data(ent_c.post("/api/businesses/", {"name": "RL Bakery"}, format="json"))["id"]
    report = BusinessReport.objects.create(workspace_id=ws, version=1, title="RL Report", sections={})
    for _ in range(2):
        assert ent_c.get(f"/api/reports/{report.id}/pdf/").status_code == 200
    assert ent_c.get(f"/api/reports/{report.id}/pdf/").status_code == 429


@pytest.mark.django_db
def test_seed_demo_creates_r4_roles_and_mentor_sharing():
    call_command("seed_demo", "--force")
    ent = User.objects.get(email="entrepreneur@guidai.local")
    mentor = User.objects.get(email="mentor@guidai.local")
    admin = User.objects.get(email="admin@guidai.local")
    assert ROLE_ENTREPRENEUR in get_user_roles(ent)
    assert ROLE_MENTOR in get_user_roles(mentor)
    assert ROLE_ADMIN in get_user_roles(admin)
    assert MentorWorkspaceAccess.objects.filter(mentor=mentor, status="active").exists()
    assert AuditLog.objects.filter(action="mentor.access_granted").exists()
