"""Shared agent contract (PRD §10.1).

* Every agent declares its required inputs and missing-data behaviour.
* Agents receive a prepared :class:`AgentContext` and return an :class:`AgentResult`.
* Agents do not read or write the database; the orchestrator persists results.
  This keeps agents independently testable and safe to run in parallel threads.
"""

from __future__ import annotations

import itertools
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from apps.agents.providers.base import CallContext


@dataclass
class MissingInput:
    field: str
    question: str
    why: str
    blocks: str = "module"  # "module" (whole module) or "section"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceItem:
    ref: str
    source_title: str
    url: str
    publisher: str
    source_type: str
    excerpt: str
    accessed_at: str
    claim: str = ""
    published_at: str = ""
    geographic_relevance: str = ""
    confidence: str = "medium"
    limitations: str = ""
    query: str = ""
    is_demo: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResult:
    agent_key: str
    status: str
    data: dict[str, Any] = field(default_factory=dict)
    evidence: list[EvidenceItem] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing_inputs: list[MissingInput] = field(default_factory=list)
    error: dict[str, Any] | None = None
    prompt_version: str = ""
    schema_version: str = ""
    provider: dict[str, Any] = field(default_factory=dict)
    is_demo: bool = False

    @property
    def useful(self) -> bool:
        return self.status in {"completed", "partial"}

    def output_payload(self) -> dict[str, Any]:
        return {
            "agent": self.agent_key,
            "status": self.status,
            "schema_version": self.schema_version,
            "data": self.data,
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "missing_inputs": [m.as_dict() for m in self.missing_inputs],
            "is_demo": self.is_demo,
        }


@dataclass
class AgentContext:
    workspace_id: str
    currency: str
    timezone: str
    locale: str
    profile: dict[str, Any]
    facts: dict[str, Any]
    profile_version_id: str | None
    profile_revision: int | None
    goals: list[str]
    question: str
    call: CallContext
    llm: Any
    search: Any
    today: date
    now: datetime
    upstream: dict[str, AgentResult] = field(default_factory=dict)
    saved: dict[str, Any] = field(default_factory=dict)
    is_demo: bool = False
    mode: str = "analysis"  # "analysis" | "revision"
    _ref_counter: Any = field(default_factory=lambda: itertools.count(1), repr=False)

    def next_ref(self, prefix: str) -> str:
        return f"{prefix}{next(self._ref_counter)}"


class BaseAgent:
    key: str = ""
    label: str = ""
    schema_version: str = ""
    prompt_version: str = ""
    depends_on: tuple[str, ...] = ()
    required_inputs: tuple[str, ...] = ()
    missing_data_behavior: str = ""

    def check_inputs(self, ctx: AgentContext) -> list[MissingInput]:
        return []

    def run(self, ctx: AgentContext) -> AgentResult:  # pragma: no cover - interface
        raise NotImplementedError

    def result(self, status: str, **kwargs: Any) -> AgentResult:
        return AgentResult(
            agent_key=self.key,
            status=status,
            schema_version=self.schema_version,
            prompt_version=kwargs.pop("prompt_version", self.prompt_version),
            **kwargs,
        )

    def describe(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "schema_version": self.schema_version,
            "prompt_version": self.prompt_version,
            "depends_on": list(self.depends_on),
            "required_inputs": list(self.required_inputs),
            "missing_data_behavior": self.missing_data_behavior,
        }
