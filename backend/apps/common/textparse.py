"""Deterministic text parsing helpers shared by agents (money, numbers, lists).

These helpers only extract what the user literally wrote. They are used when no
LLM is configured and to cross-check numeric values produced by an LLM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "a": 1,
    "an": 1,
    "single": 1,
    "two": 2,
    "couple": 2,
    "a couple of": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
}

MULTIPLIERS = {
    "lakh": Decimal(100000),
    "lakhs": Decimal(100000),
    "lac": Decimal(100000),
    "lacs": Decimal(100000),
    "crore": Decimal(10000000),
    "crores": Decimal(10000000),
    "cr": Decimal(10000000),
    "k": Decimal(1000),
    "thousand": Decimal(1000),
    "million": Decimal(1000000),
    "mn": Decimal(1000000),
}

CURRENCY_TOKENS = {
    "₹": "INR",
    "rs": "INR",
    "rs.": "INR",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "aed": "AED",
    "dirham": "AED",
    "dirhams": "AED",
}

_NUM = r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?"
_WORD_NUM = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|a|half a)"
MONEY_RE = re.compile(
    r"(?P<pre>₹|\brs\.?|\binr\b|\busd\b|us\$|\$|€|\beur\b|£|\bgbp\b|\baed\b)?\s*"
    r"(?P<num>" + _NUM + r"|" + _WORD_NUM + r"(?=\s+(?:lakhs?|lacs?|crores?|thousand)))"
    r"\s*(?P<mult>lakhs?\b|lacs?\b|crores?\b|cr\b|k\b|thousand\b|million\b|mn\b)?"
    r"\s*(?P<post>rupees?\b|\brs\b\.?|inr\b|dollars?\b|usd\b|euros?\b|eur\b|pounds?\b|gbp\b|aed\b|dirhams?\b)?",
    re.IGNORECASE,
)


@dataclass
class MoneyMention:
    amount: Decimal
    currency: str | None
    start: int
    end: int
    text: str
    explicit: bool  # had a currency marker or an Indian/large-number multiplier


def _word_to_decimal(token: str) -> Decimal | None:
    token = token.lower().strip()
    if token == "half a":
        return Decimal("0.5")
    if token in NUMBER_WORDS:
        return Decimal(NUMBER_WORDS[token])
    return None


def find_money(text: str) -> list[MoneyMention]:
    mentions: list[MoneyMention] = []
    for match in MONEY_RE.finditer(text):
        raw_num = match.group("num")
        if not raw_num:
            continue
        pre = (match.group("pre") or "").strip().lower()
        post = (match.group("post") or "").strip().lower()
        mult = (match.group("mult") or "").strip().lower()
        if raw_num[0].isdigit():
            try:
                value = Decimal(raw_num.replace(",", ""))
            except Exception:  # pragma: no cover - regex guarantees digits
                continue
        else:
            word_value = _word_to_decimal(raw_num)
            if word_value is None:
                continue
            value = word_value
        if mult:
            value *= MULTIPLIERS.get(mult, Decimal(1))
        currency = CURRENCY_TOKENS.get(pre) or CURRENCY_TOKENS.get(post.rstrip("."))
        if currency is None and mult in {"lakh", "lakhs", "lac", "lacs", "crore", "crores", "cr"}:
            currency = "INR"
        explicit = bool(pre or post or mult)
        mentions.append(
            MoneyMention(
                amount=value,
                currency=currency,
                start=match.start(),
                end=match.end(),
                text=match.group(0).strip(),
                explicit=explicit,
            )
        )
    return mentions


def parse_count(token: str) -> int | None:
    token = token.lower().strip()
    if token.isdigit():
        return int(token)
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    return None


def split_list(text: str) -> list[str]:
    """Split "bread, cakes and puffs" into items."""
    text = re.sub(r"\s+(?:and|&|or|plus)\s+", ",", text, flags=re.IGNORECASE)
    parts = re.split(r"[,/;]|\n", text)
    items = []
    for part in parts:
        item = part.strip(" .!?:-\"'")
        item = re.sub(r"^(?:a|an|the|some|also|maybe|mainly|mostly|like|etc)\s+", "", item, flags=re.IGNORECASE)
        item = re.sub(r"\s+(?:etc|and so on)$", "", item, flags=re.IGNORECASE)
        if item and len(item) <= 80:
            items.append(item)
    return items


def contains_any(text: str, words: list[str] | tuple[str, ...]) -> str | None:
    lowered = text.lower()
    for word in words:
        pattern = r"(?<![a-z])" + re.escape(word.lower()) + r"(?![a-z])"
        if re.search(pattern, lowered):
            return word
    return None


def sentence_around(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start), text.rfind("!", 0, start), text.rfind("?", 0, start))
    right_candidates = [i for i in (text.find(".", end), text.find("\n", end), text.find("!", end), text.find("?", end)) if i != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1 : right].strip()
