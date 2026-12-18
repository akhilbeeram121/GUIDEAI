"""AI evaluation pipeline over the §26.2 / §23.3 profiles (rules mode)."""

from apps.agents.evaluation.runner import run_evaluations, to_markdown


def test_rules_mode_evaluation_passes():
    report = run_evaluations("rules")
    failures = [
        (r["profile"], dim, c["check"], c["detail"])
        for r in report["results"]
        for dim, checks in r["checks"].items()
        for c in checks
        if c["status"] == "fail"
    ]
    assert failures == []
    assert report["passed"] is True
    assert {r["profile"] for r in report["results"]} >= {"prelaunch_bakery", "home_handmade", "service_declining", "online_d2c", "incomplete_profile"}
    # Live LLM checks are never reported as passed in rules mode.
    assert report["summary"]["robustness"]["not_run"] == len(report["results"])
    assert "| extraction |" in to_markdown(report)


def test_configured_mode_without_credentials_is_blocked(db):
    report = run_evaluations("configured")
    assert report["llm_blocked_reason"]
    assert report["summary"]["robustness"].get("pass", 0) >= 1
