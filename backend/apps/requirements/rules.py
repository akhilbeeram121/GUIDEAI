"""Deterministic applicability rules for reviewed library entries (PRD §15, FR-011).

Each evaluator receives only known facts. When a deciding fact is unknown the
result is "needs confirmation" or "conditional" with the missing fact listed —
never a definitive legal conclusion.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from apps.common.money import format_money

GOODS_ACTIVITIES = {"food", "retail", "manufacturing", "wholesale", "distribution"}
PACKAGED_CHANNELS = {"marketplace", "own_website", "dealer_distributor", "wholesale_supply"}


@dataclass
class FactsView:
    activity: str | None
    activity_detail: str | None
    state: str | None
    city: str | None
    country: str | None
    team_size: int | None
    premises: str | None
    channels: list[str] = field(default_factory=list)
    products: list[str] = field(default_factory=list)
    description: str = ""
    estimated_annual_turnover: Decimal | None = None
    turnover_basis: str = ""

    @classmethod
    def from_profile(cls, profile: dict[str, Any], context: dict[str, Any]) -> FactsView:
        classification = profile.get("classification", {})
        location = profile.get("location", {})
        team = (profile.get("resources") or {}).get("team") or {}
        premises = ((profile.get("resources") or {}).get("premises") or {}).get("status")
        turnover = context.get("estimated_annual_turnover")
        return cls(
            activity=(classification.get("activity") or {}).get("primary"),
            activity_detail=(classification.get("activity") or {}).get("detail"),
            state=location.get("state"),
            city=location.get("city"),
            country=location.get("country"),
            team_size=team.get("size"),
            premises=premises,
            channels=classification.get("sales_channels") or [],
            products=profile.get("products") or [],
            description=profile.get("description") or "",
            estimated_annual_turnover=Decimal(str(turnover)) if turnover not in (None, "") else None,
            turnover_basis=context.get("turnover_basis", ""),
        )


@dataclass
class Evaluation:
    status: str
    reason: str
    next_action: str
    missing_facts: list[str] = field(default_factory=list)
    extra_conditions: list[str] = field(default_factory=list)
    tier: str | None = None


def _turnover_text(view: FactsView) -> str:
    if view.estimated_annual_turnover is None:
        return ""
    return f"{format_money(view.estimated_annual_turnover, 'INR', places=0)} ({view.turnover_basis or 'estimate'})"


def fssai_food_business(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.activity != "food":
        return None
    reg_max = Decimal(str(params.get("registration_max_turnover", 15000000)))
    state_max = Decimal(str(params.get("state_max_turnover", 500000000)))
    tier = None
    missing = []
    if view.estimated_annual_turnover is not None:
        if view.estimated_annual_turnover <= reg_max:
            tier = "Registration"
        elif view.estimated_annual_turnover <= state_max:
            tier = "State licence"
        else:
            tier = "Central licence"
        tier_text = f" Your estimated annual turnover of {_turnover_text(view)} falls in the {tier} band of the cited table."
    else:
        missing.append("Estimated annual turnover")
        tier_text = " The tier (registration, State or Central licence) depends on annual turnover, which is not known yet."
    return Evaluation(
        status="mandatory_verified",
        reason="Your profile describes a food business. Food business operators need an FSSAI registration or licence before operating." + tier_text,
        next_action=f"Apply on FoSCoS for the {tier or 'correct'} {'' if tier else 'tier '}before you start selling food.".replace("  ", " "),
        missing_facts=missing,
        tier=tier,
    )


def gst_registration(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.country not in (None, "India"):
        return None
    supply = "goods" if view.activity in GOODS_ACTIVITIES else "services" if view.activity in {"services", "technology"} else None
    special_goods = set(params.get("special_goods_states", []))
    special_services = set(params.get("special_services_states", []))
    missing = []
    threshold = None
    if supply == "goods":
        threshold = Decimal(str(params["special_goods_threshold"] if view.state in special_goods else params["goods_threshold"]))
    elif supply == "services":
        threshold = Decimal(str(params["special_services_threshold"] if view.state in special_services else params["services_threshold"]))
    if view.state is None:
        missing.append("State (thresholds differ by state)")
    extra = []
    if view.activity == "food":
        extra.append("If you also serve food for consumption on the premises, your supplies may count as mixed supplies with the lower ₹20 lakh threshold — confirm with a tax professional.")
    if set(view.channels) & {"marketplace", "own_website"}:
        extra.append("Selling online or across state borders can trigger compulsory registration irrespective of turnover — confirm before listing on marketplaces.")
    if view.estimated_annual_turnover is None:
        missing.append("Estimated annual turnover")
        reason = "GST registration depends on your annual turnover and type of supply, which are not fully known yet."
        action = "Estimate your annual turnover and check it against the GST threshold for your state."
    elif threshold is None:
        reason = f"Your estimated turnover is {_turnover_text(view)}; the applicable threshold depends on whether you supply goods or services."
        action = "Confirm your type of supply and compare it with the GST threshold."
    elif view.estimated_annual_turnover > threshold:
        reason = (
            f"Your estimated annual turnover of {_turnover_text(view)} is above the {format_money(threshold, 'INR', places=0)} threshold "
            f"for {supply} in your state, so registration is likely required."
        )
        action = "Register on the GST portal before your turnover crosses the threshold, and confirm with a tax professional."
    else:
        reason = (
            f"Your estimated annual turnover of {_turnover_text(view)} is below the {format_money(threshold, 'INR', places=0)} threshold "
            f"for {supply} in your state, so registration may not be required unless a compulsory category applies."
        )
        action = "Track turnover monthly and recheck if you start inter-State sales or e-commerce."
    return Evaluation(status="conditional", reason=reason, next_action=action, missing_facts=missing, extra_conditions=extra)


def udyam_registration(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.country not in (None, "India"):
        return None
    return Evaluation(
        status="recommended",
        reason="Udyam registration is free and voluntary. It records the business as an MSME, which some schemes ask for.",
        next_action="Register on the official Udyam portal once the business entity details are final.",
    )


def _headcount_rule(view: FactsView, threshold: int, label: str) -> Evaluation:
    if view.team_size is None:
        return Evaluation(
            status="needs_confirmation",
            reason=f"{label} depends on the number of employees, which is not known.",
            next_action="Add your team size in the business profile.",
            missing_facts=["Team size"],
        )
    if view.team_size < threshold:
        return Evaluation(
            status="not_applicable",
            reason=f"Your profile lists {view.team_size} people, below the threshold of {threshold}. Reassess if the team grows.",
            next_action=f"Recheck when you plan to employ {threshold} or more people.",
        )
    return Evaluation(
        status="conditional",
        reason=f"Your profile lists {view.team_size} people, which meets the {threshold}-person threshold. Coverage also depends on the type of establishment.",
        next_action="Confirm coverage with the authority and register if covered.",
    )


def epf_coverage(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.country not in (None, "India"):
        return None
    return _headcount_rule(view, int(params.get("threshold", 20)), "EPF coverage")


def esic_coverage(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.country not in (None, "India"):
        return None
    return _headcount_rule(view, int(params.get("threshold", 10)), "ESI coverage")


def legal_metrology_packaged(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.activity in {"services", "technology"}:
        return None
    packaged_hint = bool(set(view.channels) & PACKAGED_CHANNELS) or "packaged" in view.description.lower() or any(
        "pack" in p.lower() for p in view.products
    )
    if packaged_hint:
        return Evaluation(
            status="conditional",
            reason="Your sales channels suggest products may be pre-packaged before sale. If so, labels must carry the mandatory declarations.",
            next_action="Design product labels with the required declarations before selling pre-packaged items.",
        )
    return Evaluation(
        status="conditional",
        reason="Applies only if you sell pre-packaged products. Items packed in front of the customer are not pre-packaged.",
        next_action="Decide whether you will sell pre-packaged items; if yes, prepare compliant labels.",
    )


def ap_shops_establishments(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.state != "Andhra Pradesh":
        return None
    if view.premises in {"available", "not_yet"}:
        reason = "You plan to operate from a shop or commercial premises in Andhra Pradesh, which the Shops and Establishments Act regulates."
    elif view.premises == "home_based":
        reason = "You plan to operate from home. Whether a home-based business needs registration in Andhra Pradesh is not verified."
    elif view.premises == "online_only":
        reason = "You plan to operate online without premises. Applicability to online-only businesses is not verified."
    else:
        reason = "Your premises situation is not known."
    return Evaluation(
        status="needs_confirmation",
        reason=reason + " Confirm the current registration requirement with the AP Labour Department.",
        next_action="Confirm with the AP Labour Department whether your establishment must register.",
        missing_facts=[] if view.premises else ["Premises status"],
    )


def ap_municipal_trade_licence(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.state != "Andhra Pradesh":
        return None
    if view.premises == "online_only":
        return Evaluation(
            status="not_applicable",
            reason="You indicated the business has no premises. Reassess if you open a shop or production unit.",
            next_action="Recheck if you open premises.",
        )
    authority = f"{view.city} municipal corporation" if view.city else "your municipal corporation"
    return Evaluation(
        status="needs_confirmation",
        reason=f"Businesses operating from premises inside municipal limits may need a trade licence. GuidAI has not verified the rules of {authority}.",
        next_action=f"Ask {authority} whether your activity needs a trade licence and what it costs.",
        missing_facts=[] if view.premises else ["Premises status"],
    )


def pmfme_scheme(view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    if view.activity != "food":
        return None
    return Evaluation(
        status="conditional",
        reason="Your food business may fall under the scheme if it qualifies as a micro food processing enterprise. Eligibility and approval are not guaranteed.",
        next_action="Read the PMFME FAQ, check that the scheme is open, and discuss a project loan with your bank.",
        missing_facts=["Whether you process/manufacture food (not only resell)", "Project cost and bank loan plan"],
    )


EVALUATORS: dict[str, Callable[[FactsView, dict[str, Any]], Evaluation | None]] = {
    "fssai_food_business": fssai_food_business,
    "gst_registration": gst_registration,
    "udyam_registration": udyam_registration,
    "epf_coverage": epf_coverage,
    "esic_coverage": esic_coverage,
    "legal_metrology_packaged": legal_metrology_packaged,
    "ap_shops_establishments": ap_shops_establishments,
    "ap_municipal_trade_licence": ap_municipal_trade_licence,
    "pmfme_scheme": pmfme_scheme,
}

STATUS_LABELS = {
    "mandatory_verified": "Mandatory — verified",
    "conditional": "Conditional",
    "recommended": "Recommended",
    "not_applicable": "Not applicable based on current information",
    "needs_confirmation": "Needs confirmation",
}


def evaluate(evaluator: str, view: FactsView, params: dict[str, Any]) -> Evaluation | None:
    func = EVALUATORS.get(evaluator)
    if func is None:
        return Evaluation(
            status="needs_confirmation",
            reason="No rule is available for this entry; confirm with the authority.",
            next_action="Confirm with the issuing authority.",
        )
    return func(view, params)
