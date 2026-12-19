"""Curated incubator, DIC, and MSME support-centre directory & deterministic matching (R3)."""

from __future__ import annotations

import json
import math
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from apps.requirements.rules import detect_business_type

SUPPORT_CENTRES_PATH = Path(__file__).resolve().parent / "data" / "support_centres.json"
VALID_ORG_TYPES = {
    "incubator",
    "msme_office",
    "district_industries_centre",
    "entrepreneurship_centre",
}

# Verified reference city centres for straight-line Haversine distance when coordinates are available.
REFERENCE_CITY_COORDS: dict[str, tuple[float, float]] = {
    "kakinada": (16.9891, 82.2475),
    "vijayawada": (16.5062, 80.6480),
    "visakhapatnam": (17.6868, 83.2185),
    "hyderabad": (17.3850, 78.4867),
    "guntur": (16.3067, 80.4365),
    "tirupati": (13.6288, 79.4192),
}


class SupportCentreValidationError(ValueError):
    """Raised when support_centres.json fails validation."""


def validate_support_centres(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise SupportCentreValidationError("Support centres payload must be a JSON object.")
    centres = payload.get("centres")
    if not isinstance(centres, list) or not centres:
        raise SupportCentreValidationError("Support centres directory must contain a non-empty 'centres' list.")

    seen_ids: set[str] = set()
    for idx, centre in enumerate(centres):
        if not isinstance(centre, dict):
            raise SupportCentreValidationError(f"Centre at index {idx} must be an object.")
        cid = (centre.get("centre_id") or "").strip()
        if not cid:
            raise SupportCentreValidationError(f"Centre at index {idx} is missing centre_id.")
        if cid in seen_ids:
            raise SupportCentreValidationError(f"Duplicate centre_id '{cid}'.")
        seen_ids.add(cid)

        if not (centre.get("name") or "").strip():
            raise SupportCentreValidationError(f"Centre '{cid}' is missing name.")
        if centre.get("organisation_type") not in VALID_ORG_TYPES:
            raise SupportCentreValidationError(f"Centre '{cid}' has invalid organisation_type.")
        official_url = (centre.get("official_url") or "").strip()
        if not official_url.startswith("https://"):
            raise SupportCentreValidationError(f"Centre '{cid}' must have an https:// official_url.")
        if not (centre.get("source_title") or "").strip():
            raise SupportCentreValidationError(f"Centre '{cid}' is missing source_title.")
        try:
            date.fromisoformat(str(centre.get("verified_at")))
        except ValueError as exc:
            raise SupportCentreValidationError(f"Centre '{cid}' has invalid verified_at date.") from exc
        if not isinstance(centre.get("services"), list) or not centre["services"]:
            raise SupportCentreValidationError(f"Centre '{cid}' must list at least one service.")
    return payload


@lru_cache(maxsize=4)
def load_support_centres(path: Path = SUPPORT_CENTRES_PATH) -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_support_centres(payload)
    return list(payload["centres"])


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line great-circle distance in kilometres."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def _business_coords(profile: dict[str, Any]) -> tuple[float, float] | None:
    location = profile.get("location") or {}
    lat, lon = location.get("latitude"), location.get("longitude")
    if lat is not None and lon is not None:
        return float(lat), float(lon)
    city = (location.get("city") or "").strip().lower()
    return REFERENCE_CITY_COORDS.get(city)


def match_support_centres(
    business_profile: dict[str, Any] | None,
    business_type: str | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """Rank curated support centres by city, district, state, business type, and distance."""
    profile = business_profile or {}
    location = profile.get("location") or {}
    city = (location.get("city") or "").strip()
    district = (location.get("district") or city).strip()
    state = (location.get("state") or "").strip()
    country = (location.get("country") or "India").strip()
    stage = (profile.get("stage") or (profile.get("classification") or {}).get("stage") or "").lower()
    btype = business_type or detect_business_type(profile)
    b_coords = _business_coords(profile)

    centres = load_support_centres()
    scored: list[tuple[tuple[int, int, int, int, float], dict[str, Any]]] = []

    for c in centres:
        if country and c.get("country") and c["country"].lower() != country.lower():
            continue
        c_city = (c.get("city") or "").strip()
        c_district = (c.get("district") or "").strip()
        c_state = (c.get("state") or "").strip()
        supported = c.get("supported_business_types") or []

        same_city = int(bool(city and c_city and city.lower() == c_city.lower()))
        same_district = int(bool(district and c_district and district.lower() == c_district.lower()))
        same_state = int(bool(state and c_state and state.lower() == c_state.lower()))
        btype_match = int(btype in supported)

        # If state is known and centre belongs to a different state, only include if national/pan-India or nearby
        distance_km: float | None = None
        if b_coords is not None and c.get("latitude") is not None and c.get("longitude") is not None:
            distance_km = haversine_km(b_coords[0], b_coords[1], float(c["latitude"]), float(c["longitude"]))

        reasons: list[str] = []
        if same_city:
            reasons.append(f"Located in {c_city}")
        elif same_district:
            reasons.append(f"Serves {c_district} district")
        elif same_state:
            reasons.append(f"Serves {c_state}")
        elif not c_state:
            reasons.append("Pan-India support network")
        else:
            reasons.append(f"Regional MSME support ({c_state})")

        if btype_match:
            reasons.append(f"supports {btype.replace('_', ' ')}")
        if stage in {"pre_launch", "idea", "early"} and any("subsidy" in s.lower() or "mentorship" in s.lower() or "registration" in s.lower() for s in c["services"]):
            reasons.append("relevant for pre-launch / early-stage setup")

        sort_key = (
            -same_city,
            -same_district,
            -same_state,
            -btype_match,
            distance_km if distance_km is not None else 99999.0,
        )
        scored.append(
            (
                sort_key,
                {
                    "centre_id": c["centre_id"],
                    "name": c["name"],
                    "organisation_type": c["organisation_type"],
                    "address": c["address"],
                    "city": c_city,
                    "district": c_district,
                    "state": c_state,
                    "services": list(c["services"]),
                    "relevance_reason": "; ".join(reasons).capitalize(),
                    "distance_km": distance_km,
                    "official_url": c["official_url"],
                    "source_title": c["source_title"],
                    "contact_url": c.get("contact_url") or c["official_url"],
                    "verified_at": c["verified_at"],
                    "warnings": list(c.get("warnings") or []),
                },
            )
        )

    scored.sort(key=lambda item: item[0])
    return [item[1] for item in scored[:limit]]
