"""Deterministic applicability rules for reviewed library entries (PRD §15, FR-011).

Each evaluator receives only known facts. When a deciding fact is unknown the
result is "needs confirmation" or "conditional" with the missing fact listed —
never a definitive legal conclusion.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from apps.common.money import format_money

COMPLIANCE_RULES_PATH = Path(__file__).resolve().parent / "data" / "compliance_rules.json"

SUPPORTED_BUSINESS_TYPES = (
    "food_business",
    "retail_shop",
    "manufacturing",
    "ecommerce_d2c",
    "professional_services",
    "salon_personal_care",
    "wholesale_distribution",
    "transport_logistics",
)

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


class RulesValidationError(ValueError):
    """Raised when the compliance rules library fails schema or source validation."""


def validate_compliance_rules(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate structure, uniqueness, official URLs, verification dates, and coverage."""
    if not isinstance(payload, dict):
        raise RulesValidationError("Compliance rules payload must be a JSON object.")
    btypes = payload.get("business_types")
    if not isinstance(btypes, list) or len(btypes) < 8:
        raise RulesValidationError("Compliance rules library must define at least 8 business_types.")
    btype_keys = {bt.get("key") for bt in btypes if isinstance(bt, dict) and bt.get("key")}
    if len(btype_keys) < 8:
        raise RulesValidationError("Compliance rules library must have at least 8 unique business_type keys.")

    rules = payload.get("rules")
    if not isinstance(rules, list) or not rules:
        raise RulesValidationError("Compliance rules library must contain a non-empty 'rules' list.")

    seen_ids: set[str] = set()
    covered_btypes: set[str] = set()
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise RulesValidationError(f"Rule at index {idx} must be an object.")
        rid = (rule.get("requirement_id") or "").strip()
        if not rid:
            raise RulesValidationError(f"Rule at index {idx} is missing requirement_id.")
        if rid in seen_ids:
            raise RulesValidationError(f"Duplicate requirement_id '{rid}'.")
        seen_ids.add(rid)

        for req_field in ("name", "business_types", "documents", "fee", "typical_time", "official_url", "verified_at", "next_action"):
            if req_field not in rule:
                raise RulesValidationError(f"Rule '{rid}' is missing required field '{req_field}'.")

        official_url = (rule.get("official_url") or "").strip()
        if not official_url.startswith("https://"):
            raise RulesValidationError(f"Rule '{rid}' must have an https:// official_url.")

        try:
            date.fromisoformat(str(rule["verified_at"]))
        except ValueError as exc:
            raise RulesValidationError(f"Rule '{rid}' has invalid ISO verified_at date: {rule['verified_at']}") from exc

        rule_btypes = rule.get("business_types") or []
        if not isinstance(rule_btypes, list) or not rule_btypes:
            raise RulesValidationError(f"Rule '{rid}' must specify at least one business_type.")
        covered_btypes.update(rule_btypes)

        fee = rule.get("fee") or {}
        if fee.get("status") not in {"verified", "variable", "not_verified"}:
            raise RulesValidationError(f"Rule '{rid}' has invalid fee.status.")
        ttime = rule.get("typical_time") or {}
        if ttime.get("status") not in {"verified", "variable", "not_verified"}:
            raise RulesValidationError(f"Rule '{rid}' has invalid typical_time.status.")

    if len(covered_btypes) < 8:
        raise RulesValidationError("Compliance rules must cover at least 8 business types.")
    return payload


