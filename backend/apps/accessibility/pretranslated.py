"""Pretranslated dictionary for common fixed GuidAI onboarding & assistant prompts.

Eliminates unnecessary IndicTrans2 CPU inference for repetitive fixed prompts
while guaranteeing exact, verified translations (< 1 ms lookup). Dynamic text
always goes through IndicTrans2.
"""

from __future__ import annotations

PRETRANSLATED_PHRASES: dict[str, dict[str, str]] = {
    "te-IN": {
        "What business do you want to start?": "మీరు ఏ వ్యాపారాన్ని ప్రారంభించాలనుకుంటున్నారు?",
        "Where will your business be located?": "మీ వ్యాపారం ఎక్కడ ఉంటుంది?",
        "What is your starting budget?": "మీ ప్రారంభ బడ్జెట్ ఎంత?",
        "Who are your target customers?": "మీ లక్ష్య కస్టమర్లు ఎవరు?",
        "What products or services will you sell?": "మీరు ఏ ఉత్పత్తులు లేదా సేవలను విక్రయిస్తారు?",
        "When do you plan to launch?": "మీరు ఎప్పుడు ప్రారంభించాలనుకుంటున్నారు?",
        "Are you starting alone or with partners?": "మీరు ఒంటరిగా ప్రారంభిస్తున్నారా లేదా భాగస్వాములతో కలిసి ప్రారంభిస్తున్నారా?",
        "What is your expected monthly revenue?": "మీ అంచనా నెలవారీ ఆదాయం ఎంత?",
        "Briefing complete — review and confirm your profile.": "వివరాల సేకరణ పూర్తయింది — మీ ప్రొఫైల్‌ను సమీక్షించి నిర్ధారించండి.",
        "Yes": "అవును",
        "No": "కాదు",
        "Not sure": "తెలియదు",
        "Please try again.": "దయచేసి మళ్ళీ ప్రయత్నించండి.",
        "Thank you. Let me ask the next question.": "ధన్యవాదాలు. తదుపరి ప్రశ్న అడుగుతాను.",
    },
    "hi-IN": {
        "What business do you want to start?": "आप कौन सा व्यवसाय शुरू करना चाहते हैं?",
        "Where will your business be located?": "आपका व्यवसाय कहाँ स्थित होगा?",
        "What is your starting budget?": "आपका शुरुआती बजट कितना है?",
        "Who are your target customers?": "आपके लक्षित ग्राहक कौन हैं?",
        "What products or services will you sell?": "आप कौन से उत्पाद या सेवाएं बेचेंगे?",
        "When do you plan to launch?": "आप कब शुरू करने की योजना बना रहे हैं?",
        "Are you starting alone or with partners?": "क्या आप अकेले शुरू कर रहे हैं या भागीदारों के साथ?",
        "What is your expected monthly revenue?": "आपकी अनुमानित मासिक आय क्या है?",
        "Briefing complete — review and confirm your profile.": "जानकारी पूरी हो गई है — अपनी प्रोफ़ाइल की समीक्षा करें और पुष्टि करें।",
        "Yes": "हाँ",
        "No": "नहीं",
        "Not sure": "पता नहीं",
        "Please try again.": "कृपया फिर से कोशिश करें।",
        "Thank you. Let me ask the next question.": "धन्यवाद। मैं अगला प्रश्न पूछता हूँ।",
    },
}


def lookup_pretranslated(text: str, target_language: str) -> str | None:
    """Return a verified fixed translation for ``text`` in ``target_language``, or ``None``."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    table = PRETRANSLATED_PHRASES.get(target_language)
    if not table:
        return None
    return table.get(cleaned)
