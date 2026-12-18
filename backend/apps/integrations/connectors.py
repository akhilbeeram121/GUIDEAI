"""Read-only accounting connector interface (FR-021).

The interface exposes read operations only — there is no method that can write
to the source system. ``SandboxAccountingConnector`` is a clearly labelled test
adapter that returns fixed sample transactions; it is used because no live
provider sandbox has been selected by the owner (live verification is blocked).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone


class ConnectorError(Exception):
    pass


@dataclass(frozen=True)
class SourceTransaction:
    source_id: str
    occurred_on: date
    kind: str
    amount: str
    currency: str
    settled: bool
    description: str = ""
    category: str = ""


class ReadOnlyAccountingConnector(ABC):
    provider_key: str = ""
    display_name: str = ""
    scopes: tuple[str, ...] = ("read:transactions",)
    is_test_adapter: bool = False

    def __init__(self, credentials: str):
        self.credentials = credentials

    @abstractmethod
    def verify(self) -> str:
        """Validate credentials and return an account label. Raises ConnectorError."""

    @abstractmethod
    def list_transactions(self, since: date | None = None) -> list[SourceTransaction]:
        """Read transactions. Implementations must never modify the source."""


class SandboxAccountingConnector(ReadOnlyAccountingConnector):
    provider_key = "sandbox_accounting"
    display_name = "Sandbox accounting connector (test data)"
    is_test_adapter = True
    TOKEN_PREFIX = "sandbox-"

    def verify(self) -> str:
        if not self.credentials or not self.credentials.startswith(self.TOKEN_PREFIX) or len(self.credentials) < 12:
            raise ConnectorError("Invalid sandbox token. Sandbox tokens start with 'sandbox-' and are at least 12 characters.")
        return f"Sandbox ledger {self.credentials[-4:]}"

    def list_transactions(self, since: date | None = None) -> list[SourceTransaction]:
        self.verify()
        today = timezone.localdate()
        base = today.replace(day=1) - timedelta(days=1)  # last day of previous month
        rows = [
            SourceTransaction("SBX-1001", base.replace(day=3), "sale", "1500.00", "INR", True, "Counter sales (sandbox)", "Sales"),
            SourceTransaction("SBX-1002", base.replace(day=5), "expense", "600.00", "INR", True, "Flour purchase (sandbox)", "Ingredients"),
            SourceTransaction("SBX-1003", base.replace(day=12), "sale", "2200.00", "INR", True, "Catering order (sandbox)", "Sales"),
            SourceTransaction("SBX-1004", base.replace(day=15), "expense", "8000.00", "INR", True, "Rent (sandbox)", "Rent"),
            SourceTransaction("SBX-1005", base.replace(day=20), "sale", "900.00", "INR", False, "Credit sale, unpaid (sandbox)", "Sales"),
        ]
        return [r for r in rows if since is None or r.occurred_on >= since]


CONNECTORS = {SandboxAccountingConnector.provider_key: SandboxAccountingConnector}


def connector_for(provider: str, credentials: str) -> ReadOnlyAccountingConnector:
    cls = CONNECTORS.get(provider)
    if cls is None:
        raise ConnectorError(f"No connector is available for provider '{provider}'.")
    return cls(credentials)


def to_rows(transactions: list[SourceTransaction]) -> list[dict[str, str]]:
    return [
        {
            "source_id": t.source_id,
            "date": t.occurred_on.isoformat(),
            "type": t.kind,
            "amount": t.amount,
            "currency": t.currency,
            "status": "paid" if t.settled else "pending",
            "description": t.description,
            "category": t.category,
        }
        for t in transactions
    ]
