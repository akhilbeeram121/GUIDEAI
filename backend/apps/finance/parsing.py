"""Parse unit-economics inputs from user text (price, variable cost, volume, fixed costs).

Only values literally present in the text are returned. The calculation itself is
always performed by :mod:`apps.finance.calculations`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from apps.common.textparse import MoneyMention, find_money

_PRICE_WORDS = ("selling price", "sale price", "sell price", "price", "prices", "priced", "sells for", "sell for", "sell at",
                "sells at", "selling at", "selling for", "sell it for", "sell them for", "mrp", "charge", "charges")
_VARIABLE_WORDS = ("variable cost", "variable costs", "cost per", "unit cost", "costs me", "costs us", "costs", "cost",
                   "ingredient cost", "ingredients cost", "material cost", "making cost", "cost to make", "to make")
_FIXED_WORDS = ("fixed cost", "fixed costs", "fixed expenses", "overheads", "overhead", "rent", "salaries", "salary")
_BUDGET_WORDS = ("budget", "invest", "investment", "capital", "savings", "funds", "funding", "loan")
_UNIT_NOUNS = ("loaf", "loaves", "unit", "units", "piece", "pieces", "cake", "cakes", "cup", "cups", "plate", "plates",
               "item", "items", "order", "orders", "kg", "packet", "packets", "box", "boxes", "product", "products",
               "candle", "candles", "bottle", "bottles", "jar", "jars", "meal", "meals", "puff", "puffs", "bun", "buns",
               "session", "sessions", "service", "services", "haircut", "haircuts", "class", "classes")
_SINGULAR = {"loaves": "loaf", "boxes": "box", "classes": "class", "services": "service"}
_VOLUME_RE = re.compile(
    r"\b(?P<num>\d[\d,]*)\s+(?P<noun>" + "|".join(sorted(_UNIT_NOUNS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_PER_UNIT_RE = re.compile(r"\bper\s+(?P<noun>" + "|".join(sorted(_UNIT_NOUNS, key=len, reverse=True)) + r")\b", re.IGNORECASE)
_PERIOD_RE = re.compile(r"\b(?:per|a|each|every|in the same|same|in a|in one)\s+(?P<period>day|week|month)\b", re.IGNORECASE)


def _singular(noun: str) -> str:
    noun = noun.lower()
    if noun in _SINGULAR:
        return _SINGULAR[noun]
    if noun.endswith("s") and not noun.endswith("ss"):
        return noun[:-1]
    return noun


@dataclass
class UnitEconomicsText:
    price: Decimal | None = None
    variable_cost: Decimal | None = None
    fixed_costs: Decimal | None = None
    units: Decimal | None = None
    unit_label: str | None = None
    period: str | None = None
    currency: str | None = None
    quotes: dict[str, str] = field(default_factory=dict)
    spans: list[tuple[int, int]] = field(default_factory=list)

    def any_value(self) -> bool:
        return any(v is not None for v in (self.price, self.variable_cost, self.fixed_costs, self.units))


def _nearest_label(text: str, mention: MoneyMention) -> str | None:
    before = text[max(0, mention.start - 40) : mention.start].lower()
    after = text[mention.end : mention.end + 40].lower()
    best: tuple[int, str] | None = None
    for label, words in (
        ("budget", _BUDGET_WORDS),
        ("fixed", _FIXED_WORDS),
        ("price", _PRICE_WORDS),
        ("variable", _VARIABLE_WORDS),
    ):
        for word in words:
            for segment, is_before in ((before, True), (after, False)):
                idx = segment.rfind(word) if is_before else segment.find(word)
                if idx < 0:
                    continue
                distance = len(segment) - (idx + len(word)) if is_before else idx
                # Prefer more specific (longer) phrases at equal distance.
                score = distance * 10 - len(word)
                if best is None or score < best[0]:
                    best = (score, label)
    return best[1] if best else None


def parse_unit_economics(text: str) -> UnitEconomicsText:
    result = UnitEconomicsText()
    if not text:
        return result
    mentions = find_money(text)
    explicit_spans = [(m.start, m.end) for m in mentions if m.explicit]
    volume_spans: list[tuple[int, int]] = []
    for match in _VOLUME_RE.finditer(text):
        if any(match.start() < e and match.end() > s for s, e in explicit_spans):
            continue
        before = text[max(0, match.start() - 3) : match.start()]
        if "₹" in before or "$" in before:
            continue
        volume_spans.append((match.start(), match.end()))
        if result.units is None:
            result.units = Decimal(match.group("num").replace(",", ""))
            result.unit_label = _singular(match.group("noun"))
            result.quotes["units"] = match.group(0)
    # Explicit amounts (with a currency or multiplier) are assigned before bare numbers.
    ordered = sorted(mentions, key=lambda m: (not m.explicit, m.start))
    for mention in ordered:
        if any(mention.start < e and mention.end > s for s, e in volume_spans):
            continue
        label = _nearest_label(text, mention)
        if label is None or label == "budget":
            continue
        if not mention.explicit and mention.amount > Decimal("100000000"):
            continue
        target = {"price": "price", "variable": "variable_cost", "fixed": "fixed_costs"}[label]
        if getattr(result, target) is None:
            setattr(result, target, mention.amount)
            result.quotes[target] = mention.text
            result.spans.append((mention.start, mention.end))
            if mention.currency and not result.currency:
                result.currency = mention.currency
    per_unit = _PER_UNIT_RE.search(text)
    if per_unit:
        result.unit_label = _singular(per_unit.group("noun"))
    period = _PERIOD_RE.search(text)
    if period:
        result.period = period.group("period").lower()
    return result


def unit_economics_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of money values that describe unit price/cost (excluded from budget parsing)."""
    parsed = parse_unit_economics(text)
    return [span for span in parsed.spans if parsed.price is not None or parsed.variable_cost is not None]
