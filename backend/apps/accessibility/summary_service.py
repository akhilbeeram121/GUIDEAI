"""Grounded AI Business Summary service for GuidAI Voice Assist.

Generates a concise, plain-language (150-250 word) canonical English summary
strictly from an existing immutable BusinessReport using the configured LLM
provider, validates all financial figures & percentages against the source
report, caches canonical + translated summaries separately, and reuses the
existing AudioCacheEntry for narration.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from typing import Any

from django.conf import settings
from pydantic import BaseModel, Field

from apps.accessibility.exceptions import (
    AccessibilityError,
    TranslationProviderUnavailable,
)
from apps.accessibility.language import has_script, language_name
from apps.accessibility.models import ReportSummary, TranslatedReportSummary
from apps.accessibility.services import (
    normalize_locale,
    synthesize_with_cache,
    translate_text_cached,
)
from apps.agents.providers.base import CallBudget, CallContext, ProviderError
from apps.agents.providers.llm import get_llm_provider

logger = logging.getLogger(__name__)

SUMMARY_PROMPT_VERSION = "v1"

SYSTEM_PROMPT = """You are GuidAI's plain-language business advisor.
Summarize ONLY the information provided in the JSON business report below.

STRICT RULES:
1. Never invent facts, projections, competitors, prices, dates, or recommendations not present in the report.
2. Preserve exact financial figures, currency symbols, percentages, dates, business names, and locations from the report.
3. Clearly distinguish verified findings from estimates, assumptions, warnings, and unavailable/unknown items.
4. Keep the summary conversational, simple, and easy to understand aloud for a first-time small business owner.
5. Do NOT include markdown tables, bullet overload, headings, raw URLs, or repetitive phrasing.
6. Aim for 150-250 words covering: business overview, overall feasibility, key market & competitor insights, investment/financial results, important risks/warnings, essential compliance requirements, immediate next steps, and key uncertainties.
7. Never omit critical warnings or compliance limitations just to shorten the summary.
Return JSON matching the required schema."""

_MONEY_OR_PCT_RE = re.compile(
    r"(?:(?:₹|Rs\.?|INR|USD|\$|EUR|€|GBP|£)\s?\d[\d,]*(?:\.\d+)?|\d+(?:\.\d+)?\s?%)",
    re.IGNORECASE,
)


class ReportSummarySchema(BaseModel):
    summary: str = Field(min_length=40, max_length=3500)


def _normalize_numeric_token(token: str) -> str:
    """Normalize currency/percentage tokens for grounded comparison (e.g. '₹1,50,000' -> '150000')."""
    cleaned = token.strip().lower()
    is_pct = cleaned.endswith("%")
    digits = re.sub(r"[^0-9.]", "", cleaned)
    if digits.endswith(".00"):
        digits = digits[:-3]
    elif digits.endswith(".0"):
        digits = digits[:-2]
    return f"{digits}%" if is_pct else digits


def _extract_source_numbers(source_text: str) -> set[str]:
    found: set[str] = set()
    for match in re.finditer(r"\d[\d,]*(?:\.\d+)?\s?%?", source_text):
        norm = _normalize_numeric_token(match.group(0))
        if norm and norm != "%":
            found.add(norm)
    return found


def validate_summary_grounding(summary_text: str, source_json_text: str) -> tuple[bool, list[str]]:
    """Verify every currency amount and percentage in the summary appears in the source report."""
    source_nums = _extract_source_numbers(source_json_text)
    unverified: list[str] = []
    for match in _MONEY_OR_PCT_RE.finditer(summary_text):
        raw_tok = match.group(0).strip()
        norm = _normalize_numeric_token(raw_tok)
        if not norm:
            continue
        if norm not in source_nums and norm.rstrip("%") not in source_nums:
            if raw_tok not in unverified:
                unverified.append(raw_tok)
    return len(unverified) == 0, unverified


def report_payload_and_hash(report) -> tuple[str, str, int]:
    """Build deterministic JSON representation of a BusinessReport for hashing and summarization."""
    payload = {
        "title": report.title,
        "version": report.version,
        "status": report.status,
        "is_demo": report.is_demo,
        "warnings": report.warnings or [],
        "assumptions": report.assumptions or [],
        "sections": report.sections or {},
    }
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return serialized, digest, len(serialized)


def get_cached_summary(report) -> ReportSummary | None:
    _, content_hash, _ = report_payload_and_hash(report)
    return ReportSummary.objects.filter(
        report=report,
        source_version=report.version,
        content_hash=content_hash,
        prompt_version=SUMMARY_PROMPT_VERSION,
        validation_status=ReportSummary.ValidationStatus.VERIFIED,
    ).first()


def generate_or_get_summary(report, *, force: bool = False) -> tuple[ReportSummary, bool]:
    """Return a validated canonical English ReportSummary, generating via LLM only when needed."""
    serialized, content_hash, report_char_count = report_payload_and_hash(report)
    if not force:
        existing = get_cached_summary(report)
        if existing is not None:
            return existing, True

    llm = get_llm_provider()
    if not llm.is_available():
        raise AccessibilityError(
            "AI summary cannot currently be generated because the language model provider is unavailable.",
            code="summary_provider_unavailable",
            http_status=503,
        )

    # Keep prompt within a comfortable token window without dropping warnings/assumptions.
    truncated_payload = serialized[:24000]
    base_user_prompt = (
        f"Summarize this business report in 150-250 words of plain, conversational English:\n\n{truncated_payload}"
    )

    timeout = float(settings.GUIDAI.get("RUN", {}).get("EXTERNAL_CALL_TIMEOUT_SECONDS", 45.0))
    ctx = CallContext(budget=CallBudget(4), timeout=timeout, retries=1)

    started = time.perf_counter()
    last_unverified: list[str] = []
    summary_text = ""
    llm_model = getattr(llm, "model", "")
    llm_provider_name = getattr(llm, "name", "llm")

    for attempt in range(2):
        user_prompt = base_user_prompt
        if attempt == 1 and last_unverified:
            user_prompt += (
                "\n\nIMPORTANT CORRECTION: Your previous summary contained numbers/percentages that do not "
                f"appear in the report: {', '.join(last_unverified)}. Remove or correct them so every single "
                "financial amount and percentage matches the report exactly."
            )
        try:
            result = llm.complete_json(
                system=SYSTEM_PROMPT,
                user=user_prompt,
                schema=ReportSummarySchema,
                schema_name="ReportSummary",
                ctx=ctx,
            )
        except ProviderError as exc:
            logger.warning("Report summary LLM error: %s", exc)
            raise AccessibilityError(
                f"AI summary generation failed: {exc}",
                code="summary_provider_error",
                http_status=503,
            ) from exc

        candidate = re.sub(r"https?://\S+", "", result.data.summary).strip()
        candidate = re.sub(r"\s+", " ", candidate)
        llm_model = result.model
        llm_provider_name = result.provider
        ok, unverified = validate_summary_grounding(candidate, serialized)
        summary_text = candidate
        last_unverified = unverified
        if ok:
            break

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if last_unverified:
        raise AccessibilityError(
            "Generated summary contained unverified financial values or percentages and was rejected: "
            + ", ".join(last_unverified),
            code="summary_validation_failed",
            http_status=422,
        )

    words = len(summary_text.split())
    obj, _ = ReportSummary.objects.update_or_create(
        report=report,
        source_version=report.version,
        content_hash=content_hash,
        prompt_version=SUMMARY_PROMPT_VERSION,
        defaults={
            "llm_provider": llm_provider_name,
            "llm_model": llm_model,
            "summary_text": summary_text,
            "word_count": words,
            "report_char_count": report_char_count,
            "summary_char_count": len(summary_text),
            "validation_status": ReportSummary.ValidationStatus.VERIFIED,
            "unverified_tokens": [],
            "generation_ms": elapsed_ms,
        },
    )
    return obj, False


def _generate_native_summary_via_llm(
    report,
    summary: ReportSummary,
    target_language: str,
) -> tuple[str, int, str, str, bool, list[str]] | None:
    """Ask the existing LLM to write the grounded summary directly in Telugu/Hindi.

    Returns ``None`` when the LLM is unavailable or fails so the caller can fall
    back to IndicTrans2.
    """
    llm = get_llm_provider()
    if not llm.is_available():
        return None

    serialized, _, _ = report_payload_and_hash(report)
    lang_label = language_name(target_language)
    native_system = (
        f"{SYSTEM_PROMPT}\n\n"
        f"IMPORTANT LANGUAGE REQUIREMENT: Write the `summary` value directly in natural, plain-language "
        f"{lang_label}. Keep all financial figures, currency symbols (₹), percentages (%), dates, business "
        "names, and locations exact and unchanged. Keep the JSON key named `summary`."
    )
    timeout = float(settings.GUIDAI.get("RUN", {}).get("EXTERNAL_CALL_TIMEOUT_SECONDS", 45.0))
    ctx = CallContext(budget=CallBudget(2), timeout=timeout, retries=1)
    t0 = time.perf_counter()
    try:
        result = llm.complete_json(
            system=native_system,
            user=(
                f"Summarize this business report directly in {lang_label} (150-250 words, conversational, "
                f"easy to understand aloud):\n\n{serialized[:24000]}"
            ),
            schema=ReportSummarySchema,
            schema_name="ReportSummary",
            ctx=ctx,
        )
    except ProviderError as exc:
        logger.warning("Direct native-language LLM summary failed (%s); will try IndicTrans2 fallback.", exc)
        return None

    candidate = re.sub(r"https?://\S+", "", result.data.summary).strip()
    candidate = re.sub(r"\s+", " ", candidate)
    if not has_script(candidate, target_language):
        logger.warning("Direct LLM summary did not return %s script; falling back to IndicTrans2.", target_language)
        return None
    ok, unverified = validate_summary_grounding(candidate, serialized)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return candidate, elapsed_ms, result.provider, result.model, ok, unverified


def get_or_translate_summary(
    summary: ReportSummary,
    target_language: str,
    *,
    force: bool = False,
) -> tuple[str, bool, int, str, str, bool, list[str]]:
    """Return localized summary text + metadata.

    Prefers direct native-language LLM generation (no IndicTrans2 round-trip latency).
    Falls back to IndicTrans2 if the LLM is unavailable or fails script/grounding checks.

    Returns ``(text, cached_hit, translation_ms, provider, model, preserved_ok, missing_tokens)``.
    """
    lang = normalize_locale(target_language)
    if lang.startswith("en"):
        return summary.summary_text, True, 0, "identity", "identity", True, []

    if not force:
        existing = TranslatedReportSummary.objects.filter(summary=summary, language=lang).first()
        if existing and existing.preserved_tokens_ok:
            return (
                existing.translated_text,
                True,
                existing.translation_ms,
                existing.provider,
                existing.model_name,
                True,
                [],
            )

    # 1. Preferred fast path: direct native-language summary from the configured LLM.
    direct = _generate_native_summary_via_llm(summary.report, summary, lang)
    if direct is not None:
        native_text, elapsed_ms, provider_name, model_name, ok, missing = direct
        if ok:
            TranslatedReportSummary.objects.update_or_create(
                summary=summary,
                language=lang,
                defaults={
                    "translated_text": native_text,
                    "provider": provider_name,
                    "model_name": model_name,
                    "preserved_tokens_ok": True,
                    "missing_tokens": [],
                    "translation_ms": elapsed_ms,
                },
            )
            return native_text, False, elapsed_ms, provider_name, model_name, True, []
        logger.warning("Direct native summary had unverified tokens %s; falling back to IndicTrans2.", missing)

    # 2. Optional fallback: IndicTrans2 sentence-by-sentence translation.
    t0 = time.perf_counter()
    # Split summary into sentences so IndicTrans2 (use_cache=False on CPU) never hits
    # quadratic O(N^2) latency on a single 200-word paragraph.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", summary.summary_text.strip()) if s.strip()]
    if not sentences:
        sentences = [summary.summary_text.strip()]

    translated_parts: list[str] = []
    all_missing: list[str] = []
    all_ok = True
    provider_name = "indictrans2"
    model_name = ""
    for sentence in sentences:
        part_res = translate_text_cached(
            text=sentence,
            source_language="en-IN",
            target_language=lang,
        )
        provider_name = part_res.provider
        model_name = part_res.model
        if part_res.preserved_tokens_ok:
            translated_parts.append(part_res.translated_text)
        else:
            all_ok = False
            all_missing.extend(part_res.missing_tokens)
            translated_parts.append(sentence)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    combined_text = " ".join(translated_parts).strip()

    if all_ok:
        TranslatedReportSummary.objects.update_or_create(
            summary=summary,
            language=lang,
            defaults={
                "translated_text": combined_text,
                "provider": provider_name,
                "model_name": model_name,
                "preserved_tokens_ok": True,
                "missing_tokens": [],
                "translation_ms": elapsed_ms,
            },
        )
    return (
        combined_text if all_ok else summary.summary_text,
        False,
        elapsed_ms,
        provider_name,
        model_name,
        all_ok,
        all_missing,
    )


def serialize_summary_payload(
    summary: ReportSummary,
    *,
    language: str,
    localized_text: str,
    summary_cached: bool,
    translation_cached: bool,
    translation_ms: int,
    translation_provider: str = "",
    translation_model: str = "",
    translation_error: str | None = None,
    preserved_tokens_ok: bool = True,
    missing_tokens: list[str] | None = None,
) -> dict[str, Any]:
    reduction_pct = 0.0
    if summary.report_char_count > 0:
        reduction_pct = round(
            max(0.0, (1.0 - (summary.summary_char_count / float(summary.report_char_count))) * 100.0), 1
        )
    return {
        "id": str(summary.id),
        "report_id": str(summary.report_id),
        "source_version": summary.source_version,
        "language": normalize_locale(language),
        "summary_text": localized_text,
        "original_summary": summary.summary_text,
        "word_count": summary.word_count,
        "report_char_count": summary.report_char_count,
        "summary_char_count": summary.summary_char_count,
        "reduction_percent": reduction_pct,
        "validation_status": summary.validation_status,
        "llm_provider": summary.llm_provider,
        "llm_model": summary.llm_model,
        "translation_provider": translation_provider,
        "translation_model": translation_model,
        "translation_error": translation_error,
        "preserved_tokens_ok": preserved_tokens_ok,
        "missing_tokens": missing_tokens or [],
        "summary_cached": summary_cached,
        "translation_cached": translation_cached,
        "generation_ms": summary.generation_ms,
        "translation_ms": translation_ms,
    }


def narrate_report_summary(
    report,
    *,
    language: str,
    voice: str = "default",
    speed: float = 1.0,
    response_format: str = "mp3",
) -> tuple[bytes, str, bool, str, bool, str]:
    """Generate/fetch audio strictly for the validated summary (never the full report)."""
    lang = normalize_locale(language)
    summary, _ = generate_or_get_summary(report, force=False)
    was_translated = False
    text_to_speak = summary.summary_text

    if not lang.startswith("en"):
        localized_text, _, _, _, _, ok, missing = get_or_translate_summary(summary, lang)
        if not ok:
            raise AccessibilityError(
                "Could not verify all numbers in the translated summary before generating audio: "
                + ", ".join(missing),
                code="translation_validation_failed",
                http_status=422,
            )
        text_to_speak = localized_text
        was_translated = True

    audio_bytes, content_type, cache_hit, provider_name = synthesize_with_cache(
        text=text_to_speak,
        language=lang,
        voice=voice,
        speed=speed,
        response_format=response_format,
        workspace=report.workspace,
        source_version=report.version,
        section_key="ai_summary",
    )
    return audio_bytes, content_type, cache_hit, provider_name, was_translated, lang
