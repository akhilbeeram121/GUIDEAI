"""Phase 3: reminders (FR-020), imports and connectors (FR-021), forecasting (FR-022) — PRD §27.5."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.analytics.forecasting import add_months, evaluate, month_start
from apps.finance.models import FinancialRecord
from apps.integrations.models import ImportedTransaction, IntegrationConnection
from apps.notifications.models import Notification, Reminder
from apps.notifications.scheduler import compute_next_fire, dispatch_due
from tests.conftest import bakery_onboarded, data

IST = ZoneInfo("Asia/Kolkata")


# --- FR-020 reminders --------------------------------------------------------------------


@pytest.fixture
def planned(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    client.post(f"/api/businesses/{business_id}/analysis-runs/", {"goals": ["requirements", "roadmap"]}, format="json")
    return business_id


def test_reminder_at_0900_local_fires_once_and_respects_opt_out(client, planned):
    prefs = data(client.put(f"/api/businesses/{planned}/notification-preferences/", {"task_reminders": True, "reminder_time": "09:00", "timezone": "Asia/Kolkata"}, format="json"))
    assert prefs["task_reminders"] is True
    reminder = Reminder.objects.get(workspace_id=planned, kind="task_digest")
    local_fire = reminder.next_fire_at.astimezone(IST)
    assert local_fire.time() == time(9, 0)
    at_nine = reminder.next_fire_at
    first = dispatch_due(at_nine)
    second = dispatch_due(at_nine)
    assert first["created"] == 1 and second["created"] == 0
    assert Notification.objects.filter(workspace_id=planned, kind="task_digest").count() == 1
    notifications = data(client.get("/api/notifications/"))
    assert notifications["unread"] == 1 and "due this week" in notifications["results"][0]["title"]
    # Disable and check the next occurrence produces nothing.
    reminder.refresh_from_db()
    next_occurrence = reminder.next_fire_at
    assert next_occurrence.astimezone(IST).date() == local_fire.date() + timedelta(days=1)
    client.patch(f"/api/reminders/{reminder.id}/", {"enabled": False}, format="json")
    assert dispatch_due(next_occurrence + timedelta(minutes=1))["created"] == 0
    assert Notification.objects.filter(workspace_id=planned).count() == 1
    nid = notifications["results"][0]["id"]
    assert data(client.post(f"/api/notifications/{nid}/read/"))["read_at"]


def test_opted_out_user_gets_nothing(client, planned):
    task = data(client.get(f"/api/businesses/{planned}/tasks/"))[0]
    reminder = data(client.post(f"/api/businesses/{planned}/reminders/", {"kind": "task", "task": task["id"], "title": "Call supplier", "local_time": "09:00"}, format="json"))
    due = datetime.fromisoformat(reminder["next_fire_at"].replace("Z", "+00:00"))
    assert dispatch_due(due)["created"] == 0  # task reminders not opted in
    client.put(f"/api/businesses/{planned}/notification-preferences/", {"task_reminders": True}, format="json")
    Reminder.objects.filter(id=reminder["id"]).update(next_fire_at=due)
    assert dispatch_due(due)["created"] >= 1


def test_time_zone_aware_schedule():
    reminder = Reminder(local_time=time(9, 0), timezone="America/New_York", weekdays=[])
    after = datetime(2026, 3, 7, 15, 0, tzinfo=UTC)  # before DST change
    first = compute_next_fire(reminder, after)
    assert first.astimezone(ZoneInfo("America/New_York")).hour == 9
    following = compute_next_fire(reminder, first)
    assert following.astimezone(ZoneInfo("America/New_York")).hour == 9  # still 09:00 local across DST
    weekly = Reminder(local_time=time(9, 0), timezone="Asia/Kolkata", weekdays=[0])
    nxt = compute_next_fire(weekly, datetime(2026, 12, 16, 0, 0, tzinfo=UTC))  # Wednesday
    assert nxt.astimezone(IST).weekday() == 0


def test_stale_requirement_review_reminder(client, planned):
    from apps.requirements.models import BusinessRequirement

    BusinessRequirement.objects.filter(workspace_id=planned).update(verified_at=date(2025, 1, 1))
    client.put(f"/api/businesses/{planned}/notification-preferences/", {"review_reminders": True}, format="json")
    reminder = Reminder.objects.get(workspace_id=planned, kind="requirement_review")
    result = dispatch_due(reminder.next_fire_at)
    assert result["created"] == 1 and result["stale_requirements_flagged"] > 0
    note = Notification.objects.get(workspace_id=planned, kind="requirement_review")
    assert "older than 90 days" in note.body


def test_invalid_reminder_input(client, planned):
    assert client.post(f"/api/businesses/{planned}/reminders/", {"kind": "task", "title": "x"}, format="json").status_code == 400
    assert client.post(f"/api/businesses/{planned}/reminders/", {"kind": "weekly_review", "title": "x", "weekdays": [9]}, format="json").status_code == 400


# --- FR-021 imports and connectors -------------------------------------------------------

CSV = (
    "source_id,date,type,amount,currency,description,status\n"
    "INV-1,2026-11-02,sale,2000,INR,Counter sales,received\n"
    "INV-2,2026-11-03,expense,750,INR,Flour,paid\n"
    "INV-3,2026-11-04,sale,abc,INR,Bad amount,received\n"
    "INV-4,2026-11-05,sale,500,USD,Wrong currency,received\n"
    ",2026-11-06,sale,100,INR,No id,received\n"
    "INV-1,2026-11-07,sale,10,INR,Duplicate in file,received\n"
)


def upload(client, connection_id, text, name="ledger.csv"):
    file = SimpleUploadedFile(name, text.encode(), content_type="text/csv")
    return client.post(f"/api/integrations/{connection_id}/csv-preview/", {"file": file}, format="multipart")


def test_csv_preview_commit_and_duplicate_prevention(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    source = data(client.post(f"/api/businesses/{business_id}/integrations/", {"provider": "csv_upload", "display_name": "Ledger export"}, format="json"))
    preview = data(upload(client, source["id"], CSV))
    summary = preview["summary"]
    assert summary["new"] == 2 and summary["invalid"] == 4
    errors = {row["line"]: row["errors"] for row in preview["rows"] if row["errors"]}
    assert "Amount is not a number." in errors[4] and any("mixed currencies" in e for e in errors[5])
    assert "Missing source ID." in errors[6] and any("Duplicate source ID" in e for e in errors[7])
    assert FinancialRecord.objects.filter(workspace_id=business_id).count() == 0  # nothing written before confirmation
    committed = data(client.post(f"/api/import-batches/{preview['id']}/commit/"))
    assert committed["summary"]["written"] == 2
    assert client.post(f"/api/import-batches/{preview['id']}/commit/").status_code == 409

    again = data(upload(client, source["id"], CSV))
    assert again["summary"]["duplicate"] == 2 and again["summary"]["new"] == 0
    data(client.post(f"/api/import-batches/{again['id']}/commit/"))
    assert FinancialRecord.objects.filter(workspace_id=business_id, source="csv").count() == 2

    changed_csv = "source_id,date,type,amount,currency\nINV-2,2026-11-03,expense,800,INR\n"
    changed = data(upload(client, source["id"], changed_csv))
    assert changed["summary"]["changed"] == 1
    data(client.post(f"/api/import-batches/{changed['id']}/commit/"))
    record = FinancialRecord.objects.get(workspace_id=business_id, source_id="INV-2")
    assert record.amount == Decimal("750.00")  # flagged, not overwritten
    pending = data(client.get(f"/api/businesses/{business_id}/import-changes/"))
    assert len(pending) == 1
    data(client.post(f"/api/import-changes/{pending[0]['id']}/resolve/", {"accept": True}, format="json"))
    record.refresh_from_db()
    assert record.amount == Decimal("800.00")


def test_csv_missing_columns_and_wrong_file(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    source = data(client.post(f"/api/businesses/{business_id}/integrations/", {"provider": "csv_upload"}, format="json"))
    missing = upload(client, source["id"], "date,amount\n2026-11-01,5\n")
    assert missing.status_code == 400 and "source_id" in missing.json()["errors"][0]["message"]
    assert upload(client, source["id"], "x", name="ledger.xlsx").status_code == 400


def test_sandbox_connector_sync_disconnect(client, other_client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    bad = client.post(f"/api/businesses/{business_id}/integrations/", {"provider": "sandbox_accounting", "token": "wrong"}, format="json")
    assert bad.status_code == 400
    connection = data(client.post(f"/api/businesses/{business_id}/integrations/", {"provider": "sandbox_accounting", "token": "sandbox-demo-token-1234"}, format="json"))
    assert connection["scopes"] == ["read:transactions"] and connection["is_test_adapter"] and connection["has_credentials"]
    stored = IntegrationConnection.objects.get(id=connection["id"])
    assert "sandbox-demo-token-1234" not in stored.credentials_encrypted  # encrypted at rest
    preview = data(client.post(f"/api/integrations/{connection['id']}/sync/"))
    assert preview["summary"]["new"] == 5
    data(client.post(f"/api/import-batches/{preview['id']}/commit/"))
    second = data(client.post(f"/api/integrations/{connection['id']}/sync/"))
    assert second["summary"]["duplicate"] == 5 and second["summary"]["new"] == 0
    assert ImportedTransaction.objects.filter(workspace_id=business_id).count() == 5
    assert other_client.post(f"/api/integrations/{connection['id']}/sync/").status_code == 404
    disconnected = data(client.delete(f"/api/integrations/{connection['id']}/"))
    assert disconnected["status"] == "disconnected" and disconnected["has_credentials"] is False
    assert IntegrationConnection.objects.get(id=connection["id"]).credentials_encrypted == ""
    assert client.post(f"/api/integrations/{connection['id']}/sync/").status_code == 409
    assert client.post(f"/api/import-batches/{second['id']}/commit/").status_code == 409
    assert FinancialRecord.objects.filter(workspace_id=business_id, source="integration").count() == 5  # imported data kept


# --- FR-022 forecasting --------------------------------------------------------------------


def series(values, start=date(2025, 1, 1)):
    return [(add_months(start, i), (Decimal(v) if v is not None else None)) for i, v in enumerate(values)]


def test_forecast_prd_example_beats_baseline():
    outcome = evaluate(series([100, 200] * 6))
    assert outcome.status == "shown"
    assert outcome.mae_method.quantize(Decimal("0.01")) == Decimal("66.67")
    assert outcome.mae_baseline == Decimal("100")
    assert outcome.forecast_value.quantize(Decimal("0.01")) == Decimal("166.67")
    assert outcome.forecast_month == date(2026, 1, 1)
    assert len(outcome.backtest) == 3 and outcome.uncertainty["low"]


def test_flat_series_tie_is_suppressed():
    outcome = evaluate(series([150] * 12))
    assert outcome.status == "suppressed" and "tied" in outcome.reason and outcome.forecast_value is None


def test_insufficient_or_gappy_history_is_ineligible():
    assert evaluate(series([100] * 11)).status == "ineligible"
    gap = evaluate(series([100] * 6 + [None] + [100] * 6))
    assert gap.status == "ineligible" and gap.months_used == 6
    trailing = evaluate(series([100, 200] * 6 + [None]))
    assert trailing.status == "ineligible" and "unknown" in trailing.reason
    assert evaluate(series([100, 200] * 6), currencies={"INR", "USD"}).status == "ineligible"


def test_forecast_api_with_imported_history(client, library):
    business_id = bakery_onboarded(client)["business"]["id"]
    ineligible = data(client.post(f"/api/businesses/{business_id}/forecasts/"))
    assert ineligible["status"] == "ineligible"
    current = month_start(timezone.localdate())
    for i in range(12, 0, -1):
        month = add_months(current, -i)
        FinancialRecord.objects.create(workspace_id=business_id, kind="sale", amount=Decimal(100 if i % 2 == 0 else 200), currency="INR", occurred_on=month + timedelta(days=4))
    result = data(client.post(f"/api/businesses/{business_id}/forecasts/"))
    assert result["status"] == "shown" and result["months_used"] == 12
    assert result["forecast_month"] == current.isoformat()
    trends = data(client.get(f"/api/businesses/{business_id}/trends/"))
    assert trends["known_months"] == 12
    history = data(client.get(f"/api/businesses/{business_id}/forecasts/"))
    assert [h["status"] for h in history] == ["shown", "ineligible"]
