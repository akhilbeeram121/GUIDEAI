"""Fast, deterministic language detection for native multilingual LLM routing.

Supports:
- English (``en-IN``)
- Telugu script (``te-IN``)
- Hindi / Devanagari script (``hi-IN``)
- Romanized Telugu (e.g. ``nenu kakinada lo bakery start cheyali``)
- Romanized Hindi (e.g. ``mujhe kakinada me bakery shuru karna hai``)
- Mixed-language input and explicit language override requests
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")

_ROMAN_TE_MARKERS = {
    "nenu", "naaku", "naku", "meeru", "meeku", "oka", "kakinada", "lo", "undhi", "undi",
    "unna", "cheyali", "cheyyali", "cheddam", "anukuntunna", "anukuntunnaru", "cheppandi",
    "entha", "ela", "eppudu", "ekkada", "vyaparam", "pettubadi", "kavali", "kavala",
    "chala", "manchi", "gurinchi", "telugu", "telugulo", "avunu", "kaadu", "kadu",
    "prarambhinchali", "pettalanukuntunna", "ammali", "konali", "ladhu", "ledu", "mana", "maa",
    "teesukuntunnara", "sare", "naa", "mee", "na", "ki", "em", "emi", "enti",
}

_ROMAN_HI_MARKERS = {
    "mujhe", "mera", "mere", "meri", "hum", "aap", "shuru", "karna", "karni", "hai",
    "hain", "tha", "thi", "kya", "kitna", "kitni", "kaise", "kahan", "kab", "kyun",
    "vyapar", "dukaan", "dukan", "bataye", "batao", "bataiye", "chahiye", "nahi",
    "haan", "paise", "paisa", "kharcha", "munafa", "bhi", "mein", "karo", "karen",
    "chahte", "chahta", "theek", "kis", "apna", "apne", "baare",
}

_EXPLICIT_OVERRIDES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:in|to)\s+english\b|ఇంగ్లీష్\s*లో|अंग्रेज़ी\s*में|angrezi\s*mein", re.I), "en-IN"),
    (re.compile(r"\b(?:in|to)\s+telugu\b|తెలుగు\s*లో|telugu\s*lo|telugulo", re.I), "te-IN"),
    (re.compile(r"\b(?:in|to)\s+hindi\b|हिंदी\s*में|हिन्दी\s*में|hindi\s*mein|hindi\s*me\b", re.I), "hi-IN"),
]


@dataclass(frozen=True)
class DetectedLanguage:
    locale: str  # en-IN | te-IN | hi-IN
    script: str  # latin | telugu | devanagari | mixed
    romanized: bool = False
    explicit_override: bool = False
    mixed: bool = False


def has_script(text: str, locale: str) -> bool:
    """Return True if ``text`` already contains the native script for ``locale``."""
    if not text:
        return False
    if locale.startswith("te"):
        return bool(_TELUGU_RE.search(text))
    if locale.startswith("hi"):
        return bool(_DEVANAGARI_RE.search(text))
    return bool(_LATIN_RE.search(text)) and not _TELUGU_RE.search(text) and not _DEVANAGARI_RE.search(text)


def detect_message_language(
    text: str,
    *,
    fallback_locale: str = "en-IN",
    previous_locale: str | None = None,
) -> DetectedLanguage:
    """Detect the language of a single user message independently."""
    cleaned = (text or "").strip()
    default_locale = fallback_locale if fallback_locale in {"en-IN", "te-IN", "hi-IN"} else "en-IN"
    if previous_locale in {"en-IN", "te-IN", "hi-IN"}:
        ambiguous_fallback = previous_locale
    else:
        ambiguous_fallback = default_locale

    if not cleaned:
        return DetectedLanguage(locale=ambiguous_fallback, script="latin")

    # 1. Explicit user language override wins.
    for pattern, target in _EXPLICIT_OVERRIDES:
        if pattern.search(cleaned):
            script = "telugu" if target == "te-IN" else "devanagari" if target == "hi-IN" else "latin"
            return DetectedLanguage(locale=target, script=script, explicit_override=True)

    # 2. Count characters by script.
    te_count = len(_TELUGU_RE.findall(cleaned))
    hi_count = len(_DEVANAGARI_RE.findall(cleaned))
    latin_count = len(_LATIN_RE.findall(cleaned))
    is_mixed = sum(1 for c in (te_count, hi_count, latin_count) if c > 0) > 1

    if te_count > 0 and te_count >= hi_count:
        return DetectedLanguage(locale="te-IN", script="mixed" if is_mixed else "telugu", mixed=is_mixed)
    if hi_count > 0:
        return DetectedLanguage(locale="hi-IN", script="mixed" if is_mixed else "devanagari", mixed=is_mixed)

    # 3. Romanized Telugu / Hindi detection on Latin-script messages.
    words = set(re.findall(r"[a-z]+", cleaned.lower()))
    te_hits = len(words & _ROMAN_TE_MARKERS)
    hi_hits = len(words & _ROMAN_HI_MARKERS)
    if te_hits >= 2 or (te_hits == 1 and len(words) <= 4 and hi_hits == 0):
        return DetectedLanguage(locale="te-IN", script="latin", romanized=True, mixed=latin_count > 0 and len(words) > te_hits)
    if hi_hits >= 2 or (hi_hits == 1 and len(words) <= 4 and te_hits == 0):
        return DetectedLanguage(locale="hi-IN", script="latin", romanized=True, mixed=latin_count > 0 and len(words) > hi_hits)

    # 4. Very short/ambiguous messages (e.g. "ok", "150000", "yes") keep conversation context.
    if len(words) <= 1 and len(cleaned) <= 12:
        return DetectedLanguage(locale=ambiguous_fallback, script="latin")

    return DetectedLanguage(locale="en-IN", script="latin")


def language_name(locale: str) -> str:
    if locale.startswith("te"):
        return "Telugu (తెలుగు)"
    if locale.startswith("hi"):
        return "Hindi (हिन्दी)"
    return "English"


def multilingual_system_instruction(target: DetectedLanguage | str) -> str:
    """Return the natural conversational assistant policy matching the user's language and script."""
    if isinstance(target, str):
        det = DetectedLanguage(
            locale=target,
            script="telugu" if target.startswith("te") else "devanagari" if target.startswith("hi") else "latin",
        )
    else:
        det = target

    if det.locale.startswith("te") and det.romanized:
        style_rule = (
            "The user wrote in Romanized Telugu (Telugu in English letters, often mixed with English business terms). "
            "Respond naturally in Romanized Telugu (English letters) matching their friendly conversational style, "
            "keeping common business words like budget, investment, marketing, sales, profit, shop, rent, and customers in English. "
            "Do NOT switch to Telugu Unicode script unless the user asks for it."
        )
    elif det.locale.startswith("hi") and det.romanized:
        style_rule = (
            "The user wrote in Romanized Hindi (Hinglish — Hindi in English letters). "
            "Respond naturally in Romanized Hindi/Hinglish (English letters) matching their friendly conversational style, "
            "keeping common business words like budget, investment, city, bakery, marketing, sales, profit, and customers in English. "
            "Do NOT switch to Devanagari script unless the user asks for it."
        )
    elif det.locale.startswith("te"):
        style_rule = (
            "The user wrote in Telugu. Respond naturally in warm, conversational Telugu script (తెలుగు). "
            "If they mix Telugu and English, use natural Telugu-English terminology — do not translate familiar words "
            "like budget, investment, marketing, sales, profit, and customers into stiff formal vocabulary."
        )
    elif det.locale.startswith("hi"):
        style_rule = (
            "The user wrote in Hindi. Respond naturally in warm, conversational Devanagari Hindi (हिन्दी). "
            "If they mix Hindi and English, use natural Hindi-English terminology — do not translate familiar words "
            "like budget, investment, marketing, sales, profit, and customers into stiff formal vocabulary."
        )
    else:
        style_rule = "Respond in clear, friendly, conversational English."

    return (
        "You are GuidAI, a friendly, professional business assistant. "
        "Understand the user in their original language. "
        "Respond naturally in the same language, conversational register, vocabulary, and terminology used by the user. "
        f"{style_rule} "
        "Do not sound like a literal machine translation. "
        "If the user uses simple language, explain in simple language. "
        "During onboarding, ask clear and concise questions — one meaningful question at a time. "
        "Preserve all business facts, financial amounts, currency symbols, percentages, dates, warnings, uncertainty, and evidence. "
        "Keep internal structured JSON keys, enum values, tool arguments, database identifiers, and calculation inputs in their existing canonical English formats."
    )
