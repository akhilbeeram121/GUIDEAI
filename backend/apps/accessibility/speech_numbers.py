"""Deterministic Indian-system number-to-words converter for natural TTS reading.

Converts amounts like ``₹1,50,000`` into spoken forms so TTS engines (e.g.
OmniVoice) never misread Indian digit grouping:
- en-IN: ``one lakh fifty thousand rupees``
- te-IN: ``ఒక లక్ష యాభై వేల రూపాయలు``
- hi-IN: ``एक लाख पचास हज़ार रुपये``
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

_EN_UNDER_20 = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

_TE_UNDER_20 = [
    "సున్నా", "ఒకటి", "రెండు", "మూడు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది",
    "పది", "పదకొండు", "పన్నెండు", "పదమూడు", "పద్నాలుగు", "పదిహేను", "పదహారు",
    "పదిహేడు", "పద్దెనిమిది", "పంతొమ్మిది",
]
_TE_TENS = ["", "", "ఇరవై", "ముప్పై", "నలభై", "యాభై", "అరవై", "డెబ్బై", "ఎనభై", "తొంభై"]

_HI_UNDER_20 = [
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह",
    "सत्रह", "अठारह", "उन्नीस",
]
_HI_TENS = ["", "", "बीस", "तीस", "चालीस", "पचास", "साठ", "सत्तर", "अस्सी", "नब्बे"]
_HI_DIRECT = {
    21: "इक्कीस", 22: "बाईस", 23: "तेईस", 24: "चौबीस", 25: "पच्चीस", 26: "छब्बीस", 27: "सत्ताईस", 28: "अट्ठाईस", 29: "उनतीस",
    31: "इकतीस", 32: "बत्तीस", 33: "तैंतीस", 34: "चौंतीस", 35: "पैंतीस", 36: "छत्तीस", 37: "सैंतीस", 38: "अड़तीस", 39: "उनतालीस",
    41: "इकतालीस", 42: "बयालीस", 43: "तैंतालीस", 44: "चवालीस", 45: "पैंतालीस", 46: "छियालीस", 47: "सैंतालीस", 48: "अड़तालीस", 49: "उनचास",
    51: "इक्यावन", 52: "बावन", 53: "तिरेपन", 54: "चौवन", 55: "पचपन", 56: "छप्पन", 57: "सत्तावन", 58: "अट्ठावन", 59: "उनसठ",
    61: "इकसठ", 62: "बासठ", 63: "तिरेसठ", 64: "चौंसठ", 65: "पैंसठ", 66: "छियासठ", 67: "सड़सठ", 68: "अड़सठ", 69: "उनहत्तर",
    71: "इकहत्तर", 72: "बहत्तर", 73: "तिहत्तर", 74: "चौहत्तर", 75: "पचहत्तर", 76: "छिहत्तर", 77: "सतहत्तर", 78: "अठहत्तर", 79: "उनासी",
    81: "इक्यासी", 82: "बयासी", 83: "तिरासी", 84: "चौरासी", 85: "पचासी", 86: "छियासी", 87: "सत्तासी", 88: "अट्ठासी", 89: "नवासी",
    91: "इक्यानवे", 92: "बानवे", 93: "तिरानवे", 94: "चौरानवे", 95: "पचानवे", 96: "छियानवे", 97: "सत्तानवे", 98: "अट्ठानवे", 99: "निन्यानवे",
}


def _two_digits_en(n: int) -> str:
    if n < 20:
        return _EN_UNDER_20[n]
    t, r = divmod(n, 10)
    return _EN_TENS[t] if r == 0 else f"{_EN_TENS[t]} {_EN_UNDER_20[r]}"


def _two_digits_te(n: int) -> str:
    if n < 20:
        return _TE_UNDER_20[n]
    t, r = divmod(n, 10)
    return _TE_TENS[t] if r == 0 else f"{_TE_TENS[t]} {_TE_UNDER_20[r]}"


def _two_digits_hi(n: int) -> str:
    if n < 20:
        return _HI_UNDER_20[n]
    if n in _HI_DIRECT:
        return _HI_DIRECT[n]
    t, r = divmod(n, 10)
    return _HI_TENS[t] if r == 0 else f"{_HI_TENS[t]} {_HI_UNDER_20[r]}"


def _indian_parts(n: int) -> list[tuple[int, str]]:
    """Split a non-negative integer into Indian scale parts (crore, lakh, thousand, hundred, rest)."""
    parts: list[tuple[int, str]] = []
    if n == 0:
        return [(0, "")]
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1_000)
    hundred, rest = divmod(n, 100)
    if crore:
        parts.append((crore, "crore"))
    if lakh:
        parts.append((lakh, "lakh"))
    if thousand:
        parts.append((thousand, "thousand"))
    if hundred:
        parts.append((hundred, "hundred"))
    if rest:
        parts.append((rest, ""))
    return parts


def int_to_indian_words(value: int, language: str = "en-IN") -> str:
    if value < 0:
        prefix = {"te-IN": "మైనస్ ", "hi-IN": "ऋण "}.get(language, "minus ")
        return prefix + int_to_indian_words(-value, language)
    if value == 0:
        return {"te-IN": "సున్నా", "hi-IN": "शून्य"}.get(language, "zero")

    if language == "te-IN":
        scales = {"crore": "కోట్ల", "lakh": "లక్షల", "thousand": "వేల", "hundred": "వందల", "": ""}
        scales_singular = {"crore": "కోటి", "lakh": "లక్ష", "thousand": "వెయ్యి", "hundred": "వంద", "": ""}
        out: list[str] = []
        for qty, scale in _indian_parts(value):
            if scale and qty == 1:
                out.append(f"ఒక {scales_singular[scale]}")
            elif scale:
                num_word = int_to_indian_words(qty, language) if qty >= 100 else _two_digits_te(qty)
                out.append(f"{num_word} {scales[scale]}")
            else:
                out.append(_two_digits_te(qty))
        return " ".join(out)

    if language == "hi-IN":
        scales = {"crore": "करोड़", "lakh": "लाख", "thousand": "हज़ार", "hundred": "सौ", "": ""}
        out = []
        for qty, scale in _indian_parts(value):
            num_word = int_to_indian_words(qty, language) if qty >= 100 else _two_digits_hi(qty)
            out.append(f"{num_word} {scales[scale]}" if scale else num_word)
        return " ".join(out)

    # English (Indian system)
    scales_en = {"crore": "crore", "lakh": "lakh", "thousand": "thousand", "hundred": "hundred", "": ""}
    out = []
    for qty, scale in _indian_parts(value):
        num_word = int_to_indian_words(qty, "en-IN") if qty >= 100 else _two_digits_en(qty)
        out.append(f"{num_word} {scales_en[scale]}" if scale else num_word)
    return " ".join(out)


def amount_to_spoken_rupees(raw_amount: str, language: str = "en-IN") -> str:
    """Convert a formatted rupee number string like ``1,50,000`` or ``250.50`` to spoken words."""
    cleaned = raw_amount.replace(",", "").strip()
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return raw_amount
    if dec > Decimal("999999999999"):
        # Too huge to spell comfortably; keep plain digits without Indian commas.
        return f"{cleaned} " + {"te-IN": "రూపాయలు", "hi-IN": "रुपये"}.get(language, "rupees")
    rupees = int(dec)
    paise = int(((dec - rupees) * 100).quantize(Decimal("1")))
    rupee_word = {"te-IN": "రూపాయలు", "hi-IN": "रुपये"}.get(language, "rupees")
    paise_word = {"te-IN": "పైసలు", "hi-IN": "पैसे"}.get(language, "paise")
    if rupees == 1 and language == "en-IN":
        rupee_word = "rupee"
    text = f"{int_to_indian_words(rupees, language)} {rupee_word}"
    if paise:
        text += f" {int_to_indian_words(paise, language)} {paise_word}"
    return text
