from __future__ import annotations

import pytest

from apps.accessibility.language import detect_message_language, has_script, multilingual_system_instruction


@pytest.mark.parametrize(
    "text,expected_locale,expected_romanized,expected_override",
    [
        ("What is my break-even point for bread?", "en-IN", False, False),
        ("నేను కాకినాడలో ఒక బేకరీ ప్రారంభించాలనుకుంటున్నాను.", "te-IN", False, False),
        ("मैं काकीनाडा में एक बेकरी शुरू करना चाहता हूं।", "hi-IN", False, False),
        ("nenu kakinada lo bakery start cheyali", "te-IN", True, False),
        ("mujhe kakinada mein bakery shuru karna hai", "hi-IN", True, False),
        ("Explain my bakery plan in telugu please", "te-IN", False, True),
        ("Please reply in English", "en-IN", False, True),
        ("मेरा बजट ₹1,50,000 है hindi mein batao", "hi-IN", False, True),
    ],
)
def test_detect_message_language(text, expected_locale, expected_romanized, expected_override):
    det = detect_message_language(text)
    assert det.locale == expected_locale
    assert det.romanized is expected_romanized
    assert det.explicit_override is expected_override


def test_ambiguous_short_message_keeps_previous_context():
    det = detect_message_language("150000", previous_locale="te-IN", fallback_locale="en-IN")
    assert det.locale == "te-IN"
    det2 = detect_message_language("ok", previous_locale="hi-IN", fallback_locale="en-IN")
    assert det2.locale == "hi-IN"


def test_has_script_and_instruction():
    assert has_script("మీ బేకరీ కోసం బడ్జెట్ ఎంత?", "te-IN") is True
    assert has_script("What is your budget?", "te-IN") is False
    assert has_script("आपका बजट कितना है?", "hi-IN") is True
    inst = multilingual_system_instruction("te-IN")
    assert "Telugu" in inst
    assert "canonical English" in inst
