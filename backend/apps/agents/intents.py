"""Deterministic intent classification for conversation routing (PRD §12.1–12.2).

Database lookups and deterministic routing are used instead of LLM calls where
possible (PRD §12.4).
"""

from __future__ import annotations

import re
from typing import Any

INTENT_PATTERNS: dict[str, list[str]] = {
    "profile_update": [
        r"\bmy budget is (now|actually)\b", r"\bbudget (is|has) (now|changed)\b", r"\bactually\b", r"\bupdate my\b", r"\bchange my\b",
        r"\bwe (moved|now have)\b", r"\bi now have\b", r"\bnew location\b", r"\bcorrection\b",
    ],
    "diagnosis": [
        r"\bsales (fell|have fallen|dropped|declined|are down|went down|decreased|are falling)\b", r"\bnot selling\b",
        r"\b(do|does)n'?t sell\b", r"\b(do|does) not sell\b", r"\bsells? but\b", r"\bdeclining sales\b", r"\bfewer customers\b",
        r"\blosing customers\b", r"\bno one (buys|is buying)\b",
    ],
    "finance": [
        r"\bprofit", r"\bmargin", r"\bbreak[- ]?even\b", r"\bcontribution\b", r"\bselling price\b", r"\bprice\b",
        r"\bvariable cost", r"\bfixed cost", r"\bcost(s)? per\b", r"\brevenue\b", r"\bunit economics\b", r"\bcash flow\b",
    ],
    "requirements": [
        r"\blicen[cs]e", r"\bregistration", r"\bregister\b", r"\bpermit", r"\bfssai\b", r"\bgst\b", r"\bcompliance\b",
        r"\blegal\b", r"\bscheme", r"\bsubsid", r"\budyam\b", r"\besi\b", r"\besic\b", r"\bepf\b", r"\blabel(l)?ing\b",
    ],
    "competitors": [r"\bcompetitor", r"\bcompare\b", r"\brivals?\b", r"\bnearby (bakeries|shops|stores|businesses|salons|cafes)\b", r"\bother (bakeries|shops|sellers|brands)\b"],
    "market": [r"\bdemand\b", r"\bmarket\b", r"\btrends?\b", r"\bcustomer segments?\b", r"\btarget market\b", r"\bopportunit"],
    "progress": [
        r"\bthis week\b", r"\btoday\b", r"\bwhat should i do\b", r"\bnext (step|action|task)s?\b", r"\btasks? (due|pending|left)\b",
        r"\boverdue\b", r"\bblocked\b", r"\bmy progress\b", r"\bwhat'?s next\b",
    ],
    "roadmap": [r"\bplan\b", r"\broadmap\b", r"\b30[- ]?day", r"\b60[- ]?day", r"\b90[- ]?day", r"\bstrategy\b"],
}
PRIORITY = ["profile_update", "diagnosis", "finance", "requirements", "competitors", "market", "progress", "roadmap"]

ROUTES: dict[str, dict[str, Any]] = {
    "finance": {"modules": ["business_understanding", "financial_feasibility"], "note": "Needs price, variable cost, fixed costs and volume."},
    "market": {"modules": ["business_understanding", "market_research"], "note": "Needs location and source availability."},
    "competitors": {"modules": ["business_understanding", "competitor_intelligence"], "note": "Show coverage and unknown fields."},
    "requirements": {"modules": ["business_understanding", "business_requirements"], "note": "Needs activity and jurisdiction."},
    "roadmap": {"modules": ["strategy_roadmap"], "note": "Reuse saved outputs; check freshness."},
    "diagnosis": {"modules": ["business_understanding", "financial_feasibility", "strategy_roadmap"], "note": "Ask for the actual sales breakdown first."},
    "progress": {"modules": [], "note": "Answered from saved tasks and roadmap (database lookup, no agent call)."},
    "profile_update": {"modules": ["business_understanding"], "note": "Update the draft profile; confirmed versions are kept."},
    "general": {"modules": [], "note": "Answered from saved business context."},
}


def classify_intent(text: str) -> dict[str, Any]:
    lowered = (text or "").lower()
    matched: dict[str, list[str]] = {}
    for intent, patterns in INTENT_PATTERNS.items():
        hits = [p for p in patterns if re.search(p, lowered)]
        if hits:
            matched[intent] = hits
    primary = next((intent for intent in PRIORITY if intent in matched), "general")
    if primary == "profile_update" and "finance" in matched and re.search(r"[₹$]|\brs\.?\s*\d|\d", lowered) and "budget" not in lowered:
        primary = "finance"
    route = ROUTES[primary]
    return {"primary": primary, "intents": [i for i in PRIORITY if i in matched] or ["general"], "matched": matched, "route": route}
