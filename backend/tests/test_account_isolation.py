"""FR-019 multiple isolated businesses; account export and deletion (PRD §27.4 steps 1 & 5, §21)."""

import json

from django.contrib.sessions.models import Session
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.businesses.models import Workspace
from tests.conftest import bakery_onboarded, create_business, data, onboarding, say


def test_multiple_businesses_are_isolated(client, other_client, library):
    bakery = bakery_onboarded(client)["business"]["id"]
    salon = create_business(client, name="Glow Salon")
    conv = onboarding(client, salon["id"])["conversation"]["id"]
    say(client, conv, "We run a salon in Guntur offering haircuts and facials.")
    listing = {b["name"] for b in data(client.get("/api/businesses/"))}
    assert listing == {"Sweet Crust Bakery", "Glow Salon"}
    # Draft resumes where it stopped.
    resumed = onboarding(client, salon["id"])
    assert resumed["facts"]["activity.primary"]["value"] == "services"
    assert resumed["next_question"]["key"] == "group:stage_goal"
    # Facts never leak across businesses.
    assert "location.city" in data(client.get(f"/api/businesses/{bakery}/"))["profile"]["facts"]
    assert data(client.get(f"/api/businesses/{salon['id']}/"))["profile"]["facts"]["location.city"]["value"] == "Guntur"
    # Another owner sees nothing.
    assert data(other_client.get("/api/businesses/")) == []
    for path in (f"/api/businesses/{bakery}/", f"/api/businesses/{bakery}/overview/", f"/api/businesses/{bakery}/reports/", f"/api/businesses/{bakery}/onboarding/",
                 f"/api/businesses/{bakery}/financial-records/", f"/api/businesses/{bakery}/competitors/", f"/api/businesses/{bakery}/roadmap/"):
        assert other_client.get(path).status_code == 404, path
    assert other_client.patch(f"/api/businesses/{bakery}/", {"name": "Hijack"}, format="json").status_code == 404
    assert Workspace.objects.get(id=bakery).name == "Sweet Crust Bakery"


def test_account_export_contains_all_data_without_secrets(client, library):
    bakery_onboarded(client)
    response = client.get("/api/account/export/")
    assert response.status_code == 200 and "attachment" in response["Content-Disposition"]
    payload = json.loads(response.content)
    assert payload["account"]["email"] == "owner@example.com"
    business = payload["businesses"][0]
    assert business["profile_facts"]["budget.amount"]["value"] == "200000"
    assert business["conversations"][0]["messages"]
    assert "password" not in json.dumps(payload).lower().replace("password_", "")


def test_account_deletion_revokes_sessions_and_data(db, library):
    user = User.objects.create_user(email="temp@example.com", password="Temp-pass-2026!")
    api = APIClient()
    api.force_login(user)
    second_session = APIClient()
    second_session.force_login(user)
    keeper = User.objects.create_user(email="keeper@example.com", password="Keep-pass-2026!")
    keeper_api = APIClient()
    keeper_api.force_login(keeper)
    business = create_business(api, name="Temp Biz")
    create_business(keeper_api, name="Keeper Biz")
    wrong = api.post("/api/account/delete/", {"password": "nope", "confirm": "DELETE"}, format="json")
    assert wrong.status_code == 400
    unconfirmed = api.post("/api/account/delete/", {"password": "Temp-pass-2026!", "confirm": "delete"}, format="json")
    assert unconfirmed.status_code == 400
    deleted = api.post("/api/account/delete/", {"password": "Temp-pass-2026!", "confirm": "DELETE"}, format="json")
    assert deleted.status_code == 200
    assert not User.objects.filter(email="temp@example.com").exists()
    assert not Workspace.objects.filter(id=business["id"]).exists()
    assert second_session.get("/api/auth/me/").status_code == 401
    assert second_session.get(f"/api/businesses/{business['id']}/").status_code == 401
    for session in Session.objects.all():
        assert session.get_decoded().get("_auth_user_id") != str(user.id)
    # The other account still works.
    assert keeper_api.get("/api/auth/me/").status_code == 200
    assert [b["name"] for b in data(keeper_api.get("/api/businesses/"))] == ["Keeper Biz"]


def test_workspace_delete_and_overview(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    overview = data(client.get(f"/api/businesses/{business_id}/overview/"))
    assert overview["profile_version"]["revision"] == 1
    assert overview["latest_report"] is None
    assert client.delete(f"/api/businesses/{business_id}/").status_code == 200
    assert client.get(f"/api/businesses/{business_id}/").status_code == 404