@lru_cache(maxsize=4)
def load_compliance_rules(path: Path = COMPLIANCE_RULES_PATH) -> dict[str, Any]:
    """Load and validate the compliance rules JSON library."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_compliance_rules(payload)


def detect_business_type(business_profile: dict[str, Any] | None) -> str:
    """Infer a supported business_type from a canonical business profile without inventing facts."""
    profile = business_profile or {}
    if profile.get("business_type") in SUPPORTED_BUSINESS_TYPES:
        return profile["business_type"]
    classification = profile.get("classification") or {}
    activity_obj = classification.get("activity") or {}
    primary = (activity_obj.get("primary") or "").lower()
    detail = (activity_obj.get("detail") or "").lower()
    desc = (profile.get("description") or "").lower()
    channels = set(classification.get("sales_channels") or [])
    combined = f"{primary} {detail} {desc}"

    if primary == "food" or any(w in combined for w in ("bakery", "cafe", "restaurant", "food", "catering", "sweet")):
        return "food_business"
    if primary == "manufacturing" or any(w in combined for w in ("manufactur", "factory", "production")):
        return "manufacturing"
    if primary == "wholesale" or any(w in combined for w in ("wholesale", "distribut")):
        return "wholesale_distribution"
    if "transport" in combined or "logistics" in combined or "courier" in combined or "delivery" in combined:
        return "transport_logistics"
    if "salon" in combined or "spa" in combined or "beauty" in combined or "barber" in combined:
        return "salon_personal_care"
    if channels & {"marketplace", "own_website"} and primary in {"", "retail", "ecommerce", "d2c"}:
        return "ecommerce_d2c"
    if primary in {"services", "technology"} or any(w in combined for w in ("consult", "agency", "software", "clinic", "tutor")):
        return "professional_services"
    if primary == "retail" or "shop" in combined or "store" in combined:
        return "retail_shop"
    return "retail_shop"


def _extract_profile_facts(
    business_profile: dict[str, Any] | None,
    business_type: str | None,
    jurisdiction: dict[str, Any] | None,
) -> dict[str, Any]:
    profile = business_profile or {}
    classification = profile.get("classification") or {}
    location = dict(profile.get("location") or {})
    if jurisdiction:
        for k in ("country", "state", "city", "local_authority"):
            if jurisdiction.get(k):
                location[k] = jurisdiction[k]
    team = (profile.get("resources") or {}).get("team") or {}
    premises = ((profile.get("resources") or {}).get("premises") or {}).get("status") or profile.get("premises")
    channels = list(classification.get("sales_channels") or profile.get("channels") or [])

    turnover_raw = (
        profile.get("estimated_annual_turnover")
        or (profile.get("performance") or {}).get("estimated_annual_turnover")
    )
    if turnover_raw is None and (profile.get("performance") or {}).get("monthly_sales") not in (None, ""):
        turnover_raw = Decimal(str(profile["performance"]["monthly_sales"])) * 12

    turnover = Decimal(str(turnover_raw)) if turnover_raw not in (None, "") else None
    workforce = profile.get("workforce") if profile.get("workforce") is not None else team.get("size")
    if workforce is not None:
        workforce = int(workforce)

    btype = business_type if business_type in SUPPORTED_BUSINESS_TYPES else detect_business_type(profile)
    food_handling = profile.get("food_handling")
    if food_handling is None:
        food_handling = btype == "food_business" or (classification.get("activity") or {}).get("primary") == "food"

    ecommerce_sales = profile.get("ecommerce_sales")
    if ecommerce_sales is None:
        ecommerce_sales = btype == "ecommerce_d2c" or bool(set(channels) & {"marketplace", "own_website"})

    interstate_sales = profile.get("interstate_sales")
    manufacturing_activity = profile.get("manufacturing_activity")
    if manufacturing_activity is None:
        manufacturing_activity = btype == "manufacturing"

    return {
        "business_type": btype,
        "activity": (classification.get("activity") or {}).get("primary") or profile.get("activity"),
        "turnover": turnover,
        "country": location.get("country") or "India",
        "state": location.get("state"),
        "city": location.get("city"),
        "local_authority": location.get("local_authority") or location.get("city"),
        "workforce": workforce,
        "premises": premises,
        "food_handling": bool(food_handling),
        "interstate_sales": interstate_sales,
        "ecommerce_sales": bool(ecommerce_sales),
        "manufacturing_activity": bool(manufacturing_activity),
        "legal_constitution": profile.get("legal_constitution"),
        "channels": channels,
        "products": list(profile.get("products") or []),
        "description": profile.get("description") or "",
    }


def _evaluate_rule_record(rule: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    rid = rule["requirement_id"]
    btype = facts["business_type"]
    state = facts["state"]
    city = facts["city"]
    country = facts["country"]
    turnover: Decimal | None = facts["turnover"]
    workforce: int | None = facts["workforce"]
    premises: str | None = facts["premises"]

    status = rule["applicability"]
    reason = rule["reason"]
    conditions = list(rule.get("conditions") or [])
    missing_info: list[str] = []
    next_action = rule["next_action"]
    warnings = list(rule.get("warnings") or [])

    if country and country != "India":
        return {
            "requirement_id": rid,
            "name": rule["name"],
            "status": "needs_confirmation",
            "reason": f"GuidAI's verified rules cover India; applicability in {country} is not verified.",
            "conditions": conditions,
            "missing_information": ["Country-specific compliance rules"],
            "documents": list(rule.get("documents") or []),
            "fee": dict(rule["fee"]),
            "typical_time": dict(rule["typical_time"]),
            "steps": list(rule.get("steps") or []),
            "official_url": rule["official_url"],
            "source_title": rule["source_title"],
            "verified_at": rule["verified_at"],
            "next_action": "Confirm local compliance requirements with the relevant authority.",
            "warnings": warnings,
            "jurisdiction": {"country": country, "state": state, "local_authority": facts["local_authority"]},
            "business_types": list(rule["business_types"]),
        }

    if rid == "fssai-registration":
        if not facts["food_handling"] and btype != "food_business":
            status = "not_applicable"
            reason = "FSSAI registration applies only to businesses handling, manufacturing, storing, or selling food."
            next_action = "No FSSAI action required unless you begin handling or selling food products."
        else:
            status = "mandatory"
            if turnover is None:
                missing_info.append("Estimated annual turnover")
                reason = (
                    "Food business operators must obtain FSSAI registration or a licence before operating. "
                    "Your exact tier (Registration vs State/Central licence) depends on annual turnover, which is not known yet."
                )
            elif turnover <= Decimal("15000000"):
                reason = f"Mandatory for food businesses. Estimated annual turnover ({format_money(turnover, 'INR', places=0)}) falls in the FSSAI Registration band (up to ₹1.5 crore)."
                next_action = "Apply on FoSCoS for basic FSSAI Registration before opening."
            elif turnover <= Decimal("500000000"):
                reason = f"Mandatory for food businesses. Estimated annual turnover ({format_money(turnover, 'INR', places=0)}) falls in the FSSAI State Licence band."
                next_action = "Apply on FoSCoS for an FSSAI State Licence before opening."
            else:
                reason = f"Mandatory for food businesses. Estimated annual turnover ({format_money(turnover, 'INR', places=0)}) falls in the FSSAI Central Licence band."
                next_action = "Apply on FoSCoS for an FSSAI Central Licence before opening."

    elif rid == "gst-registration":
        is_goods = btype in {"food_business", "retail_shop", "manufacturing", "ecommerce_d2c", "wholesale_distribution"}
        special_goods = {"Arunachal Pradesh", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Puducherry", "Sikkim", "Telangana", "Tripura", "Uttarakhand"}
        special_services = {"Manipur", "Mizoram", "Nagaland", "Tripura"}
        if not state:
            missing_info.append("State (GST thresholds vary by state)")
        if turnover is None:
            missing_info.append("Estimated annual turnover")
        if facts["interstate_sales"] is None:
            missing_info.append("Whether you will make inter-State sales")

        if facts["interstate_sales"] is True:
            status = "conditional"
            reason = "Inter-State taxable supply of goods generally triggers compulsory GST registration irrespective of turnover."
            next_action = "Confirm compulsory GST registration on gst.gov.in before making inter-State supplies."
        elif turnover is None:
            status = "conditional"
            reason = "GST registration depends on annual turnover, state threshold, and whether you sell inter-State or via e-commerce."
        else:
            threshold = Decimal("4000000" if is_goods else "2000000")
            if is_goods and state in special_goods:
                threshold = Decimal("2000000")
            elif not is_goods and state in special_services:
                threshold = Decimal("1000000")
            if turnover > threshold:
                status = "mandatory"
                reason = f"Estimated annual turnover ({format_money(turnover, 'INR', places=0)}) exceeds the {format_money(threshold, 'INR', places=0)} GST threshold."
                next_action = "Register on gst.gov.in before your turnover crosses the threshold."
            else:
                status = "conditional"
                reason = (
                    f"Estimated annual turnover ({format_money(turnover, 'INR', places=0)}) is below the {format_money(threshold, 'INR', places=0)} threshold, "
                    "so GST may not be required unless compulsory e-commerce or inter-State rules apply."
                )
                next_action = "Track monthly turnover and recheck if you start inter-State or marketplace sales."

    elif rid == "udyam-registration":
        status = "recommended"
        if not facts["legal_constitution"]:
            missing_info.append("Legal constitution (e.g., proprietorship, partnership, Pvt Ltd)")

    elif rid == "local-trade-licence":
        if premises == "online_only":
            status = "not_applicable"
            reason = "You operate online without physical premises; recheck if you open a shop, kitchen, or warehouse."
            next_action = "Recheck with the municipal authority if you lease or open physical premises."
        else:
            if not state:
                missing_info.append("State")
            if not city:
                missing_info.append("City / municipal local authority")
            if not premises:
                missing_info.append("Premises status")
            status = "needs_confirmation"
            if state and city:
                reason = (
                    f"Businesses operating from physical premises in {city}, {state} may require a municipal trade licence. "
                    "Exact category and fee schedules must be confirmed with the local municipal corporation."
                )
                next_action = f"Confirm trade licence applicability and fees with the {city} municipal corporation."
            else:
                reason = "Local trade licence applicability depends on your state, city/local authority, and premises status."
                next_action = "Provide your city and premises status, then confirm with the local municipal authority."

    elif rid == "shops-establishments":
        if not state:
            missing_info.append("State")
        if not premises:
            missing_info.append("Premises status")
        status = "needs_confirmation"
        if not state:
            reason = "Shops and Establishments registration is governed by state law; state is currently unknown."
        elif premises == "online_only":
            reason = f"You operate online without commercial premises in {state}; confirm with the {state} Labour Department whether registration applies."
        elif premises == "home_based":
            reason = f"You operate from home in {state}; confirm with the {state} Labour Department whether home-based operations must register."
        else:
            reason = f"Commercial shops and establishments in {state} are regulated under the state Shops and Establishments Act. Confirm current registration thresholds with the {state} Labour Department."

    elif rid == "epf-registration":
        if workforce is None:
            status = "needs_confirmation"
            missing_info.append("Workforce size")
            reason = "EPF registration depends on workforce size (20+ employees threshold), which is currently unknown."
        elif workforce < 20:
            status = "not_applicable"
            reason = f"Workforce size is {workforce}, below the 20-employee statutory EPF threshold."
            next_action = "Reassess EPF applicability if your team reaches 20 or more employees."
        else:
            status = "mandatory"
            reason = f"Workforce size is {workforce}, meeting the 20-employee EPF coverage threshold."

    elif rid == "esic-registration":
        if workforce is None:
            status = "needs_confirmation"
            missing_info.append("Workforce size")
            reason = "ESIC registration depends on workforce size (10+ employees threshold) and local implementation, which is currently unknown."
        elif workforce < 10:
            status = "not_applicable"
            reason = f"Workforce size is {workforce}, below the 10-employee ESIC threshold."
            next_action = "Reassess ESIC applicability if your team reaches 10 or more employees."
        else:
            status = "conditional"
            reason = f"Workforce size is {workforce}, meeting the 10-employee ESIC threshold (subject to area implementation and wage limits)."

    elif rid == "legal-metrology-packaged":
        if btype in {"professional_services", "salon_personal_care", "transport_logistics"}:
            status = "not_applicable"
            reason = "Legal Metrology Packaged Commodities declarations do not apply to pure service businesses."
            next_action = "No action needed unless you begin selling pre-packaged goods."
        else:
            status = "conditional"

    fee = dict(rule["fee"])
    if fee.get("status") != "verified" and not fee.get("notes"):
        fee["notes"] = "Confirm with the relevant authority."
    ttime = dict(rule["typical_time"])
    if ttime.get("status") != "verified" and not ttime.get("notes"):
        ttime["notes"] = "Typical time not verified."

    return {
        "requirement_id": rid,
        "name": rule["name"],
        "status": status,
        "reason": reason,
        "conditions": conditions,
        "missing_information": missing_info,
        "documents": list(rule.get("documents") or []),
        "fee": fee,
        "typical_time": ttime,
        "steps": list(rule.get("steps") or []),
        "official_url": rule["official_url"],
        "source_title": rule["source_title"],
        "verified_at": rule["verified_at"],
        "next_action": next_action,
        "warnings": warnings,
        "jurisdiction": {
            "country": country or "India",
            "state": state,
            "local_authority": facts["local_authority"],
        },
        "business_types": list(rule["business_types"]),
    }


def get_requirements(
    business_profile: dict[str, Any] | None,
    business_type: str | None = None,
    jurisdiction: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Deterministic compliance matcher over the validated JSON rules library."""
    library = load_compliance_rules()
    facts = _extract_profile_facts(business_profile, business_type, jurisdiction)
    btype = facts["business_type"]

    results: list[dict[str, Any]] = []
    for rule in library["rules"]:
        # Include FSSAI even for non-food if explicitly checking, or evaluate all rules where btype matches
        # plus fssai-registration (marked not_applicable for non-food) so callers can verify non-food doesn't get mandatory FSSAI.
        if btype in rule["business_types"] or rule["requirement_id"] == "fssai-registration":
            results.append(_evaluate_rule_record(rule, facts))

    order = {"mandatory": 0, "needs_confirmation": 1, "conditional": 2, "recommended": 3, "not_applicable": 4}
    results.sort(key=lambda r: order.get(r["status"], 9))
    return results
