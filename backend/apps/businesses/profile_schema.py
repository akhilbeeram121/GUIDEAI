"""Canonical business profile schema (PRD §11.1, §13.1, FR-004, FR-006).

The working profile is stored as a flat map of *facts*. Each fact keeps its value
and provenance so that unknowns stay unknown and user corrections override
extraction. ``build_canonical`` assembles the nested, schema-validated profile
that agents consume.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field

from apps.common.money import SUPPORTED_CURRENCIES, MoneyError, plain_decimal, to_decimal

PROFILE_SCHEMA_VERSION = "business_profile.v1"

GROUPS: list[tuple[str, str]] = [
    ("activity_products", "Activity and products"),
    ("location", "Location"),
    ("stage_goal", "Stage and goal"),
    ("customers_channels", "Customers and channels"),
    ("budget_currency", "Budget and currency"),
    ("resources_constraints", "Resources and constraints"),
]
GROUP_KEYS = [key for key, _ in GROUPS]

ACTIVITY_OPTIONS = (
    ("food", "Food and beverage"),
    ("retail", "Retail"),
    ("wholesale", "Wholesale"),
    ("manufacturing", "Manufacturing / handmade production"),
    ("services", "Services"),
    ("technology", "Technology"),
    ("distribution", "Distribution"),
    ("other", "Other"),
)
STAGE_OPTIONS = (
    ("idea", "Idea — exploring"),
    ("pre_launch", "Pre-launch — preparing to open"),
    ("new", "New — operating less than a year"),
    ("existing", "Existing — operating for a year or more"),
    ("expanding", "Expanding — adding products, locations or channels"),
)
GOAL_OPTIONS = (
    ("validate_demand", "Validate demand"),
    ("plan_launch", "Plan the launch"),
    ("estimate_costs", "Estimate costs and profitability"),
    ("understand_requirements", "Understand licences and requirements"),
    ("find_customers", "Find customers"),
    ("increase_sales", "Increase sales"),
    ("improve_margins", "Improve margins"),
    ("reduce_costs", "Reduce costs"),
    ("expand", "Expand"),
)
BUSINESS_MODEL_OPTIONS = (
    ("B2C", "B2C — sells to individual consumers"),
    ("B2B", "B2B — sells to businesses"),
    ("D2C", "D2C — brand sells directly to consumers"),
    ("B2B2C", "B2B2C — reaches consumers through business partners"),
    ("marketplace", "Marketplace — connects buyers and sellers"),
    ("subscription", "Subscription"),
    ("franchise", "Franchise"),
)
REVENUE_MODEL_OPTIONS = (
    ("product_sales", "Product sales"),
    ("service_fee", "Service fee"),
    ("subscription", "Subscription"),
    ("commission", "Commission"),
    ("licensing", "Licensing"),
    ("rental", "Rental"),
    ("advertising", "Advertising"),
)
CHANNEL_OPTIONS = (
    ("physical_store", "Physical store / shop"),
    ("own_website", "Own website"),
    ("marketplace", "Online marketplace"),
    ("social_commerce", "Social media (Instagram, Facebook)"),
    ("phone_whatsapp", "Phone / WhatsApp orders"),
    ("delivery_apps", "Food delivery apps"),
    ("dealer_distributor", "Dealers / distributors"),
    ("wholesale_supply", "Bulk supply to businesses"),
    ("direct_sales", "Direct / door-to-door sales"),
    ("events_exhibitions", "Events and exhibitions"),
)
PREMISES_OPTIONS = (
    ("available", "Shop or premises available"),
    ("not_yet", "Looking for premises"),
    ("home_based", "Home-based"),
    ("online_only", "Online only — no premises"),
)
TREND_OPTIONS = (("growing", "Growing"), ("stable", "Stable"), ("declining", "Declining"))

Kind = Literal["text", "enum", "multi_enum", "list", "money", "currency", "int", "number"]


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    group: str
    kind: Kind
    options: tuple[tuple[str, str], ...] = ()
    required_for: tuple[str, ...] = ()
    core: bool = False
    help: str = ""

    @property
    def option_values(self) -> list[str]:
        return [value for value, _ in self.options]


FIELDS: list[FieldDef] = [
    FieldDef("description", "Business idea", "activity_products", "text", help="Short description in your words."),
    FieldDef(
        "activity.primary",
        "Activity",
        "activity_products",
        "enum",
        ACTIVITY_OPTIONS,
        required_for=("all",),
        core=True,
        help="What the business does.",
    ),
    FieldDef("activity.detail", "Business type", "activity_products", "text", help="For example: bakery, salon."),
    FieldDef(
        "products",
        "Products or services",
        "activity_products",
        "list",
        required_for=("market_research", "competitor_intelligence", "financial_feasibility"),
        core=True,
    ),
    FieldDef(
        "location.city",
        "City / town",
        "location",
        "text",
        required_for=("competitor_intelligence", "business_requirements"),
        core=True,
    ),
    FieldDef("location.state", "State / region", "location", "text", required_for=("business_requirements",), core=True),
    FieldDef("location.country", "Country", "location", "text", required_for=("business_requirements",)),
    FieldDef("location.locality", "Area / locality", "location", "text"),
    FieldDef("stage", "Stage", "stage_goal", "enum", STAGE_OPTIONS, core=True),
    FieldDef("goals", "Goals", "stage_goal", "multi_enum", GOAL_OPTIONS, core=True),
    FieldDef("target_customers", "Target customers", "customers_channels", "list", required_for=("market_research",), core=True),
    FieldDef("business_models", "Business model", "customers_channels", "multi_enum", BUSINESS_MODEL_OPTIONS),
    FieldDef("revenue_models", "Revenue model", "customers_channels", "multi_enum", REVENUE_MODEL_OPTIONS),
    FieldDef("sales_channels", "Sales channels", "customers_channels", "multi_enum", CHANNEL_OPTIONS, core=True),
    FieldDef("budget.amount", "Budget", "budget_currency", "money", required_for=("financial_feasibility",), core=True),
    FieldDef(
        "budget.currency",
        "Currency",
        "budget_currency",
        "currency",
        tuple((c, c) for c in SUPPORTED_CURRENCIES),
        core=True,
    ),
    FieldDef("premises.status", "Premises", "resources_constraints", "enum", PREMISES_OPTIONS, core=True),
    FieldDef("premises.size_sqft", "Premises size (sq ft)", "resources_constraints", "number"),
    FieldDef("equipment", "Equipment", "resources_constraints", "text"),
    FieldDef("team.size", "Team size", "resources_constraints", "int", required_for=("business_requirements",), core=True),
    FieldDef("team.roles", "Team roles", "resources_constraints", "list"),
    FieldDef("capacity", "Production / service capacity", "resources_constraints", "text"),
    FieldDef("opening_hours", "Opening hours", "resources_constraints", "text"),
    FieldDef("constraints", "Constraints", "resources_constraints", "list"),
    FieldDef("performance.monthly_sales", "Recent monthly sales", "performance", "money"),
    FieldDef("performance.sales_trend", "Sales trend", "performance", "enum", TREND_OPTIONS),
    FieldDef("performance.issue", "Main problem", "performance", "text"),
]
FIELD_MAP: dict[str, FieldDef] = {f.key: f for f in FIELDS}
CORE_FIELDS = [f.key for f in FIELDS if f.core]


class FactValidationError(ValueError):
    def __init__(self, key: str, message: str):
        super().__init__(message)
        self.key = key
        self.message = message


def normalise_value(key: str, value: Any) -> Any:
    """Validate and normalise a single fact value. Raises FactValidationError."""
    field = FIELD_MAP.get(key)
    if field is None:
        raise FactValidationError(key, "Unknown profile field.")
    if value is None:
        return None
    kind = field.kind
    if kind == "text":
        if not isinstance(value, (str, int, float)):
            raise FactValidationError(key, "Must be text.")
        text = " ".join(str(value).split())
        if not text:
            return None
        if len(text) > 600:
            raise FactValidationError(key, "Must be 600 characters or fewer.")
        return text
    if kind == "enum":
        if value not in field.option_values:
            raise FactValidationError(key, f"Must be one of: {', '.join(field.option_values)}.")
        return value
    if kind == "multi_enum":
        items = value if isinstance(value, list) else [value]
        result: list[str] = []
        for item in items:
            if item not in field.option_values:
                raise FactValidationError(key, f"'{item}' is not a valid option.")
            if item not in result:
                result.append(item)
        return result or None
    if kind == "list":
        items = value if isinstance(value, list) else [value]
        result = []
        for item in items:
            if not isinstance(item, (str, int, float)):
                raise FactValidationError(key, "List items must be text.")
            text = " ".join(str(item).split()).strip(" .,;")
            if not text:
                continue
            if len(text) > 160:
                raise FactValidationError(key, "Each item must be 160 characters or fewer.")
            if text.lower() not in {r.lower() for r in result}:
                result.append(text)
        if len(result) > 25:
            raise FactValidationError(key, "At most 25 items are allowed.")
        return result or None
    if kind in {"money", "number"}:
        try:
            amount = to_decimal(value, field=field.label)
        except MoneyError as exc:
            raise FactValidationError(key, str(exc)) from exc
        if amount < 0:
            raise FactValidationError(key, "Must not be negative.")
        if amount > Decimal("1000000000000"):
            raise FactValidationError(key, "Value is too large.")
        return plain_decimal(amount)
    if kind == "currency":
        code = str(value).upper().strip()
        if code not in SUPPORTED_CURRENCIES:
            raise FactValidationError(key, f"Currency must be one of: {', '.join(SUPPORTED_CURRENCIES)}.")
        return code
    if kind == "int":
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise FactValidationError(key, "Must be a whole number.") from exc
        if number < 0 or number > 100000:
            raise FactValidationError(key, "Must be between 0 and 100000.")
        return number
    raise FactValidationError(key, "Unsupported field type.")  # pragma: no cover


def make_fact(
    value: Any,
    *,
    source: str,
    method: str,
    status: str = "known",
    message_id: str | None = None,
    quote: str | None = None,
    confidence: str = "high",
) -> dict[str, Any]:
    return {
        "value": value,
        "status": status,
        "source": source,
        "method": method,
        "message_id": message_id,
        "quote": (quote or "")[:300] or None,
        "confidence": confidence,
        "updated_at": timezone.now().isoformat(),
    }


def fact_value(facts: dict[str, Any], key: str) -> Any:
    fact = facts.get(key)
    if not fact or fact.get("status") != "known":
        return None
    return fact.get("value")


def is_known(facts: dict[str, Any], key: str) -> bool:
    fact = facts.get(key)
    return bool(fact) and fact.get("status") == "known" and fact.get("value") not in (None, "", [])


def is_unknown(facts: dict[str, Any], key: str) -> bool:
    fact = facts.get(key)
    return bool(fact) and fact.get("status") == "unknown"


def is_answered(facts: dict[str, Any], key: str) -> bool:
    return is_known(facts, key) or is_unknown(facts, key)


# --- Canonical nested profile ------------------------------------------------------------


class Activity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    primary: Literal["food", "retail", "wholesale", "manufacturing", "services", "technology", "distribution", "other"] | None = None
    detail: str | None = None


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity: Activity
    business_models: list[str] = Field(default_factory=list)
    revenue_models: list[str] = Field(default_factory=list)
    sales_channels: list[str] = Field(default_factory=list)


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")
    city: str | None = None
    state: str | None = None
    country: str | None = None
    locality: str | None = None


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Decimal | None = None
    currency: str | None = None


class Premises(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["available", "not_yet", "home_based", "online_only"] | None = None
    size_sqft: Decimal | None = None


class Team(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: int | None = None
    roles: list[str] = Field(default_factory=list)


class Resources(BaseModel):
    model_config = ConfigDict(extra="forbid")
    premises: Premises
    equipment: str | None = None
    team: Team
    capacity: str | None = None
    opening_hours: str | None = None


class Performance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_sales: Decimal | None = None
    sales_trend: Literal["growing", "stable", "declining"] | None = None
    issue: str | None = None


class CanonicalProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["business_profile.v1"] = PROFILE_SCHEMA_VERSION
    description: str | None = None
    classification: Classification
    products: list[str] = Field(default_factory=list)
    location: Location
    stage: Literal["idea", "pre_launch", "new", "existing", "expanding"] | None = None
    goals: list[str] = Field(default_factory=list)
    target_customers: list[str] = Field(default_factory=list)
    budget: Budget
    resources: Resources
    constraints: list[str] = Field(default_factory=list)
    performance: Performance
    unknown_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)


def build_canonical(facts: dict[str, Any]) -> CanonicalProfile:
    v = lambda key: fact_value(facts, key)  # noqa: E731
    profile = CanonicalProfile(
        description=v("description"),
        classification=Classification(
            activity=Activity(primary=v("activity.primary"), detail=v("activity.detail")),
            business_models=v("business_models") or [],
            revenue_models=v("revenue_models") or [],
            sales_channels=v("sales_channels") or [],
        ),
        products=v("products") or [],
        location=Location(
            city=v("location.city"),
            state=v("location.state"),
            country=v("location.country"),
            locality=v("location.locality"),
        ),
        stage=v("stage"),
        goals=v("goals") or [],
        target_customers=v("target_customers") or [],
        budget=Budget(amount=v("budget.amount"), currency=v("budget.currency")),
        resources=Resources(
            premises=Premises(status=v("premises.status"), size_sqft=v("premises.size_sqft")),
            equipment=v("equipment"),
            team=Team(size=v("team.size"), roles=v("team.roles") or []),
            capacity=v("capacity"),
            opening_hours=v("opening_hours"),
        ),
        constraints=v("constraints") or [],
        performance=Performance(
            monthly_sales=v("performance.monthly_sales"),
            sales_trend=v("performance.sales_trend"),
            issue=v("performance.issue"),
        ),
        unknown_fields=sorted(k for k in FIELD_MAP if is_unknown(facts, k)),
        missing_fields=[k for k in CORE_FIELDS if not is_answered(facts, k)],
    )
    return profile


def canonical_dict(facts: dict[str, Any]) -> dict[str, Any]:
    return build_canonical(facts).model_dump(mode="json")


def completeness(facts: dict[str, Any]) -> float:
    if not CORE_FIELDS:
        return 1.0
    known = sum(1 for key in CORE_FIELDS if is_known(facts, key))
    return round(known / len(CORE_FIELDS), 3)


def field_catalog() -> list[dict[str, Any]]:
    return [
        {
            "key": f.key,
            "label": f.label,
            "group": f.group,
            "kind": f.kind,
            "options": [{"value": value, "label": label} for value, label in f.options],
            "core": f.core,
            "required_for": list(f.required_for),
            "help": f.help,
        }
        for f in FIELDS
    ]
