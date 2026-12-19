"""Rule-based fact extractor for the Business Understanding Agent.

This deterministic parser runs on every message. It extracts only facts the
user literally stated (each candidate carries the supporting quote). When an LLM
is configured, its validated candidates are merged on top (see ``agent.py``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from apps.agents.business_understanding.gazetteer import CITIES, COUNTRIES, state_lookup
from apps.common.money import plain_decimal
from apps.common.textparse import contains_any, find_money, parse_count, sentence_around, split_list

UNKNOWN_RE = re.compile(
    r"^\s*(?:i\s*(?:don'?t|do not|dont)\s*know|not\s+sure|unsure|no\s+idea|unknown|skip|later|n/?a|"
    r"not\s+(?:yet\s+)?decided|haven'?t\s+decided|not\s+yet|none\s+yet|can'?t\s+say|prefer\s+not\s+to\s+say)\b",
    re.IGNORECASE,
)
NONE_RE = re.compile(r"^\s*(?:none|nothing|no\s+constraints?|no\s+limitations?|nope|no)\s*[.!]?\s*$", re.IGNORECASE)
CORRECTION_RE = re.compile(
    r"\b(?:actually|correction|to correct|i meant|change (?:my|the)|update (?:my|the)|instead of|not .{1,30} but|"
    r"now (?:it'?s|it is|my)|revised|new budget)\b",
    re.IGNORECASE,
)

ACTIVITY_TAXONOMY: list[tuple[str, str, tuple[str, ...]]] = [
    ("food", "bakery", ("bakery", "bakeries", "bakehouse", "baking", "bake shop", "cake shop", "patisserie")),
    ("food", "cloud kitchen", ("cloud kitchen", "tiffin service", "tiffin", "meal delivery", "home kitchen")),
    ("food", "restaurant", ("restaurant", "dhaba", "eatery", "diner", "biryani point", "fast food")),
    ("food", "cafe", ("cafe", "café", "coffee shop", "tea stall", "chai stall", "juice bar")),
    ("food", "catering", ("catering", "caterer")),
    ("food", "sweet shop", ("sweet shop", "mithai", "sweets shop")),
    ("food", "food processing", ("pickles", "food processing", "masala", "spice powders", "snacks manufacturing")),
    ("manufacturing", "handmade products", ("handmade", "hand-made", "handcrafted", "crafts", "craft", "candles", "pottery", "crochet", "embroidery", "artisan")),
    ("services", "salon", ("salon", "beauty parlour", "beauty parlor", "spa", "barber")),
    ("services", "tutoring", ("tuition", "tutoring", "coaching centre", "coaching center", "coaching classes")),
    ("services", "repair services", ("repair", "servicing", "maintenance services")),
    ("services", "consulting", ("consulting", "consultancy", "marketing agency", "design studio", "agency")),
    ("services", "cleaning services", ("cleaning service", "laundry", "dry cleaning")),
    ("services", "fitness", ("gym", "fitness studio", "yoga studio")),
    ("services", "service business", ("service business", "services business", "photography", "event management", "travel agency", "clinic")),
    ("technology", "software", ("software", "saas", "app development", "mobile app", "it services", "web development")),
    ("wholesale", "wholesale", ("wholesale", "wholesaler")),
    ("distribution", "distribution", ("distributor", "distribution business", "dealership")),
    ("manufacturing", "manufacturing", ("manufacturing", "manufacture", "factory", "production unit")),
    ("retail", "online store", ("d2c", "direct to consumer", "direct-to-consumer", "online store", "online seller", "e-commerce", "ecommerce", "sell online", "online brand")),
    ("retail", "retail shop", ("retail", "kirana", "grocery", "supermarket", "boutique", "general store")),
    ("food", "food business", ("food business", "ice cream", "juice", "food", "snacks", "tea stall")),
]

FOOD_PRODUCT_WORDS = (
    "bread", "breads", "cake", "cakes", "puffs", "puff", "cookies", "biscuits", "pastries", "pastry", "buns",
    "rusk", "croissants", "donuts", "muffins", "brownies", "pizza", "sandwiches", "snacks", "sweets", "coffee", "tea",
)

STAGE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("expanding", ("expand", "expansion", "second branch", "new branch", "another outlet", "open another", "scale up")),
    ("pre_launch", ("about to open", "about to launch", "pre-launch", "prelaunch", "pre launch", "setting up", "going to open",
                    "plan to open", "planning to open", "opening soon", "launching soon", "preparing to open", "preparing to launch", "will open")),
    ("new", ("just started", "recently started", "recently opened", "opened last", "started last", "new business",
             "few months old", "started this year", "launched recently")),
    ("existing", ("running for", "have been running", "been in business", "existing business", "established business",
                  "years old", "operating for", "been operating", "we have been selling", "i have been selling", "running a")),
    ("idea", ("just an idea", "only an idea", "idea stage", "thinking of starting", "thinking about starting", "exploring the idea",
              "considering starting", "still exploring")),
]

GOAL_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("validate_demand", ("demand", "validate", "test the idea", "is there a market", "market research")),
    ("plan_launch", ("launch", "opening plan", "open the shop", "set up the", "setup plan", "start the business", "get started")),
    ("estimate_costs", ("cost", "costs", "profit", "profitability", "pricing", "break-even", "break even", "investment needed")),
    ("understand_requirements", ("licence", "license", "licences", "licenses", "registration", "permits", "permit", "legal", "compliance", "fssai", "gst")),
    ("find_customers", ("find customers", "get customers", "more customers", "marketing", "reach customers", "attract customers")),
    ("increase_sales", ("increase sales", "more sales", "grow sales", "boost sales", "improve sales", "sales fell", "sales have fallen", "declining sales", "sales dropped")),
    ("improve_margins", ("margin", "margins")),
    ("reduce_costs", ("reduce costs", "cut costs", "lower costs", "reduce expenses")),
    ("expand", ("expand", "expansion", "second branch", "new branch")),
]
GOAL_CONTEXT = ("goal", "want to", "need to", "looking to", "help", "aim", "focus", "priority", "would like", "plan to")

CUSTOMER_SEGMENTS: tuple[str, ...] = (
    "college students", "students", "office workers", "office-goers", "office goers", "working professionals", "professionals",
    "families", "children", "kids", "working women", "women", "men", "youth", "senior citizens", "tourists", "local residents",
    "residents", "health-conscious people", "health conscious people", "gift buyers", "event planners", "wedding planners",
    "parents", "hostels", "cafes", "restaurants", "hotels", "offices", "corporates", "corporate clients", "schools", "colleges",
    "retailers", "shops", "small businesses", "businesses", "wholesalers", "hospitals", "caterers", "homemakers",
)
BUSINESS_SEGMENTS = {"hostels", "cafes", "restaurants", "hotels", "offices", "corporates", "corporate clients", "schools",
                     "colleges", "retailers", "shops", "small businesses", "businesses", "wholesalers", "hospitals", "caterers", "event planners", "wedding planners"}

CHANNEL_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("marketplace", ("amazon", "flipkart", "meesho", "etsy", "myntra", "nykaa", "marketplace", "marketplaces")),
    ("social_commerce", ("instagram", "facebook", "social media", "youtube", "insta")),
    ("phone_whatsapp", ("whatsapp", "phone orders", "phone order", "telephone orders")),
    ("delivery_apps", ("swiggy", "zomato", "delivery apps", "delivery app", "food delivery")),
    ("own_website", ("own website", "my website", "our website", "website", "web store", "online store")),
    ("dealer_distributor", ("dealers", "distributors", "resellers")),
    ("wholesale_supply", ("bulk orders", "bulk supply", "supply to", "wholesale orders")),
    ("direct_sales", ("door to door", "door-to-door", "direct sales")),
    ("events_exhibitions", ("exhibitions", "exhibition", "fairs", "pop-up", "flea market", "melas")),
    ("physical_store", ("walk-in", "walk in", "counter sales", "storefront", "from my shop", "from the shop", "at my shop", "in my shop",
                        "at the shop", "through the shop", "our shop", "my store", "the store", "outlet", "retail counter")),
]

PREMISES_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("not_yet", ("looking for a shop", "looking for premises", "need a shop", "searching for a shop", "no shop yet",
                 "don't have a shop", "do not have a shop", "dont have a shop", "looking for a place", "need premises")),
    ("online_only", ("online only", "only online", "no physical store", "no physical shop")),
    ("home_based", ("from home", "home-based", "home based", "at home", "my home kitchen", "home kitchen")),
    ("available", ("have a shop", "have a store", "own shop", "own a shop", "rented shop", "shop available", "access to a shop",
                   "have premises", "have a space", "have an outlet", "got a shop", "shop is ready", "have a rented", "have a small shop",
                   "have a commercial space", "shop on rent", "have a unit", "have a workshop")),
]

ROLE_WORDS = (
    "chefs", "chef", "bakers", "baker", "employees", "employee", "staff", "workers", "worker", "helpers", "helper", "cooks", "cook",
    "assistants", "assistant", "stylists", "stylist", "tailors", "tailor", "artisans", "artisan", "salespeople", "salesmen",
    "partners", "partner", "people", "persons", "team members", "delivery boys", "delivery staff", "technicians", "technician",
)
_ROLE_RE = re.compile(
    r"\b(?P<count>\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|a couple of)\s+(?:full[- ]time\s+|part[- ]time\s+|experienced\s+|skilled\s+)?"
    r"(?P<role>" + "|".join(sorted((re.escape(r) for r in ROLE_WORDS), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_TEAM_OF_RE = re.compile(r"\bteam of (?P<count>\d+|two|three|four|five|six|seven|eight|nine|ten)\b", re.IGNORECASE)
_SOLO_RE = re.compile(r"\b(?:just me|only me|by myself|on my own|alone|solo)\b", re.IGNORECASE)
_PAIR_RE = re.compile(r"\b(?:me and my (?:wife|husband|brother|sister|friend|partner|mother|father|son|daughter))\b", re.IGNORECASE)
_SIZE_RE = re.compile(r"(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?:sq\.?\s*ft\.?|square\s*feet|sqft|sft|sq\.?\s*feet)", re.IGNORECASE)
_CAPACITY_RE = re.compile(
    r"\b\d[\d,]*\s+(?:loaves|cakes|units|pieces|orders|customers|kg|plates|meals|items|products|clients|appointments|cups|packets|boxes)"
    r"\s+(?:a|per|each|every)\s+(?:day|week|month|hour)\b",
    re.IGNORECASE,
)
_HOURS_RE = re.compile(
    r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?\s*(?:to|-|–|till|until)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)\b"
    r"|\b24\s*(?:hours|x\s*7|/7)\b",
    re.IGNORECASE,
)
_EQUIPMENT_WORDS = ("oven", "ovens", "equipment", "machine", "machines", "mixer", "fridge", "refrigerator", "display counter", "freezer",
                    "tools", "sewing machine", "furniture", "chairs", "laptop", "printer", "proofer", "deck oven")
_CONSTRAINT_RE = re.compile(
    r"(?:\b(?:limited|constraint|constraints|challenge|problem is|struggle|lack of|no experience|only weekends|part[- ]time|"
    r"can'?t afford|cannot afford|short on|tight budget|worried about)\b[^.;!?]*)",
    re.IGNORECASE,
)
_PRODUCT_RE = re.compile(
    r"\b(?:sell|selling|sells|make|making|makes|offer|offering|offers|provide|providing|provides|bake|baking|bakes|serve|serving|"
    r"products?\s+(?:are|include|including|like)|items?\s+(?:like|such as)|such as|specialis(?:e|ing) in|specializ(?:e|ing) in)\s+"
    r"(?P<items>[^.;!?\n]+)",
    re.IGNORECASE,
)
_PRODUCT_STOP_RE = re.compile(
    # "^" also catches clauses such as "Bread sells for ₹40", where the words after the verb are not products.
    r"(?:^|\s+)(?:in|at|from|to|for|with|on|via|through|near|because|but|which|that|who|where|and i|and we|and also|and sell|"
    r"and will|i have|we have|using|by|online|offline|daily|every|per|starting|within|budget)\b.*$",
    re.IGNORECASE,
)
# Fragments about money are never product names ("variable cost is ₹20").
_NOT_A_PRODUCT_RE = re.compile(
    r"[₹$€£]|\b(?:rs\.?|inr|rupees?|cost|costs|costing|price|prices|priced|pricing|charged?|charging|budget|profit|margin|revenue|salary|rent|"
    r"hi|hello|hey|yo|ok|okay|yes|no|nope|thanks|thank you|test|testing)\b",
    re.IGNORECASE,
)
_PRONOUN_START = re.compile(r"^(?:i|we|it|them|they|my|our|me|us|sell|make|have|will|can|is|are)\b", re.IGNORECASE)


@dataclass
class Candidate:
    key: str
    value: Any
    quote: str
    confidence: str = "high"
    method: str = "rule_parser"


@dataclass
class ExtractionResult:
    candidates: list[Candidate] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    unknown_keys: list[str] = field(default_factory=list)
    explicit_none_keys: list[str] = field(default_factory=list)
    is_correction: bool = False

    def keys(self) -> set[str]:
        return {c.key for c in self.candidates}

    def get(self, key: str) -> Candidate | None:
        for candidate in self.candidates:
            if candidate.key == key:
                return candidate
        return None


def _add(result: ExtractionResult, key: str, value: Any, quote: str, confidence: str = "high") -> None:
    if value in (None, "", []):
        return
    existing = result.get(key)
    if existing is not None:
        if isinstance(existing.value, list) and isinstance(value, list):
            for item in value:
                if item not in existing.value:
                    existing.value.append(item)
        return
    result.candidates.append(Candidate(key=key, value=value, quote=quote.strip()[:300], confidence=confidence))


def _quote_for(text: str, phrase: str) -> str:
    index = text.lower().find(phrase.lower())
    if index < 0:
        return phrase
    return sentence_around(text, index, index + len(phrase))


def _extract_activity(text: str, result: ExtractionResult) -> None:
    for primary, detail, keywords in ACTIVITY_TAXONOMY:
        hit = contains_any(text, keywords)
        if hit:
            quote = _quote_for(text, hit)
            _add(result, "activity.primary", primary, quote)
            _add(result, "activity.detail", detail, quote, "medium")
            return
    if contains_any(text, ("bread", "cakes", "puffs", "pastries")):
        hit = contains_any(text, ("bread", "cakes", "puffs", "pastries")) or ""
        _add(result, "activity.primary", "food", _quote_for(text, hit), "medium")


def _clean_product_items(raw: str) -> list[str]:
    raw = _PRODUCT_STOP_RE.sub("", raw)
    items = []
    for item in split_list(raw):
        if _PRONOUN_START.match(item) or _NOT_A_PRODUCT_RE.search(item):
            continue
        words = item.split()
        if not words or len(words) > 6:
            continue
        items.append(item[0].lower() + item[1:] if item[:1].isupper() and not item.isupper() else item)
    return items


def _extract_products(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    products: list[str] = []
    quote = ""
    for match in _PRODUCT_RE.finditer(text):
        items = _clean_product_items(match.group("items"))
        if items:
            products.extend(i for i in items if i.lower() not in {p.lower() for p in products})
            quote = quote or sentence_around(text, match.start(), match.end())
    if not products:
        food_hits = [w for w in FOOD_PRODUCT_WORDS if contains_any(text, (w,))]
        # Only use bare product nouns when they are listed (two or more) to avoid guessing.
        if len(food_hits) >= 2:
            products = food_hits
            quote = _quote_for(text, food_hits[0])
    if not products and "products" in pending_fields:
        products = _clean_product_items(text)
        quote = text
    if products:
        _add(result, "products", products[:15], quote)


def _extract_location(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    lowered = text.lower()
    states = state_lookup()
    found_city = None
    for alias in sorted(CITIES, key=len, reverse=True):
        if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", lowered):
            found_city = (alias, *CITIES[alias])
            break
    found_state = None
    for alias in sorted(states, key=len, reverse=True):
        if len(alias) <= 3:
            # Short abbreviations (AP, UP) only count when written in capitals.
            if re.search(r"(?<![A-Za-z])" + re.escape(alias.upper()) + r"(?![A-Za-z])", text):
                found_state = (alias, states[alias])
                break
            continue
        if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", lowered):
            found_state = (alias, states[alias])
            break
    if found_city:
        alias, city, state = found_city
        quote = _quote_for(text, alias)
        _add(result, "location.city", city, quote)
        _add(result, "location.state", state, quote, "high" if found_state else "medium")
        _add(result, "location.country", "India", quote, "medium")
    elif found_state:
        alias, state = found_state
        quote = _quote_for(text, alias)
        _add(result, "location.state", state, quote)
        _add(result, "location.country", "India", quote, "medium")
        if "location.city" in pending_fields:
            remainder = re.sub(re.escape(alias), "", text, flags=re.IGNORECASE)
            city_text = remainder.strip(" ,.-")
            city_text = re.sub(r"^(?:in|at|near|it is|it's)\s+", "", city_text, flags=re.IGNORECASE).strip(" ,.-")
            if city_text and len(city_text.split()) <= 4:
                _add(result, "location.city", city_text.title(), text, "medium")
    else:
        for alias, country in COUNTRIES.items():
            if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", lowered):
                _add(result, "location.country", country, _quote_for(text, alias))
                break
        if "location.city" in pending_fields:
            city_text = re.sub(r"^(?:in|at|near|it is|it's|the city is|city is|we are in|i am in|i'm in)\s+", "", text.strip(), flags=re.IGNORECASE)
            city_text = city_text.split(",")[0].strip(" .")
            if city_text and len(city_text.split()) <= 4 and not UNKNOWN_RE.match(city_text):
                _add(result, "location.city", city_text.title(), text, "medium")
        if "location.state" in pending_fields and "location.city" not in pending_fields and not result.get("location.state"):
            state_text = text.strip(" .")
            if state_text and len(state_text.split()) <= 4 and not UNKNOWN_RE.match(state_text):
                _add(result, "location.state", state_text.title(), text, "medium")


def _extract_stage(text: str, result: ExtractionResult) -> None:
    for stage, phrases in STAGE_PATTERNS:
        hit = contains_any(text, phrases)
        if hit:
            _add(result, "stage", stage, _quote_for(text, hit))
            return


def _extract_goals(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    in_context = "goals" in pending_fields or contains_any(text, GOAL_CONTEXT) is not None
    if not in_context:
        return
    goals: list[str] = []
    quote = ""
    for goal, phrases in GOAL_PATTERNS:
        hit = contains_any(text, phrases)
        if hit:
            goals.append(goal)
            quote = quote or _quote_for(text, hit)
    if goals:
        _add(result, "goals", goals, quote, "medium")


def _extract_customers(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    found: list[str] = []
    lowered = text.lower()
    for segment in CUSTOMER_SEGMENTS:
        if re.search(r"(?<![a-z-])" + re.escape(segment) + r"(?![a-z])", lowered):
            if not any(segment in existing for existing in found):
                found.append(segment)
    explicit = re.search(
        r"\b(?:target(?:ing)?\s+customers?\s+(?:are|will be|is)|customers?\s+(?:are|will be)|sell(?:ing)?\s+to|targeting|cater(?:ing)?\s+to|my customers are)\s+(?P<who>[^.;!?\n]+)",
        text,
        re.IGNORECASE,
    )
    if explicit and not found:
        who = re.split(r"\b(?:through|via|using|on|by|and they|who)\b", explicit.group("who"), flags=re.IGNORECASE)[0]
        found = [item for item in split_list(who) if not _PRONOUN_START.match(item)][:8]
    if not found and "target_customers" in pending_fields:
        clause = re.split(r"\b(?:through|via|using|they will buy|they buy|buy from|order)\b", text, flags=re.IGNORECASE)[0]
        found = [item for item in split_list(clause) if not _PRONOUN_START.match(item)][:8]
    if found:
        quote = _quote_for(text, found[0])
        _add(result, "target_customers", found, quote)
        b2b = any(s in BUSINESS_SEGMENTS for s in found)
        b2c = any(s not in BUSINESS_SEGMENTS for s in found)
        models = (["B2C"] if b2c else []) + (["B2B"] if b2b else [])
        if models:
            _add(result, "business_models", models, quote, "medium")


def _extract_models_explicit(text: str, result: ExtractionResult) -> None:
    explicit = []
    if contains_any(text, ("d2c", "direct to consumer", "direct-to-consumer")):
        explicit.append("D2C")
    if contains_any(text, ("b2b2c",)):
        explicit.append("B2B2C")
    if contains_any(text, ("b2b",)):
        explicit.append("B2B")
    if contains_any(text, ("b2c",)):
        explicit.append("B2C")
    if contains_any(text, ("subscription", "subscriptions", "monthly plan", "monthly plans")):
        explicit.append("subscription")
        _add(result, "revenue_models", ["subscription"], _quote_for(text, "subscription"), "medium")
    if contains_any(text, ("franchise",)):
        explicit.append("franchise")
    if explicit:
        _add(result, "business_models", explicit, _quote_for(text, explicit[0].lower()), "high")
    if contains_any(text, ("commission",)):
        _add(result, "revenue_models", ["commission"], _quote_for(text, "commission"), "medium")
    if contains_any(text, ("rent out", "rental")):
        _add(result, "revenue_models", ["rental"], _quote_for(text, "rent"), "medium")


def _extract_channels(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    channels: list[str] = []
    quote = ""
    for channel, words in CHANNEL_KEYWORDS:
        hit = contains_any(text, words)
        if hit:
            channels.append(channel)
            quote = quote or _quote_for(text, hit)
    if "sales_channels" in pending_fields or "target_customers" in pending_fields:
        if contains_any(text, ("shop", "store", "walk-in")) and "physical_store" not in channels:
            channels.append("physical_store")
            quote = quote or text
    if channels:
        _add(result, "sales_channels", channels, quote)


def _extract_budget(text: str, result: ExtractionResult, pending_fields: list[str], *, exclude_spans: list[tuple[int, int]]) -> None:
    mentions = [m for m in find_money(text) if not any(m.start < e and m.end > s for s, e in exclude_spans)]
    budget_context = re.compile(r"\b(?:budget|invest|investment|capital|savings|fund|funds|funding|corpus|spend|afford)\b", re.IGNORECASE)
    pending_budget = "budget.amount" in pending_fields
    chosen = []
    for mention in mentions:
        window = text[max(0, mention.start - 60) : mention.end + 40]
        if budget_context.search(window) or (pending_budget and (mention.explicit or mention.amount >= 1000)):
            chosen.append(mention)
    if not chosen:
        return
    distinct = []
    for mention in chosen:
        if all(mention.amount != d.amount for d in distinct):
            distinct.append(mention)
    quote = sentence_around(text, chosen[0].start, chosen[0].end)
    if len(distinct) > 1:
        result.conflicts.append(
            {
                "key": "budget.amount",
                "values": [plain_decimal(d.amount) for d in distinct],
                "quote": quote,
            }
        )
    else:
        amount: Decimal = distinct[0].amount
        _add(result, "budget.amount", plain_decimal(amount), quote)
    currency = next((m.currency for m in chosen if m.currency), None)
    if currency:
        _add(result, "budget.currency", currency, quote)


def _extract_currency_only(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    if "budget.currency" not in pending_fields or result.get("budget.currency"):
        return
    upper = text.strip().upper()
    from apps.common.money import SUPPORTED_CURRENCIES
    from apps.common.textparse import CURRENCY_TOKENS

    if upper in SUPPORTED_CURRENCIES:
        _add(result, "budget.currency", upper, text)
        return
    for token, code in CURRENCY_TOKENS.items():
        if contains_any(text, (token,)) or token in text:
            _add(result, "budget.currency", code, text)
            return


def _extract_resources(text: str, result: ExtractionResult, pending_fields: list[str]) -> None:
    for status, phrases in PREMISES_PATTERNS:
        hit = contains_any(text, phrases)
        if hit:
            _add(result, "premises.status", status, _quote_for(text, hit))
            break
    if not result.get("premises.status") and "premises.status" in pending_fields:
        if contains_any(text, ("yes", "shop", "premises", "space")) and not contains_any(text, ("no", "not")):
            _add(result, "premises.status", "available", text, "medium")
    size = _SIZE_RE.search(text)
    if size:
        _add(result, "premises.size_sqft", size.group("num").replace(",", ""), sentence_around(text, size.start(), size.end()))
    elif "premises.size_sqft" in pending_fields:
        number = re.search(r"\b(\d[\d,]*)\b", text)
        if number:
            _add(result, "premises.size_sqft", number.group(1).replace(",", ""), text, "medium")

    total = 0
    roles: list[str] = []
    quote = ""
    for match in _ROLE_RE.finditer(text):
        count = parse_count(match.group("count"))
        if count is None:
            continue
        role = match.group("role").lower()
        total += count
        quote = quote or sentence_around(text, match.start(), match.end())
        if role not in {"people", "persons", "team members", "employees", "employee", "staff", "workers", "worker"}:
            singular = role[:-1] if role.endswith("s") and not role.endswith("ss") else role
            roles.append(f"{singular} ×{count}" if count > 1 else singular)
    team_of = _TEAM_OF_RE.search(text)
    if team_of:
        total = parse_count(team_of.group("count")) or total
        quote = sentence_around(text, team_of.start(), team_of.end())
    if total == 0 and _SOLO_RE.search(text):
        match = _SOLO_RE.search(text)
        total = 1
        quote = sentence_around(text, match.start(), match.end())
    if total == 0 and _PAIR_RE.search(text):
        match = _PAIR_RE.search(text)
        total = 2
        quote = sentence_around(text, match.start(), match.end())
    if total == 0 and "team.size" in pending_fields:
        number = re.search(r"\b(\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten)\b", text, re.IGNORECASE)
        if number:
            total = parse_count(number.group(1)) or 0
            quote = text
    if total:
        _add(result, "team.size", total, quote, "medium" if roles else "high")
    if roles:
        _add(result, "team.roles", roles, quote)

    if "equipment" in pending_fields:
        _add(result, "equipment", text.strip()[:300], text)
    else:
        hit = contains_any(text, _EQUIPMENT_WORDS)
        if hit:
            _add(result, "equipment", _quote_for(text, hit)[:300], _quote_for(text, hit), "medium")

    capacity = _CAPACITY_RE.search(text)
    if capacity:
        _add(result, "capacity", capacity.group(0), sentence_around(text, capacity.start(), capacity.end()))
    elif "capacity" in pending_fields:
        _add(result, "capacity", text.strip()[:200], text, "medium")

    hours = _HOURS_RE.search(text)
    if hours:
        _add(result, "opening_hours", hours.group(0), sentence_around(text, hours.start(), hours.end()))
    elif "opening_hours" in pending_fields:
        _add(result, "opening_hours", text.strip()[:120], text, "medium")

    constraints = [m.group(0).strip(" ,.") for m in _CONSTRAINT_RE.finditer(text)]
    if constraints:
        _add(result, "constraints", constraints[:5], constraints[0])


def _extract_performance(text: str, result: ExtractionResult, pending_fields: list[str], money_spans: list[tuple[int, int]]) -> None:
    trend = None
    if contains_any(text, ("sales fell", "sales have fallen", "sales dropped", "declining", "decline", "sales are down", "fewer customers", "sales went down", "sales decreased", "falling sales")):
        trend = "declining"
    elif contains_any(text, ("sales are growing", "growing", "increasing", "sales went up", "sales increased")):
        trend = "growing" if "performance.sales_trend" in pending_fields or contains_any(text, ("sales",)) else None
    elif contains_any(text, ("stable", "flat", "steady")) and ("performance.sales_trend" in pending_fields or contains_any(text, ("sales",))):
        trend = "stable"
    if trend:
        hit = contains_any(text, ("sales", "declin", "grow", "stable")) or text
        _add(result, "performance.sales_trend", trend, _quote_for(text, hit))
    for mention in find_money(text):
        window = text[max(0, mention.start - 50) : mention.end + 30].lower()
        if re.search(r"\b(?:sales|revenue|turnover|sold)\b", window) and re.search(r"\b(?:month|monthly)\b", window):
            amount = mention.amount
            _add(result, "performance.monthly_sales", plain_decimal(amount), sentence_around(text, mention.start, mention.end))
            money_spans.append((mention.start, mention.end))
            break
    if "performance.monthly_sales" in pending_fields and not result.get("performance.monthly_sales"):
        mentions = find_money(text)
        if mentions:
            amount = mentions[0].amount
            _add(result, "performance.monthly_sales", plain_decimal(amount), text)
            money_spans.append((mentions[0].start, mentions[0].end))
    issue = re.search(r"[^.!?]*\b(?:not selling|do(?:es)? not sell|don'?t sell|doesn'?t sell|sells but|no one buys|nobody buys|complain)[^.!?]*", text, re.IGNORECASE)
    if issue:
        _add(result, "performance.issue", issue.group(0).strip(), issue.group(0))
    elif "performance.issue" in pending_fields:
        _add(result, "performance.issue", text.strip()[:400], text, "medium")


def _infer_revenue_model(result: ExtractionResult) -> None:
    activity = result.get("activity.primary")
    if activity is None or result.get("revenue_models"):
        return
    if activity.value in {"food", "retail", "wholesale", "manufacturing", "distribution"} and result.get("products"):
        _add(result, "revenue_models", ["product_sales"], activity.quote, "medium")
    elif activity.value == "services":
        _add(result, "revenue_models", ["service_fee"], activity.quote, "medium")


def extract_facts(text: str, *, pending_fields: list[str] | tuple[str, ...] = ()) -> ExtractionResult:
    """Extract candidate facts from one user message."""
    pending_fields = list(pending_fields)
    result = ExtractionResult()
    stripped = (text or "").strip()
    if not stripped:
        return result
    result.is_correction = bool(CORRECTION_RE.search(stripped))
    if UNKNOWN_RE.match(stripped) and len(stripped.split()) <= 8:
        result.unknown_keys = list(pending_fields)
        return result
    if NONE_RE.match(stripped) and "constraints" in pending_fields:
        result.explicit_none_keys = ["constraints"]

    money_spans: list[tuple[int, int]] = []
    _extract_activity(stripped, result)
    _extract_products(stripped, result, pending_fields)
    _extract_location(stripped, result, pending_fields)
    _extract_stage(stripped, result)
    _extract_goals(stripped, result, pending_fields)
    _extract_customers(stripped, result, pending_fields)
    _extract_models_explicit(stripped, result)
    _extract_channels(stripped, result, pending_fields)
    _extract_performance(stripped, result, pending_fields, money_spans)
    from apps.finance.parsing import unit_economics_spans

    _extract_budget(stripped, result, pending_fields, exclude_spans=money_spans + unit_economics_spans(stripped))
    _extract_currency_only(stripped, result, pending_fields)
    _extract_resources(stripped, result, pending_fields)
    _infer_revenue_model(result)
    if "description" not in result.keys() and ("activity.primary" in result.keys() or "products" in result.keys()):
        _add(result, "description", stripped[:400], stripped, "high")
    return result
