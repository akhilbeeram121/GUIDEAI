"""Versioned structured-output schemas for LLM calls (PRD §10.1, §23.1).

These Pydantic models validate model output before anything is persisted.
Deterministic agent paths emit the same shapes.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Confidence = Literal["high", "medium", "low"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore")


# --- Business Understanding (business_understanding.extract.v1) -----------------------------


class ExtractedFact(_Strict):
    key: str = Field(max_length=60)
    value: Any
    evidence_quote: str = Field(min_length=1, max_length=400)
    confidence: Confidence = "medium"


class ExtractedConflict(_Strict):
    key: str
    values: list[Any] = Field(min_length=2, max_length=4)
    quote: str = ""


class BusinessExtractionOutput(_Strict):
    facts: list[ExtractedFact] = Field(default_factory=list, max_length=40)
    conflicts: list[ExtractedConflict] = Field(default_factory=list, max_length=5)


# --- Market Research (market_research.synthesis.v1) ------------------------------------------

MarketCategory = Literal["industry_context", "trend", "customer_need", "demand_signal", "opportunity", "barrier", "risk"]


class MarketFindingOut(_Strict):
    category: MarketCategory
    statement: str = Field(min_length=5, max_length=700)
    label: Literal["fact", "estimate", "hypothesis"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)
    confidence: Confidence = "medium"


class SegmentOut(_Strict):
    name: str = Field(max_length=120)
    needs: list[str] = Field(default_factory=list, max_length=6)
    motivations: list[str] = Field(default_factory=list, max_length=6)
    objections: list[str] = Field(default_factory=list, max_length=6)
    channels: list[str] = Field(default_factory=list, max_length=6)
    label: Literal["user_provided", "fact", "hypothesis"] = "hypothesis"
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)


class MarketSizingOut(_Strict):
    tam: str | None = None
    sam: str | None = None
    som: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    illustrative: bool = True


class MarketSynthesisOutput(_Strict):
    findings: list[MarketFindingOut] = Field(default_factory=list, max_length=20)
    segments: list[SegmentOut] = Field(default_factory=list, max_length=8)
    gaps: list[str] = Field(default_factory=list, max_length=10)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    market_sizing: MarketSizingOut | None = None


# --- Competitor Intelligence (competitor_intelligence.extract.v1) ----------------------------


class EvidencedText(_Strict):
    text: str = Field(max_length=300)
    evidence_id: str


class PriceOut(_Strict):
    item: str = Field(max_length=120)
    price_text: str = Field(max_length=60)
    evidence_id: str


class CompetitorOut(_Strict):
    name: str = Field(min_length=2, max_length=200)
    website: str | None = None
    location: str | None = None
    products: list[EvidencedText] = Field(default_factory=list, max_length=12)
    prices: list[PriceOut] = Field(default_factory=list, max_length=12)
    channels: list[EvidencedText] = Field(default_factory=list, max_length=8)
    positioning: EvidencedText | None = None
    strengths: list[EvidencedText] = Field(default_factory=list, max_length=6)
    weaknesses: list[EvidencedText] = Field(default_factory=list, max_length=6)
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)


class GapOut(_Strict):
    statement: str = Field(max_length=400)
    evidence_ids: list[str] = Field(default_factory=list)
    how_to_verify: str = Field(default="", max_length=300)


class CompetitorOutput(_Strict):
    competitors: list[CompetitorOut] = Field(default_factory=list, max_length=12)
    potential_gaps: list[GapOut] = Field(default_factory=list, max_length=8)
    limitations: list[str] = Field(default_factory=list, max_length=8)


# --- Business Requirements (business_requirements.explain.v1) ------------------------------


class RequirementNoteOut(_Strict):
    entry_key: str
    explanation: str = Field(max_length=900)
    passage_ids: list[str] = Field(default_factory=list)


class RequirementsExplanationOutput(_Strict):
    notes: list[RequirementNoteOut] = Field(default_factory=list, max_length=20)
    coverage_gaps: list[str] = Field(default_factory=list, max_length=10)


# --- Strategy & Roadmap (strategy_roadmap.plan.v1) ----------------------------------------


class SourceRefOut(_Strict):
    type: Literal["finding", "requirement", "calculation", "competitor", "gap", "goal", "task", "user_instruction", "record"]
    id: str = Field(max_length=120)
    label: str = Field(default="", max_length=200)


class TaskOut(_Strict):
    temp_id: str = Field(max_length=40)
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(default="", max_length=800)
    rationale: str = Field(min_length=5, max_length=600)
    priority: Literal["critical", "high", "medium", "low"]
    priority_reason: str = Field(default="", max_length=300)
    phase: Literal["days_1_30", "days_31_60", "days_61_90"]
    due_start_day: int = Field(ge=1, le=90)
    due_end_day: int = Field(ge=1, le=90)
    effort: str = Field(default="", max_length=120)
    success_criteria: str = Field(min_length=5, max_length=400)
    dependencies: list[str] = Field(default_factory=list, max_length=6)
    source_refs: list[SourceRefOut] = Field(default_factory=list, max_length=6)


class MilestoneOut(_Strict):
    phase: Literal["days_1_30", "days_31_60", "days_61_90"]
    title: str = Field(max_length=200)


class RoadmapOutput(_Strict):
    tasks: list[TaskOut] = Field(default_factory=list, max_length=30)
    milestones: list[MilestoneOut] = Field(default_factory=list, max_length=9)
    review_cadence: str = Field(default="Weekly review", max_length=200)
    metrics: list[str] = Field(default_factory=list, max_length=8)


# --- Follow-up chat (followup.answer.v1) -----------------------------------------------------


class FollowupAnswerOutput(_Strict):
    answer: str = Field(min_length=1, max_length=2500)
    citations: list[str] = Field(default_factory=list, max_length=12)
    follow_up_question: str | None = Field(default=None, max_length=300)
