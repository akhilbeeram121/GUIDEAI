"""R4 Admin Dashboard, User Management, Mentor Invitations, Mentor Management & Rate Limit tests."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.mentor_invitations import InvitationAcceptThrottle
from apps.accounts.models import AuditLog, MentorInvitation, MentorWorkspaceAccess, User, UserSecurityProfile
from apps.accounts.role_service import ROLE_ADMIN, ROLE_ENTREPRENEUR, ROLE_MENTOR, assign_role, get_user_roles
from apps.businesses.models import Workspace
from apps.common.throttles import UserScopedThrottle
from tests.conftest import data


@pytest.fixture
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _authed(email: str, role: str, password: str = "StrongPass#2026", **extra) -> tuple[User, APIClient]:
    user = User.objects.create_user(email=email, password=password, full_name=extra.pop("full_name", email.split("@")[0]), **extra)
    assign_role(user, role)
    c = APIClient()
    c.force_authenticate(user=user)
    return user, c


@pytest.mark.django_db
def test_admin_dashboard_access_zero_data_and_trends():
    # Unauthenticated -> 401
    anon = APIClient()
    assert anon.get("/api/admin/dashboard/summary/").status_code == 401

    # Entrepreneur & Mentor -> 403
    _, ent_c = _authed("ent_dash@example.com", ROLE_ENTREPRENEUR)
    _, men_c = _authed("men_dash@example.com", ROLE_MENTOR)
    assert ent_c.get("/api/admin/dashboard/summary/").status_code == 403
    assert men_c.get("/api/admin/dashboard/summary/").status_code == 403
    assert ent_c.get("/api/admin/dashboard/trends/?period=30d").status_code == 403

    # Admin accesses summary (zero businesses/analyses -> zeros, never nulls)
    _, admin_c = _authed("admin_dash@example.com", ROLE_ADMIN)
    summary = data(admin_c.get("/api/admin/dashboard/summary/"))
    assert summary["users"]["total"] == 3
    assert summary["users"]["entrepreneurs"] == 1
    assert summary["users"]["mentors"] == 1
    assert summary["users"]["admins"] == 1
    assert summary["users"]["active"] == 3
    assert summary["users"]["inactive"] == 0
    assert summary["businesses"]["total"] == 0
    assert summary["analyses"]["total"] == 0
    assert summary["role_distribution"] == [
        {"role": "entrepreneur", "count": 1},
        {"role": "mentor", "count": 1},
        {"role": "admin", "count": 1},
    ]

    # Trends period validation
    for p in ("7d", "30d", "90d"):
        tr = data(admin_c.get(f"/api/admin/dashboard/trends/?period={p}"))
        assert tr["period"] == p
        assert len(tr["user_growth"]) == int(p[:-1])
    assert admin_c.get("/api/admin/dashboard/trends/?period=365d").status_code == 400


@pytest.mark.django_db
def test_user_statistics_no_double_counting_and_user_management():
    admin_u, admin_c = _authed("admin_um@example.com", ROLE_ADMIN)
    ent_u, ent_c = _authed("ent_um@example.com", ROLE_ENTREPRENEUR, full_name="Alice Entrepreneur")
    inact_u, _ = _authed("inact_um@example.com", ROLE_ENTREPRENEUR, is_active=False, full_name="Bob Inactive")

    # Multi-role user (entrepreneur + mentor) must not be double-counted in summary
    assign_role(ent_u, ROLE_MENTOR)
    summary = data(admin_c.get("/api/admin/dashboard/summary/"))
    assert summary["users"]["total"] == 3
    assert summary["users"]["entrepreneurs"] + summary["users"]["mentors"] + summary["users"]["admins"] == 3

    # Search and filter
    listed = data(admin_c.get("/api/admin/users/?q=Alice&role=mentor&status=active"))
    assert listed["pagination"]["total"] == 1
    assert listed["results"][0]["email"] == "ent_um@example.com"
    assert "password" not in str(listed)

    # Non-admin cannot change status or roles
    assert ent_c.patch(f"/api/admin/users/{inact_u.id}/status/", {"is_active": True}, format="json").status_code == 403
    assert ent_c.post(f"/api/admin/users/{inact_u.id}/roles/", {"action": "assign", "role": "mentor"}, format="json").status_code == 403

    # Activate / deactivate user
    assert data(admin_c.patch(f"/api/admin/users/{inact_u.id}/status/", {"is_active": True}, format="json"))["is_active"] is True
    assert AuditLog.objects.filter(action="account.activated", target_id=str(inact_u.id)).exists()

    # Last active admin cannot be deactivated & admin cannot remove own admin role
    assert admin_c.patch(f"/api/admin/users/{admin_u.id}/status/", {"is_active": False}, format="json").status_code == 400
    assert admin_c.delete(f"/api/admin/users/{admin_u.id}/roles/admin/").status_code == 400


@pytest.mark.django_db
def test_mentor_invitation_lifecycle_and_security(settings):
    settings.DEBUG = True
    _, ent_c = _authed("ent_inv@example.com", ROLE_ENTREPRENEUR)
    _, admin_c = _authed("admin_inv@example.com", ROLE_ADMIN)

    # Non-admin cannot invite
    assert ent_c.post("/api/admin/mentors/invite/", {"email": "m_new@example.com"}, format="json").status_code == 403

    # Incompatible existing email rejected
    assert admin_c.post("/api/admin/mentors/invite/", {"email": "ent_inv@example.com"}, format="json").status_code == 400

    # Admin creates invitation -> token stored hashed, raw token only in DEBUG setup URL, absent from audit
    res = data(admin_c.post("/api/admin/mentors/invite/", {"email": "m_new@example.com", "first_name": "Maya", "last_name": "Mentor"}, format="json"))
    setup_url = res["development_setup_url"]
    raw_token = setup_url.split("token=")[1]
    inv = MentorInvitation.objects.get(id=res["id"])
    assert inv.token_hash != raw_token
    assert len(inv.token_hash) == 64
    audit = AuditLog.objects.filter(action="mentor.invitation_created", target_id=str(inv.id)).first()
    assert audit is not None
    assert raw_token not in str(audit.metadata)

    # Accept invitation -> creates user with hashed password & mentor role; single-use token cannot be reused
    anon = APIClient()
    acc = anon.post(
        "/api/mentor-invitations/accept/",
        {"token": raw_token, "password": "MentorPass#2026", "password_confirmation": "MentorPass#2026"},
        format="json",
    )
    assert acc.status_code == 201
    mentor_u = User.objects.get(email="m_new@example.com")
    assert mentor_u.password != "MentorPass#2026" and mentor_u.check_password("MentorPass#2026")
    assert ROLE_MENTOR in get_user_roles(mentor_u)
    assert AuditLog.objects.filter(action="mentor.invitation_accepted", actor=mentor_u).exists()

    # Reuse rejected
    reuse = anon.post(
        "/api/mentor-invitations/accept/",
        {"token": raw_token, "password": "MentorPass#2026", "password_confirmation": "MentorPass#2026"},
        format="json",
    )
    assert reuse.status_code == 400

    # Revoked invitation rejected
    res2 = data(admin_c.post("/api/admin/mentors/invite/", {"email": "m_revoked@example.com"}, format="json"))
    tok2 = res2["development_setup_url"].split("token=")[1]
    assert admin_c.post(f"/api/admin/mentors/invitations/{res2['id']}/revoke/").status_code == 200
    assert anon.post("/api/mentor-invitations/accept/", {"token": tok2, "password": "MentorPass#2026", "password_confirmation": "MentorPass#2026"}, format="json").status_code == 400

    # Expired invitation rejected
    res3 = data(admin_c.post("/api/admin/mentors/invite/", {"email": "m_exp@example.com"}, format="json"))
    tok3 = res3["development_setup_url"].split("token=")[1]
    MentorInvitation.objects.filter(id=res3["id"]).update(expires_at=timezone.now() - timedelta(hours=1))
    assert anon.post("/api/mentor-invitations/accept/", {"token": tok3, "password": "MentorPass#2026", "password_confirmation": "MentorPass#2026"}, format="json").status_code == 400


@pytest.mark.django_db
def test_direct_mentor_creation_details_deactivation_and_assignments():
    _, admin_c = _authed("admin_mm@example.com", ROLE_ADMIN)
    ent_u, ent_c = _authed("ent_mm@example.com", ROLE_ENTREPRENEUR)
    ws = Workspace.objects.create(owner=ent_u, name="Secret Bakery Plan")

    # Direct mentor creation sets must_change_password=True and does not log password
    created = admin_c.post(
        "/api/admin/mentors/create/",
        {"email": "direct_m@example.com", "first_name": "Direct", "last_name": "Mentor", "temporary_password": "TempPass#2026"},
        format="json",
    )
    assert created.status_code == 201
    mentor_u = User.objects.get(email="direct_m@example.com")
    assert UserSecurityProfile.objects.get(user=mentor_u).must_change_password is True
    assert AuditLog.objects.filter(action="mentor.account_created", target_id=str(mentor_u.id)).exists()

    # Admin assigns mentor with reason -> audited
    assign_res = admin_c.post(
        "/api/admin/mentors/assignments/",
        {"workspace_id": str(ws.id), "mentor_id": str(mentor_u.id), "reason": "Onboarding cohort assignment"},
        format="json",
    )
    assert assign_res.status_code == 201
    access_id = data(assign_res)["access_id"]
    assert AuditLog.objects.filter(action="mentor.assignment_created", workspace=ws).exists()

    # Mentor details return safe workspace summary only (no financial/report/conversation data)
    detail = data(admin_c.get(f"/api/admin/mentors/{mentor_u.id}/"))
    assert detail["active_assignment_count"] == 1
    assert detail["assignments"][0]["business_name"] == "Secret Bakery Plan"
    assert "sections" not in str(detail) and "financial_records" not in str(detail)

    # Admin revokes assignment -> stops access immediately and is audited
    assert admin_c.post(f"/api/admin/mentors/assignments/{access_id}/revoke/").status_code == 200
    assert MentorWorkspaceAccess.objects.get(id=access_id).status == MentorWorkspaceAccess.Status.REVOKED
    assert AuditLog.objects.filter(action="mentor.assignment_revoked", workspace=ws).exists()

    # Deactivated mentor cannot log in
    assert admin_c.patch(f"/api/admin/users/{mentor_u.id}/status/", {"is_active": False}, format="json").status_code == 200
    login_attempt = APIClient().post("/api/auth/login/", {"email": "direct_m@example.com", "password": "TempPass#2026"}, format="json")
    assert login_attempt.status_code in (401, 403)


@pytest.mark.django_db
def test_admin_rate_limits_return_429(clear_throttle_cache, monkeypatch):
    rates = {
        **UserScopedThrottle.THROTTLE_RATES,
        "admin_dashboard": "2/min",
        "admin_invitations": "2/min",
        "admin_audit": "2/min",
        "invitation_accept": "2/min",
    }
    monkeypatch.setattr(UserScopedThrottle, "THROTTLE_RATES", rates)
    monkeypatch.setattr(InvitationAcceptThrottle, "THROTTLE_RATES", rates)

    _, admin_c = _authed("admin_rl2@example.com", ROLE_ADMIN)
    for _ in range(2):
        assert admin_c.get("/api/admin/dashboard/summary/").status_code == 200
    assert admin_c.get("/api/admin/dashboard/summary/").status_code == 429

    for i in range(2):
        assert admin_c.post("/api/admin/mentors/invite/", {"email": f"rl{i}@example.com"}, format="json").status_code == 201
    assert admin_c.post("/api/admin/mentors/invite/", {"email": "rl3@example.com"}, format="json").status_code == 429

    for _ in range(2):
        assert admin_c.get("/api/admin/audit-logs/").status_code == 200
    assert admin_c.get("/api/admin/audit-logs/").status_code == 429
