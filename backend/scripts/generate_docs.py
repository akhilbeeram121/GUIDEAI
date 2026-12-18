"""Regenerate DATABASE_SCHEMA.md and the endpoint table in API_DOCUMENTATION.md.

Run from the repository root after changing models or views:

    backend/.venv/bin/python backend/manage.py spectacular --file docs/openapi.yml   (with DJANGO_DEBUG=true)
    backend/.venv/bin/python backend/scripts/generate_docs.py

On Windows use backend\\.venv\\Scripts\\python.exe. The script only reads model metadata and
docs/openapi.yml; it does not touch the database.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "true")

import django  # noqa: E402

django.setup()

import yaml  # noqa: E402
from django.apps import apps  # noqa: E402
from django.db import models  # noqa: E402

API_MARKER_START = "<!-- endpoints:start -->"
API_MARKER_END = "<!-- endpoints:end -->"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _field_row(field: models.Field) -> str:
    kind = field.get_internal_type()
    notes: list[str] = []
    if field.is_relation and field.related_model is not None:
        kind = f"FK → {field.related_model.__name__}" if field.many_to_one else f"one-to-one → {field.related_model.__name__}"
        notes.append(f"on delete {field.remote_field.on_delete.__name__}")
    if field.primary_key:
        notes.append("primary key")
    elif field.unique:
        notes.append("unique")
    if isinstance(field, models.DecimalField):
        notes.append(f"decimal({field.max_digits},{field.decimal_places})")
    elif getattr(field, "max_length", None) and isinstance(field, models.CharField):
        notes.append(f"max {field.max_length}")
    if field.choices:
        values = [str(choice[0]) for choice in field.flatchoices]
        notes.append("choices: " + ", ".join(values[:12]) + (" …" if len(values) > 12 else ""))
    if field.has_default():
        default = field.default
        notes.append(f"default {default.__name__}()" if callable(default) else f"default {default!r}")
    if field.db_index and not field.unique and not field.primary_key and not field.is_relation:
        notes.append("indexed")
    if field.help_text:
        notes.append(str(field.help_text))
    return f"| `{field.column}` | {kind} | {'yes' if field.null else 'no'} | {_cell('; '.join(notes))} |"


def database_schema() -> str:
    lines = [
        "# Database schema",
        "",
        "Generated from the Django models by `backend/scripts/generate_docs.py`; do not edit by hand.",
        "All tables are created by the migrations in `backend/apps/*/migrations/` and work on SQLite (local) and PostgreSQL.",
        "Money is stored as fixed-point decimals, timestamps in UTC, and every business-owned row references its workspace,",
        "which is how account isolation is enforced (see ARCHITECTURE.md).",
        "",
    ]
    for config in apps.get_app_configs():
        if not config.name.startswith("apps."):
            continue
        app_models = list(config.get_models())
        if not app_models:
            continue
        lines += [f"## {config.verbose_name} (`{config.name}`)", ""]
        for model in app_models:
            meta = model._meta
            lines += [f"### {model.__name__} — table `{meta.db_table}`", ""]
            doc = (model.__doc__ or "").strip()
            if doc and not doc.startswith(f"{model.__name__}("):
                lines += [doc.splitlines()[0], ""]
            lines += ["| Column | Type | Null | Notes |", "|---|---|---|---|"]
            many: list[str] = []
            for field in meta.get_fields():
                if field.auto_created and not field.concrete:
                    continue
                if field.many_to_many:
                    many.append(f"`{field.name}` → {field.related_model.__name__} (table `{field.remote_field.through._meta.db_table}`)")
                    continue
                if field.concrete:
                    lines.append(_field_row(field))
            lines.append("")
            extras = []
            if many:
                extras.append("Many-to-many: " + "; ".join(many))
            for constraint in meta.constraints:
                fields = getattr(constraint, "fields", ())
                extras.append(f"Constraint `{constraint.name}` ({type(constraint).__name__}{': ' + ', '.join(fields) if fields else ''})")
            for index in meta.indexes:
                extras.append(f"Index `{index.name}` on {', '.join(index.fields)}")
            for group in meta.unique_together:
                extras.append("Unique together: " + ", ".join(group))
            if meta.ordering:
                extras.append("Default ordering: " + ", ".join(meta.ordering))
            lines += [f"- {extra}" for extra in extras]
            if extras:
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def endpoint_table() -> str:
    spec = yaml.safe_load((REPO / "docs" / "openapi.yml").read_text(encoding="utf-8"))
    groups: dict[str, list[str]] = {}
    for path, operations in spec["paths"].items():
        for method in HTTP_METHODS:
            operation = operations.get(method)
            if not operation:
                continue
            tag = (operation.get("tags") or ["other"])[0]
            summary = operation.get("summary") or operation.get("description", "").split("\n")[0]
            groups.setdefault(tag, []).append(f"| {method.upper()} | `{path}` | {_cell(summary)} |")
    lines = [API_MARKER_START, "", f"_{sum(len(v) for v in groups.values())} operations, generated from `docs/openapi.yml`._", ""]
    for tag in sorted(groups):
        lines += [f"### {tag}", "", "| Method | Path | Summary |", "|---|---|---|", *groups[tag], ""]
    lines.append(API_MARKER_END)
    return "\n".join(lines)


def main() -> None:
    (REPO / "DATABASE_SCHEMA.md").write_text(database_schema(), encoding="utf-8")
    api_doc = REPO / "API_DOCUMENTATION.md"
    table = endpoint_table()
    if api_doc.exists() and API_MARKER_START in api_doc.read_text(encoding="utf-8"):
        text = api_doc.read_text(encoding="utf-8")
        before, rest = text.split(API_MARKER_START, 1)
        after = rest.split(API_MARKER_END, 1)[1]
        api_doc.write_text(before + table + after, encoding="utf-8")
    else:
        (REPO / "docs" / "endpoints.generated.md").write_text(table + "\n", encoding="utf-8")
    print("Wrote DATABASE_SCHEMA.md and the API endpoint table.")


if __name__ == "__main__":
    main()
