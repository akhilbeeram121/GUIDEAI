"""Configuration helpers treat empty values as unset (found by setup.ps1 with .env.example's empty DATABASE_URL)."""
from config.env import env_bool, env_int, env_list, env_str


def test_empty_values_fall_back_to_defaults(monkeypatch):
    for name in ("X_STR", "X_BOOL", "X_INT", "X_LIST"):
        monkeypatch.setenv(name, "  ")
    assert env_str("X_STR", "sqlite:///db.sqlite3") == "sqlite:///db.sqlite3"
    assert env_bool("X_BOOL", True) is True
    assert env_int("X_INT", 7) == 7
    assert env_list("X_LIST", ["a"]) == ["a"]


def test_values_are_read_and_trimmed(monkeypatch):
    monkeypatch.setenv("X_STR", " postgres://db/guidai ")
    monkeypatch.setenv("X_BOOL", "Yes")
    monkeypatch.setenv("X_LIST", "a, b,,c")
    assert env_str("X_STR") == "postgres://db/guidai"
    assert env_bool("X_BOOL") is True
    assert env_list("X_LIST") == ["a", "b", "c"]
    monkeypatch.delenv("X_STR")
    assert env_str("X_STR", "fallback") == "fallback"
