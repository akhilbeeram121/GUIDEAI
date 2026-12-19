"""Agent 3 — Competitor Intelligence Agent (PRD §11.3, §13.3, FR-009).

Competitor facts are recorded only when a source states them. Unknown fields stay
unknown. User-supplied competitors are included and labelled as user-provided.
"""

from __future__ import annotations

import json
import re
from typing import Any

from django.conf import settings

from apps.agents.base_agent import AgentContext, AgentResult, BaseAgent, EvidenceItem, MissingInput
from apps.agents.business_understanding.extractor import CHANNEL_KEYWORDS
from apps.agents.evidence_utils import evidence_from_results, is_directory, normalized, text_supported, valid_refs
from apps.agents.prompts import prompt_id, system_prompt
from apps.agents.providers.base import BudgetExhausted, ProviderError, QuotaExceeded
from apps.agents.schemas import CompetitorOutput
from apps.common.textparse import contains_any, find_money

DIMENSIONS = ["location", "website", "products", "pricing", "channels", "positioning", "target_customers"]
_ITEM_WORD_RE = re.compile(r"([A-Za-z][A-Za-z ]{1,30}?)\s+(?:at|for|priced at|costs?)\s*$", re.IGNORECASE)
_TITLE_SPLIT_RE = re.compile(r"\s+[-|–—:]\s+")


def _clean_name(title: str) -> str:
    title = re.sub(r"^\[Demo\]\s*", "", title).strip()
    return _TITLE_SPLIT_RE.split(title)[0].strip()[:200]


def _plural(detail: str) -> str:
    if detail.endswith("y") and not detail.endswith(("ay", "ey", "oy")):
        return detail[:-1] + "ies"
    return detail if detail.endswith("s") else detail + "s"


