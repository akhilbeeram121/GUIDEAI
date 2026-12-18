"""CSV parsing, validation, duplicate detection and confirmed import (FR-021; PRD §27.5 step 2).

Rules:
* Required per row: source ID, date, sale or expense, amount, currency.
* Valid rows and line errors are previewed; only confirmed valid rows are written.
* Each source ID is counted once per business and source; re-imports are skipped.
* A source ID seen again with different values is flagged for review, never overwritten.
* Nothing is ever written back to the source.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.finance.models import FinancialRecord
from apps.integrations.models import ImportBatch, ImportedTransaction, IntegrationConnection

MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
HEADER_ALIASES = {
    "source_id": {"source_id", "id", "transaction_id", "txn_id", "reference", "ref"},
    "date": {"date", "transaction_date", "txn_date", "occurred_on"},
    "type": {"type", "kind", "transaction_type"},
    "amount": {"amount", "value", "total"},
    "currency": {"currency", "ccy", "currency_code"},
    "description": {"description", "memo", "narration", "details"},
    "category": {"category", "account", "ledger"},
    "status": {"status", "payment_status", "settled"},
}
REQUIRED = ("source_id", "date", "type", "amount", "currency")
SALE_WORDS = {"sale", "sales", "income", "revenue", "receipt", "credit"}
EXPENSE_WORDS = {"expense", "expenses", "purchase", "payment", "debit", "cost"}
UNSETTLED_WORDS = {"pending", "unpaid", "due", "outstanding", "no", "false", "0"}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d")


class ImportFileError(ValueError):
    pass


def _parse_date(value: str) -> date | None:
    value = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def value_hash(row: dict[str, Any]) -> str:
    material = {k: row.get(k) for k in ("date", "kind", "amount", "currency", "settled", "description", "category")}
    return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest()


def normalise_rows(raw_rows: list[dict[str, str]], currency: str, *, start_line: int = 2) -> list[dict[str, Any]]:
    rows = []
    seen: set[str] = set()
    for offset, raw in enumerate(raw_rows):
        line = start_line + offset
        errors = []
        source_id = (raw.get("source_id") or "").strip()
        if not source_id:
            errors.append("Missing source ID.")
        elif len(source_id) > 120:
            errors.append("Source ID is longer than 120 characters.")
        elif source_id in seen:
            errors.append(f"Duplicate source ID '{source_id}' in this file.")
        occurred = _parse_date(raw.get("date") or "")
        if occurred is None:
            errors.append("Date is missing or not in YYYY-MM-DD / DD-MM-YYYY format.")
        elif occurred > timezone.localdate():
            errors.append("Date is in the future.")
        kind_raw = (raw.get("type") or "").strip().lower()
        kind = "sale" if kind_raw in SALE_WORDS else "expense" if kind_raw in EXPENSE_WORDS else None
        if kind is None:
            errors.append("Type must be sale or expense.")
        amount = None
        try:
            amount = Decimal((raw.get("amount") or "").replace(",", "").strip())
            if amount <= 0:
                errors.append("Amount must be greater than zero.")
            elif amount > Decimal("1000000000000"):
                errors.append("Amount is too large.")
            amount = amount.quantize(Decimal("0.01"))
        except (InvalidOperation, AttributeError):
            errors.append("Amount is not a number.")
            amount = None
        row_currency = (raw.get("currency") or "").strip().upper()
        if not row_currency:
            errors.append("Missing currency.")
        elif row_currency != currency:
            errors.append(f"Currency {row_currency} does not match the business currency {currency}; mixed currencies are rejected.")
        status_raw = (raw.get("status") or "").strip().lower()
        settled = status_raw not in UNSETTLED_WORDS if status_raw else True
        data = {
            "source_id": source_id,
            "date": occurred.isoformat() if occurred else None,
            "kind": kind,
            "amount": str(amount) if amount is not None else None,
            "currency": row_currency,
            "settled": settled,
            "description": (raw.get("description") or "").strip()[:300],
            "category": (raw.get("category") or "").strip()[:80],
        }
        if source_id:
            seen.add(source_id)
        rows.append({"line": line, "data": data, "errors": errors, "status": "invalid" if errors else "valid"})
    return rows


def parse_csv(content: bytes, currency: str) -> list[dict[str, Any]]:
    if len(content) > MAX_BYTES:
        raise ImportFileError("The file is larger than 2 MB.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileError("The file must be UTF-8 encoded CSV.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ImportFileError("The file has no header row.")
    mapping = {}
    for header in reader.fieldnames:
        key = (header or "").strip().lower().replace(" ", "_")
        for canonical, aliases in HEADER_ALIASES.items():
            if key in aliases and canonical not in mapping.values():
                mapping[header] = canonical
    missing = [c for c in REQUIRED if c not in mapping.values()]
    if missing:
        raise ImportFileError(f"Missing required column(s): {', '.join(missing)}. Required: source_id, date, type, amount, currency.")
    raw_rows = []
    for index, row in enumerate(reader):
        if index >= MAX_ROWS:
            raise ImportFileError(f"The file has more than {MAX_ROWS} rows.")
        raw_rows.append({mapping[h]: (v or "") for h, v in row.items() if h in mapping})
    return normalise_rows(raw_rows, currency)


def classify(rows: list[dict[str, Any]], connection: IntegrationConnection) -> list[dict[str, Any]]:
    existing = {
        t.source_id: t
        for t in ImportedTransaction.objects.filter(workspace=connection.workspace, source_key=connection.source_key, source_id__in=[r["data"]["source_id"] for r in rows if r["data"]["source_id"]])
    }
    for row in rows:
        if row["status"] == "invalid":
            continue
        row["value_hash"] = value_hash(row["data"])
        known = existing.get(row["data"]["source_id"])
        if known is None:
            row["status"] = "new"
        elif known.value_hash == row["value_hash"]:
            row["status"] = "duplicate"
        else:
            row["status"] = "changed"
            row["previous"] = known.last_values
    return rows


def summarise(rows: list[dict[str, Any]]) -> dict[str, int]:
    summary = {"total": len(rows), "new": 0, "duplicate": 0, "changed": 0, "invalid": 0}
    for row in rows:
        summary[row["status"] if row["status"] in summary else "invalid"] += 1
    summary["valid"] = summary["new"] + summary["duplicate"] + summary["changed"]
    return summary


def create_preview(connection: IntegrationConnection, rows: list[dict[str, Any]], *, user, filename: str = "") -> ImportBatch:
    rows = classify(rows, connection)
    return ImportBatch.objects.create(
        workspace=connection.workspace, connection=connection, rows=rows, summary=summarise(rows), filename=filename[:200], created_by=user
    )


@transaction.atomic
def commit_batch(batch: ImportBatch, user) -> dict[str, int]:
    if batch.status != ImportBatch.Status.PREVIEW:
        raise ValueError("This import has already been committed or discarded.")
    connection = batch.connection
    rows = classify(batch.rows, connection)  # re-check against imports committed since the preview
    written = flagged = skipped = 0
    source = FinancialRecord.Source.CSV if connection.provider == IntegrationConnection.Provider.CSV else FinancialRecord.Source.INTEGRATION
    for row in rows:
        data = row["data"]
        if row["status"] == "new":
            record = FinancialRecord.objects.create(
                workspace=batch.workspace,
                kind=data["kind"],
                amount=Decimal(data["amount"]),
                currency=data["currency"],
                occurred_on=date.fromisoformat(data["date"]),
                settled=data["settled"],
                nature=FinancialRecord.Nature.ACTUAL,
                category=data["category"],
                description=data["description"],
                source=source,
                source_key=connection.source_key,
                source_id=data["source_id"],
                created_by=user,
            )
            ImportedTransaction.objects.create(
                workspace=batch.workspace, connection=connection, source_key=connection.source_key, source_id=data["source_id"],
                record=record, value_hash=row["value_hash"], last_values=data,
            )
            written += 1
        elif row["status"] == "changed":
            ImportedTransaction.objects.filter(workspace=batch.workspace, source_key=connection.source_key, source_id=data["source_id"]).update(
                pending_change={"values": data, "value_hash": row["value_hash"], "batch_id": str(batch.id), "flagged_at": timezone.now().isoformat()}
            )
            flagged += 1
        elif row["status"] == "duplicate":
            skipped += 1
    batch.rows = rows
    batch.status = ImportBatch.Status.COMMITTED
    batch.committed_at = timezone.now()
    batch.summary = {**summarise(rows), "written": written, "flagged_for_review": flagged, "skipped_duplicates": skipped}
    batch.save(update_fields=["rows", "status", "committed_at", "summary"])
    return batch.summary


@transaction.atomic
def resolve_change(item: ImportedTransaction, accept: bool) -> ImportedTransaction:
    if not item.pending_change:
        raise ValueError("There is no pending change for this transaction.")
    if accept and item.record is not None:
        values = item.pending_change["values"]
        record = item.record
        record.kind = values["kind"]
        record.amount = Decimal(values["amount"])
        record.occurred_on = date.fromisoformat(values["date"])
        record.settled = values["settled"]
        record.description = values["description"]
        record.category = values["category"]
        record.save()
        item.value_hash = item.pending_change["value_hash"]
        item.last_values = values
    item.pending_change = None
    item.save(update_fields=["value_hash", "last_values", "pending_change", "last_seen_at"])
    return item
