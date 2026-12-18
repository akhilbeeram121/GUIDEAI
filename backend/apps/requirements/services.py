"""Reviewed requirements library: seeding, serialisation and retrieval search."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.requirements.models import LibraryPassage, RequirementLibraryEntry
from apps.requirements.retrieval import BM25Index, Document, entry_matches_scope

SEED_PATH = Path(__file__).resolve().parent / "seed" / "library_india_ap_food.json"
ENTRY_FIELDS = (
    "name", "kind", "level", "country", "state", "city", "activities", "evaluator", "summary", "conditions", "documents",
    "process", "official_url", "source_title", "source_url", "source_publisher", "fees_time", "warnings", "rule_params",
    "reviewed_by",
)


def coverage_info(path: Path = SEED_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")).get("coverage", {})


def _passages(entry: RequirementLibraryEntry) -> list[tuple[str, str]]:
    passages = [("Summary", entry.summary)]
    if entry.conditions:
        passages.append(("Conditions", " ".join(entry.conditions)))
    process = " ".join(filter(None, [entry.process, " ".join(entry.documents or [])]))
    if process:
        passages.append(("How to apply", process))
    extra = " ".join(filter(None, [entry.fees_time, " ".join(entry.warnings or [])]))
    if extra:
        passages.append(("Fees and cautions", extra))
    return passages


@transaction.atomic
def load_library(path: Path = SEED_PATH) -> tuple[int, int]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    created = updated = 0
    for raw in payload["entries"]:
        defaults = {field: raw.get(field, "" if field not in {"activities", "conditions", "documents", "warnings", "rule_params"} else ([] if field != "rule_params" else {})) for field in ENTRY_FIELDS}
        defaults["reviewed_at"] = date.fromisoformat(raw["reviewed_at"])
        defaults["is_active"] = raw.get("is_active", True)
        entry, was_created = RequirementLibraryEntry.objects.update_or_create(key=raw["key"], defaults=defaults)
        created += int(was_created)
        updated += int(not was_created)
        entry.passages.all().delete()
        LibraryPassage.objects.bulk_create(
            [LibraryPassage(entry=entry, ordinal=i, heading=heading, text=text) for i, (heading, text) in enumerate(_passages(entry))]
        )
    return created, updated


def ensure_library_loaded() -> None:
    if not RequirementLibraryEntry.objects.exists():
        load_library()


def entry_to_dict(entry: RequirementLibraryEntry, today: date | None = None) -> dict[str, Any]:
    today = today or timezone.localdate()
    return {
        "id": str(entry.id),
        "key": entry.key,
        "name": entry.name,
        "kind": entry.kind,
        "level": entry.level,
        "country": entry.country,
        "state": entry.state,
        "city": entry.city,
        "activities": entry.activities,
        "evaluator": entry.evaluator,
        "summary": entry.summary,
        "conditions": entry.conditions,
        "documents": entry.documents,
        "process": entry.process,
        "official_url": entry.official_url,
        "source_title": entry.source_title,
        "source_url": entry.source_url,
        "source_publisher": entry.source_publisher,
        "fees_time": entry.fees_time,
        "warnings": entry.warnings,
        "rule_params": entry.rule_params,
        "reviewed_at": entry.reviewed_at.isoformat(),
        "review_due_on": entry.review_due_on.isoformat(),
        "is_stale": entry.is_stale(today),
        "last_checked_at": entry.last_checked_at.isoformat() if entry.last_checked_at else None,
        "last_check_status": entry.last_check_status,
        "passages": [{"id": str(p.id), "heading": p.heading, "text": p.text} for p in entry.passages.all()],
    }


def active_entries(today: date | None = None) -> list[dict[str, Any]]:
    ensure_library_loaded()
    return [entry_to_dict(e, today) for e in RequirementLibraryEntry.objects.filter(is_active=True).prefetch_related("passages")]


def search_passages(entries: list[dict[str, Any]], query: str, *, activity: str | None, state: str | None, country: str | None, k: int = 5) -> dict[str, Any]:
    documents = []
    for entry in entries:
        if not entry_matches_scope(entry, activity=activity, state=state, country=country):
            continue
        for passage in entry["passages"]:
            documents.append(
                Document(
                    doc_id=passage["id"],
                    text=f"{entry['name']} {passage['heading']} {passage['text']}",
                    meta={"entry": entry, "passage": passage},
                )
            )
    index = BM25Index(documents)
    hits = index.search(query, k=k)
    matches = [
        {
            "passage_id": doc.doc_id,
            "score": score,
            "heading": doc.meta["passage"]["heading"],
            "text": doc.meta["passage"]["text"],
            "entry_key": doc.meta["entry"]["key"],
            "entry_name": doc.meta["entry"]["name"],
            "jurisdiction": doc.meta["entry"]["state"] or doc.meta["entry"]["country"],
            "official_url": doc.meta["entry"]["official_url"],
            "source_title": doc.meta["entry"]["source_title"],
            "source_url": doc.meta["entry"]["source_url"],
            "reviewed_at": doc.meta["entry"]["reviewed_at"],
            "is_stale": doc.meta["entry"]["is_stale"],
        }
        for doc, score in hits
    ]
    gap = not matches
    return {
        "query": query,
        "filters": {"activity": activity, "state": state, "country": country},
        "searched_passages": len(documents),
        "matches": matches,
        "coverage_gap": gap,
        "message": (
            "No reviewed passage matches this question for the selected activity and jurisdiction. "
            "This is a coverage gap — confirm with the relevant authority or a qualified professional."
            if gap
            else f"{len(matches)} reviewed passage(s) matched."
        ),
    }
