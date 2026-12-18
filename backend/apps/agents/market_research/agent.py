"""Agent 2 — Market Research Agent (PRD §11.2, §13.2, FR-008)."""

from __future__ import annotations

import json
from typing import Any

from django.conf import settings

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent, EvidenceItem, MissingInput
from apps.agents.evidence_utils import evidence_from_results, valid_refs
from apps.agents.prompts import prompt_id, system_prompt
from apps.agents.providers.base import BudgetExhausted, ProviderError, QuotaExceeded
from apps.agents.schemas import MarketSynthesisOutput

CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("barrier", ("barrier", "challenge", "rising cost", "costs increased", "prices increased", "price rise", "thin margin", "competition", "regulation", "shortage")),
    ("customer_need", ("prefer", "preference", "customers want", "buyers", "survey", "consumers want", "looking for")),
    ("trend", ("trend", "rising", "growing", "growth", "increasing", "popular", "shift")),
    ("demand_signal", ("demand", "orders", "sales", "consumption", "market size")),
]


class MarketResearchAgent(BaseAgent):
    key = "market_research"
    label = "Market Research"
    schema_version = "market_analysis.v1"
    prompt_version = prompt_id("market_research.synthesis")
    depends_on = ("business_understanding",)
    required_inputs = ("activity", "products or business type", "location (optional, enables local demand signals)")
    missing_data_behavior = (
        "Missing activity → needs_input. No search provider → failed with an explicit unavailable state. "
        "Missing location → national context only, local demand reported as a gap."
    )

    def check_inputs(self, ctx: AgentContext) -> list[MissingInput]:
        activity = (ctx.profile.get("classification", {}).get("activity") or {}).get("primary")
        if not activity:
            return [MissingInput("activity.primary", "What does the business do?", "Market research needs the business activity.")]
        return []

    def queries(self, ctx: AgentContext) -> list[str]:
        profile = ctx.profile
        activity = profile["classification"]["activity"]
        detail = activity.get("detail") or activity.get("primary")
        products = profile.get("products") or []
        location = profile.get("location") or {}
        place = location.get("city") or location.get("state") or location.get("country") or "India"
        queries = [f"{detail} market demand trends {place}"]
        if products:
            queries.append(f"{products[0]} customer demand preferences {location.get('state') or location.get('country') or 'India'}")
        queries.append(f"{detail} small business challenges costs {location.get('country') or 'India'}")
        limit = settings.GUIDAI["SEARCH"]["MAX_QUERIES_PER_MODULE"]
        return queries[:limit]

    def run(self, ctx: AgentContext) -> AgentResult:
        missing = self.check_inputs(ctx)
        if missing:
            return self.result("needs_input", missing_inputs=missing, data={"findings": [], "gaps": ["Business activity is missing."]})

        provider_info: dict[str, Any] = {"search": ctx.search.status(), "llm": ctx.llm.status() if ctx.llm else None}
        if not ctx.search.is_available():
            status = ctx.search.status()
            return self.result(
                "failed",
                error={"code": status.get("reason", "not_configured"), "message": status.get("message", "Search provider unavailable.")},
                data={
                    "findings": [],
                    "segments": self._profile_segments(ctx),
                    "gaps": [
                        "Market research is unavailable: no search provider is configured, so no sourced findings were generated.",
                        "Configure a search provider (see ENVIRONMENT_VARIABLES.md) and retry this module.",
                    ],
                    "limitations": ["No external sources were consulted."],
                    "synthesis": "none",
                },
                provider=provider_info,
            )

        evidence: list[EvidenceItem] = []
        errors: list[dict[str, Any]] = []
        seen: set[str] = set()
        queries = self.queries(ctx)
        count = settings.GUIDAI["SEARCH"]["RESULTS_PER_QUERY"]
        for query in queries:
            try:
                results = ctx.search.search(query, ctx=ctx.call, count=count)
            except (BudgetExhausted, QuotaExceeded) as exc:
                errors.append(exc.as_dict())
                break
            except ProviderError as exc:
                errors.append(exc.as_dict())
                continue
            evidence.extend(evidence_from_results(ctx, results, claim=f"Search: {query}", seen_urls=seen))
        is_demo = any(e.is_demo for e in evidence)

        if not evidence:
            if errors:
                return self.result(
                    "failed",
                    error={"code": errors[-1]["code"], "message": f"Search failed: {errors[-1]['message']}"},
                    data={
                        "findings": [],
                        "segments": self._profile_segments(ctx),
                        "gaps": ["Market sources could not be retrieved, so no market findings are shown. Retry when search is available."],
                        "queries": queries,
                        "synthesis": "none",
                    },
                    provider=provider_info,
                    is_demo=is_demo,
                )
            return self.result(
                "partial",
                data={
                    "findings": [],
                    "segments": self._profile_segments(ctx),
                    "gaps": ["No search results were found. Try a broader description of the business or add local observations manually."],
                    "queries": queries,
                    "synthesis": "none",
                },
                warnings=["No market sources were found."],
                provider=provider_info,
            )

        warnings: list[str] = []
        synthesis = None
        if ctx.llm is not None and ctx.llm.is_available():
            try:
                synthesis = self._synthesise_with_llm(ctx, evidence)
                provider_info["synthesis"] = "llm"
            except ProviderError as exc:
                warnings.append(f"AI synthesis failed ({exc.code}); findings below are direct source excerpts.")
                errors.append(exc.as_dict())
        if synthesis is None:
            synthesis = self._digest(ctx, evidence)
            provider_info["synthesis"] = "source_excerpts"

        location = ctx.profile.get("location") or {}
        local_hits = [e for e in evidence if "(local)" in e.geographic_relevance]
        gaps = list(synthesis["gaps"])
        if location.get("city") and not local_hits:
            gaps.append(f"No local demand data specific to {location['city']} was found in the sources consulted.")
        if not location.get("city"):
            gaps.append("Location is unknown, so only national or general context is shown.")
        if synthesis.get("market_sizing") is None:
            gaps.append("Market size (TAM/SAM/SOM) is omitted because no traceable figures were found.")
        if errors:
            warnings.append(f"{len(errors)} search or synthesis step(s) failed; coverage is partial.")
        data = {
            **synthesis,
            "gaps": list(dict.fromkeys(gaps)),
            "queries": queries,
            "coverage": {"queries_run": len(queries), "sources": len(evidence), "local_sources": len(local_hits)},
            "errors": errors,
        }
        status = "partial" if errors else "completed"
        return self.result(
            status,
            data=data,
            evidence=evidence,
            assumptions=synthesis.get("assumptions", []),
            warnings=warnings,
            provider=provider_info,
            is_demo=is_demo,
        )

    # --- helpers --------------------------------------------------------------------------

    def _profile_segments(self, ctx: AgentContext) -> list[dict[str, Any]]:
        return [
            {"name": customer, "needs": [], "motivations": [], "objections": [], "channels": [], "label": "user_provided", "evidence_ids": []}
            for customer in ctx.profile.get("target_customers") or []
        ]

    def _digest(self, ctx: AgentContext, evidence: list[EvidenceItem]) -> dict[str, Any]:
        findings = []
        for item in evidence:
            text = f"{item.source_title} {item.excerpt}".lower()
            category = "industry_context"
            for name, words in CATEGORY_KEYWORDS:
                if any(word in text for word in words):
                    category = name
                    break
            excerpt = item.excerpt.strip() or item.source_title
            findings.append(
                {
                    "id": ctx.next_ref("F"),
                    "category": category,
                    "statement": f"{item.publisher} reports: {excerpt[:400]}",
                    "label": "fact",
                    "evidence_ids": [item.ref],
                    "confidence": item.confidence,
                    "method": "source_excerpt",
                }
            )
        return {
            "findings": findings,
            "segments": self._profile_segments(ctx),
            "opportunities": [f["id"] for f in findings if f["category"] in {"trend", "demand_signal", "customer_need"}],
            "barriers": [f["id"] for f in findings if f["category"] in {"barrier", "risk"}],
            "market_sizing": None,
            "gaps": ["AI synthesis is not configured: findings are direct source excerpts, not interpreted analysis."],
            "assumptions": [],
            "synthesis": "source_excerpts",
        }

    def _synthesise_with_llm(self, ctx: AgentContext, evidence: list[EvidenceItem]) -> dict[str, Any]:
        sources = [
            {"id": e.ref, "title": e.source_title, "publisher": e.publisher, "excerpt": e.excerpt[:700], "published": e.published_at, "accessed": e.accessed_at[:10]}
            for e in evidence
        ]
        user = json.dumps(
            {
                "business_profile": {
                    "activity": ctx.profile["classification"]["activity"],
                    "products": ctx.profile.get("products"),
                    "location": ctx.profile.get("location"),
                    "target_customers_user_provided": ctx.profile.get("target_customers"),
                    "stage": ctx.profile.get("stage"),
                },
                "research_question": ctx.question or "Market demand, customer segments, trends, opportunities and barriers.",
                "sources": sources,
                "output_schema": MarketSynthesisOutput.model_json_schema(),
            },
            ensure_ascii=False,
        )
        result = ctx.llm.complete_json(
            system=system_prompt("market_research.synthesis"),
            user=user,
            schema=MarketSynthesisOutput,
            schema_name="market_synthesis",
            ctx=ctx.call,
        )
        output: MarketSynthesisOutput = result.data
        allowed = {e.ref for e in evidence}
        findings = []
        dropped = 0
        for finding in output.findings:
            refs = valid_refs(finding.evidence_ids, allowed)
            label = finding.label
            if label in {"fact", "estimate"} and not refs:
                label = "hypothesis"
                dropped += 1
            findings.append(
                {
                    "id": ctx.next_ref("F"),
                    "category": finding.category,
                    "statement": finding.statement,
                    "label": label,
                    "evidence_ids": refs,
                    "confidence": finding.confidence if refs else "low",
                    "method": "llm_synthesis",
                }
            )
        segments = []
        for segment in output.segments:
            refs = valid_refs(segment.evidence_ids, allowed)
            label = segment.label
            if label == "fact" and not refs:
                label = "hypothesis"
            segments.append({**segment.model_dump(), "label": label, "evidence_ids": refs})
        sizing = None
        if output.market_sizing is not None:
            refs = valid_refs(output.market_sizing.evidence_ids, allowed)
            if refs:
                sizing = {**output.market_sizing.model_dump(), "evidence_ids": refs, "illustrative": True}
        gaps = list(output.gaps)
        if dropped:
            gaps.append(f"{dropped} statement(s) without valid citations were relabelled as hypotheses.")
        return {
            "findings": findings,
            "segments": segments or self._profile_segments(ctx),
            "opportunities": [f["id"] for f in findings if f["category"] == "opportunity"],
            "barriers": [f["id"] for f in findings if f["category"] in {"barrier", "risk"}],
            "market_sizing": sizing,
            "gaps": gaps,
            "assumptions": list(output.assumptions),
            "synthesis": "llm",
            "model": result.model,
        }