class CompetitorIntelligenceAgent(BaseAgent):
    key = "competitor_intelligence"
    label = "Competitor Intelligence"
    schema_version = "competitor_analysis.v1"
    prompt_version = prompt_id("competitor_intelligence.extract")
    depends_on = ("business_understanding",)
    required_inputs = ("activity", "city/town", "products (optional)")
    missing_data_behavior = "Missing location → needs_input (nearby comparison needs a place). No sources → user-supplied competitors only, gaps disclosed."

    def check_inputs(self, ctx: AgentContext) -> list[MissingInput]:
        missing = []
        activity = (ctx.profile.get("classification", {}).get("activity") or {}).get("primary")
        if not activity:
            missing.append(MissingInput("activity.primary", "What does the business do?", "Competitors are found by activity."))
        if not (ctx.profile.get("location") or {}).get("city"):
            missing.append(
                MissingInput("location.city", "Which city or town will the business operate in?", "Nearby competitors can only be compared with a location.")
            )
        return missing

    def run(self, ctx: AgentContext) -> AgentResult:
        user_competitors = [self._user_record(c) for c in ctx.saved.get("user_competitors", [])]
        missing = self.check_inputs(ctx)
        if missing:
            return self.result(
                "needs_input",
                missing_inputs=missing,
                data={"competitors": user_competitors, "comparison": self._comparison(user_competitors), "limitations": ["Location is needed to find nearby competitors."]},
            )
        provider_info: dict[str, Any] = {"search": ctx.search.status(), "llm": ctx.llm.status() if ctx.llm else None}
        if not ctx.search.is_available():
            status = ctx.search.status()
            data = {
                "competitors": user_competitors,
                "comparison": self._comparison(user_competitors),
                "potential_gaps": [],
                "limitations": [
                    "Competitor discovery is unavailable: no search provider is configured. Only competitors you added are shown.",
                ],
                "directory_leads": [],
            }
            if user_competitors:
                return self.result("partial", data=data, warnings=["Search unavailable; showing your saved competitors only."], provider=provider_info)
            return self.result(
                "failed",
                data=data,
                error={"code": status.get("reason", "not_configured"), "message": status.get("message", "Search provider unavailable.")},
                provider=provider_info,
            )

        profile = ctx.profile
        detail = profile["classification"]["activity"].get("detail") or profile["classification"]["activity"]["primary"]
        city = profile["location"]["city"]
        queries = [f"{_plural(detail)} in {city}", f"best {detail} {city} prices menu"]
        queries = queries[: max(1, min(2, settings.GUIDAI["SEARCH"]["MAX_QUERIES_PER_MODULE"]))]
        evidence: list[EvidenceItem] = []
        errors: list[dict[str, Any]] = []
        seen: set[str] = set()
        for query in queries:
            try:
                results = ctx.search.search(query, ctx=ctx.call, count=settings.GUIDAI["SEARCH"]["RESULTS_PER_QUERY"])
            except (BudgetExhausted, QuotaExceeded) as exc:
                errors.append(exc.as_dict())
                break
            except ProviderError as exc:
                errors.append(exc.as_dict())
                continue
            evidence.extend(evidence_from_results(ctx, results, claim=f"Competitor search: {query}", seen_urls=seen))
        is_demo = any(e.is_demo for e in evidence)

        if not evidence:
            data = {
                "competitors": user_competitors,
                "comparison": self._comparison(user_competitors),
                "potential_gaps": [],
                "directory_leads": [],
                "limitations": ["No competitor sources were retrieved. Add competitors you know manually, then retry."],
                "queries": queries,
            }
            if errors and not user_competitors:
                return self.result("failed", data=data, error={"code": errors[-1]["code"], "message": f"Search failed: {errors[-1]['message']}"}, provider=provider_info)
            return self.result("partial", data=data, warnings=["No competitor sources found."], provider=provider_info)

        warnings: list[str] = []
        extracted = None
        if ctx.llm is not None and ctx.llm.is_available():
            try:
                extracted = self._extract_with_llm(ctx, evidence)
                provider_info["extraction"] = "llm"
            except ProviderError as exc:
                warnings.append(f"AI extraction failed ({exc.code}); competitor records use direct source details only.")
                errors.append(exc.as_dict())
        if extracted is None:
            extracted = self._extract_rules(ctx, evidence)
            provider_info["extraction"] = "rules"

        competitors = extracted["competitors"] + user_competitors
        limitations = list(extracted["limitations"])
        limitations.append("Review themes are not collected automatically; they are shown only when a cited source contains them.")
        data = {
            "competitors": competitors,
            "comparison": self._comparison(competitors),
            "potential_gaps": extracted["potential_gaps"],
            "directory_leads": extracted["directory_leads"],
            "limitations": limitations,
            "queries": queries,
            "coverage": {"sources": len(evidence), "competitors_found": len(extracted["competitors"])},
            "errors": errors,
        }
        status = "partial" if errors else "completed"
        return self.result(status, data=data, evidence=evidence, warnings=warnings, provider=provider_info, is_demo=is_demo)

    # --- record builders ---------------------------------------------------------------------

    def _user_record(self, saved: dict[str, Any]) -> dict[str, Any]:
        record = {
            "id": saved.get("id"),
            "name": saved["name"],
            "origin": "user_added",
            "location": saved.get("location") or None,
            "website": saved.get("website") or None,
            "products": [{"text": p, "evidence_id": None, "label": "user_provided"} for p in saved.get("products", [])],
            "prices": saved.get("pricing_evidence", []),
            "channels": [{"text": c, "evidence_id": None, "label": "user_provided"} for c in saved.get("channels", [])],
            "positioning": {"text": saved["positioning"], "evidence_id": None, "label": "user_provided"} if saved.get("positioning") else None,
            "strengths": [],
            "weaknesses": [],
            "evidence_ids": [],
            "notes": saved.get("notes", ""),
        }
        record["unknown_fields"] = self._unknown_fields(record)
        return record

    def _unknown_fields(self, record: dict[str, Any]) -> list[str]:
        unknown = []
        if not record.get("location"):
            unknown.append("location")
        if not record.get("website"):
            unknown.append("website")
        if not record.get("products"):
            unknown.append("products")
        if not record.get("prices"):
            unknown.append("pricing")
        if not record.get("channels"):
            unknown.append("channels")
        if not record.get("positioning"):
            unknown.append("positioning")
        unknown.append("reviews")
        return unknown

    def _extract_rules(self, ctx: AgentContext, evidence: list[EvidenceItem]) -> dict[str, Any]:
        competitors = []
        leads = []
        seen_names: set[str] = set()
        city = ctx.profile["location"]["city"]
        for item in evidence:
            if is_directory(item):
                leads.append({"title": item.source_title, "url": item.url, "evidence_id": item.ref})
                continue
            name = _clean_name(item.source_title)
            if not name or normalized(name) in seen_names:
                continue
            seen_names.add(normalized(name))
            prices = []
            for mention in find_money(item.excerpt):
                if not mention.explicit or mention.currency is None:
                    continue
                prefix = item.excerpt[max(0, mention.start - 40) : mention.start]
                match = _ITEM_WORD_RE.search(prefix)
                tail = item.excerpt[mention.end : mention.end + 20]
                per = re.match(r"\s*(per\s+\w+)", tail)
                price_text = item.excerpt[mention.start : mention.end].strip() + (f" {per.group(1)}" if per else "")
                prices.append(
                    {"item": (match.group(1).strip() if match else "Unspecified item"), "price_text": price_text, "evidence_id": item.ref}
                )
            channels = []
            for channel, words in CHANNEL_KEYWORDS:
                hit = contains_any(item.excerpt, words)
                if hit:
                    channels.append({"text": channel, "evidence_id": item.ref, "label": "sourced"})
            location = city if city.lower() in f"{item.source_title} {item.excerpt}".lower() else None
            record = {
                "id": None,
                "name": name,
                "origin": "discovered",
                "location": location,
                "website": item.url,
                "products": [],
                "prices": prices,
                "channels": channels,
                "positioning": None,
                "strengths": [],
                "weaknesses": [],
                "evidence_ids": [item.ref],
                "source_summary": item.excerpt[:300],
            }
            record["unknown_fields"] = self._unknown_fields(record)
            competitors.append(record)
        limitations = [
            "Competitor names come from source titles; products, positioning and reviews are not inferred without AI extraction.",
        ]
        if leads:
            limitations.append(f"{len(leads)} directory page(s) were found; open them to identify individual competitors and add them manually.")
        return {"competitors": competitors[:10], "potential_gaps": [], "directory_leads": leads, "limitations": limitations}

    def _extract_with_llm(self, ctx: AgentContext, evidence: list[EvidenceItem]) -> dict[str, Any]:
        sources = [{"id": e.ref, "title": e.source_title, "url": e.url, "excerpt": e.excerpt[:700]} for e in evidence]
        user = json.dumps(
            {
                "business": {"activity": ctx.profile["classification"]["activity"], "products": ctx.profile.get("products"), "location": ctx.profile.get("location")},
                "sources": sources,
                "output_schema": CompetitorOutput.model_json_schema(),
            },
            ensure_ascii=False,
        )
        result = ctx.llm.complete_json(
            system=system_prompt("competitor_intelligence.extract"), user=user, schema=CompetitorOutput, schema_name="competitor_extraction", ctx=ctx.call
        )
        output: CompetitorOutput = result.data
        by_ref = {e.ref: e for e in evidence}
        allowed = set(by_ref)
        competitors = []
        rejected = 0
        for comp in output.competitors:
            refs = valid_refs(comp.evidence_ids, allowed)
            support_text = " ".join(f"{by_ref[r].source_title} {by_ref[r].excerpt}" for r in refs)
            if not refs or normalized(comp.name) not in normalized(support_text):
                rejected += 1
                continue

            def keep(items, attr="text"):
                kept = []
                for entry in items:
                    ref = entry.evidence_id
                    if ref in allowed and text_supported(getattr(entry, attr), f"{by_ref[ref].source_title} {by_ref[ref].excerpt}"):
                        kept.append({"text": getattr(entry, attr), "evidence_id": ref, "label": "sourced"})
                return kept

            def _norm_price(value: str) -> str:
                text = normalized(value)
                text = re.sub(r"\b(?:rs\.?|inr|rupees?)\s*", "₹", text)
                return re.sub(r"\s+", "", text).replace("/-", "")

            prices = []
            for price in comp.prices:
                ref = price.evidence_id
                if ref in allowed and (
                    normalized(price.price_text) in normalized(by_ref[ref].excerpt)
                    or _norm_price(price.price_text) in _norm_price(by_ref[ref].excerpt)
                ):
                    prices.append({"item": price.item, "price_text": price.price_text, "evidence_id": ref})
            positioning = None
            if comp.positioning and comp.positioning.evidence_id in allowed and text_supported(comp.positioning.text, by_ref[comp.positioning.evidence_id].excerpt):
                positioning = {"text": comp.positioning.text, "evidence_id": comp.positioning.evidence_id, "label": "sourced"}
            website = comp.website if comp.website and any(comp.website in by_ref[r].url or by_ref[r].url in comp.website for r in refs) else by_ref[refs[0]].url
            record = {
                "id": None,
                "name": comp.name,
                "origin": "discovered",
                "location": comp.location if comp.location and normalized(comp.location) in normalized(support_text) else None,
                "website": website,
                "products": keep(comp.products),
                "prices": prices,
                "channels": keep(comp.channels),
                "positioning": positioning,
                "strengths": keep(comp.strengths),
                "weaknesses": keep(comp.weaknesses),
                "evidence_ids": refs,
            }
            record["unknown_fields"] = self._unknown_fields(record)
            competitors.append(record)
        gaps = []
        for gap in output.potential_gaps:
            gaps.append({"statement": gap.statement, "label": "hypothesis", "evidence_ids": valid_refs(gap.evidence_ids, allowed), "how_to_verify": gap.how_to_verify})
        limitations = list(output.limitations)
        if rejected:
            limitations.append(f"{rejected} suggested competitor(s) were discarded because no cited source named them.")
        leads = [{"title": e.source_title, "url": e.url, "evidence_id": e.ref} for e in evidence if is_directory(e)]
        return {"competitors": competitors, "potential_gaps": gaps, "directory_leads": leads, "limitations": limitations}

    def _comparison(self, competitors: list[dict[str, Any]]) -> dict[str, Any]:
        rows = []
        for comp in competitors:
            rows.append(
                {
                    "name": comp["name"],
                    "origin": comp["origin"],
                    "location": comp.get("location") or "Unknown",
                    "website": comp.get("website") or "Unknown",
                    "products": ", ".join(p["text"] for p in comp.get("products", [])) or "Unknown",
                    "pricing": "; ".join(f"{p['item']}: {p['price_text']}" for p in comp.get("prices", [])) or "Unknown",
                    "channels": ", ".join(c["text"] for c in comp.get("channels", [])) or "Unknown",
                    "positioning": (comp.get("positioning") or {}).get("text") or "Unknown",
                    "evidence_ids": comp.get("evidence_ids", []),
                }
            )
        return {"dimensions": DIMENSIONS, "rows": rows}
