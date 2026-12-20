"""Core accessibility services: language registry, audio validation, speech normalization,
chunked TTS caching, report narration extraction, and field-safe translation.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import tempfile
import threading
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Any

from django.conf import settings

from apps.accessibility.exceptions import (
    AudioValidationError,
    TranslationValidationError,
    VoiceDisabledError,
)
from apps.accessibility.models import AudioCacheEntry, TranslatedReport
from apps.accessibility.providers import (
    get_stt_provider,
    get_translation_provider,
    get_tts_provider,
)
from apps.accessibility.pretranslated import lookup_pretranslated
from apps.accessibility.providers.base import SpeechSynthesisResult, TranslationResult
from apps.accessibility.speech_numbers import amount_to_spoken_rupees

logger = logging.getLogger(__name__)

_TRANSLATION_CACHE_MAX = 512
_TRANSLATION_CACHE: OrderedDict[str, TranslationResult] = OrderedDict()
_TRANSLATION_CACHE_LOCK = threading.Lock()


def translate_text_cached(*, text: str, source_language: str, target_language: str) -> TranslationResult:
    """Translate text via pretranslated dictionary or provider with a bounded in-memory LRU cache."""
    src = normalize_locale(source_language)
    tgt = normalize_locale(target_language)
    if src == tgt:
        return TranslationResult(
            translated_text=text,
            source_language=src,
            target_language=tgt,
            provider="identity",
            model="identity",
            preserved_tokens_ok=True,
        )
    if src.startswith("en"):
        fixed = lookup_pretranslated(text, tgt)
        if fixed is not None:
            return TranslationResult(
                translated_text=fixed,
                source_language=src,
                target_language=tgt,
                provider="pretranslated",
                model="dictionary",
                preserved_tokens_ok=True,
            )
    digest = hashlib.sha256(f"{src}|{tgt}|{text}".encode("utf-8")).hexdigest()
    with _TRANSLATION_CACHE_LOCK:
        cached = _TRANSLATION_CACHE.get(digest)
        if cached is not None:
            _TRANSLATION_CACHE.move_to_end(digest)
            return cached
    result = get_translation_provider().translate(text=text, source_language=src, target_language=tgt)
    if result.preserved_tokens_ok:
        with _TRANSLATION_CACHE_LOCK:
            _TRANSLATION_CACHE[digest] = result
            while len(_TRANSLATION_CACHE) > _TRANSLATION_CACHE_MAX:
                _TRANSLATION_CACHE.popitem(last=False)
    return result

# Language registry (initial supported set: English, Telugu, Hindi)
LANGUAGES: dict[str, dict[str, str]] = {
    "en-IN": {
        "code": "en-IN",
        "iso639": "en",
        "flores": "eng_Latn",
        "name": "English",
        "native_name": "English (India)",
    },
    "te-IN": {
        "code": "te-IN",
        "iso639": "te",
        "flores": "tel_Telu",
        "name": "Telugu",
        "native_name": "తెలుగు",
    },
    "hi-IN": {
        "code": "hi-IN",
        "iso639": "hi",
        "flores": "hin_Deva",
        "name": "Hindi",
        "native_name": "हिन्दी",
    },
}

ALLOWED_AUDIO_EXTENSIONS = {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".flac", ".mp4", ".mpeg", ".mpga"}
ALLOWED_AUDIO_MIME_PREFIXES = (
    "audio/",
    "video/webm",
    "video/mp4",
    "application/octet-stream",
)

# Fields inside BusinessReport.sections that contain human-readable prose and may be translated.
# Numeric fields, IDs, URLs, evidence IDs, dates, status codes, and keys are NEVER translated.
TRANSLATABLE_KEYS = {
    "title",
    "summary",
    "statement",
    "explanation",
    "explanations",
    "name",
    "description",
    "label",
    "status_label",
    "recommendation",
    "recommendations",
    "note",
    "notes",
    "reason",
    "risk",
    "risks",
    "mitigation",
    "action",
    "actions",
    "warnings",
    "assumptions",
    "next_step",
    "next_steps",
    "overview",
}

PRESERVE_KEYS = {
    "id",
    "url",
    "official_url",
    "source_url",
    "evidence_ids",
    "status",
    "code",
    "key",
    "currency",
    "locale",
    "created_at",
    "updated_at",
    "accessed_at",
    "date",
    "due_date",
    "version",
    "revision",
    "is_demo",
    "provider",
    "model",
}

PRESERVE_EXACT_VALUES = {"unknown", "unverified", "unavailable", "demo data", "n/a"}


def ensure_voice_enabled() -> None:
    if not settings.GUIDAI["ACCESSIBILITY"]["VOICE_ENABLED"]:
        raise VoiceDisabledError("Voice Assist is currently disabled in server configuration.")


def supported_languages() -> list[dict[str, str]]:
    configured = settings.GUIDAI["ACCESSIBILITY"]["SUPPORTED_LANGUAGES"]
    out: list[dict[str, str]] = []
    for code in configured:
        if code in LANGUAGES:
            out.append(dict(LANGUAGES[code]))
    if not out:
        out = [dict(LANGUAGES["en-IN"])]
    return out


def normalize_locale(code: str | None) -> str:
    default_lang = settings.GUIDAI["ACCESSIBILITY"]["DEFAULT_LANGUAGE"]
    if not code:
        return default_lang
    c = code.strip()
    if c in LANGUAGES:
        return c
    low = c.lower()
    for lang_code, meta in LANGUAGES.items():
        if low == lang_code.lower() or low == meta["iso639"]:
            return lang_code
    return default_lang


def validate_audio_upload(uploaded_file) -> tuple[bytes, str, str, float | None]:
    """Validate uploaded audio file for size, extension, MIME type, non-empty content, and WAV duration."""
    if uploaded_file is None:
        raise AudioValidationError("No audio file was provided.")

    cfg = settings.GUIDAI["ACCESSIBILITY"]
    max_bytes = int(cfg["AUDIO_MAX_SIZE_MB"]) * 1024 * 1024
    max_duration = float(cfg["AUDIO_MAX_DURATION_SECONDS"])

    filename = os.path.basename(getattr(uploaded_file, "name", "") or "recording.webm")
    ext = Path(filename).suffix.lower()
    content_type = (getattr(uploaded_file, "content_type", "") or "audio/webm").split(";")[0].strip().lower()

    if ext and ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise AudioValidationError(
            f"Unsupported audio format '{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}."
        )
    if content_type and not any(content_type.startswith(p) for p in ALLOWED_AUDIO_MIME_PREFIXES):
        raise AudioValidationError(f"Unsupported audio MIME type '{content_type}'.")

    if getattr(uploaded_file, "size", 0) and uploaded_file.size > max_bytes:
        raise AudioValidationError(
            f"Audio file exceeds the {cfg['AUDIO_MAX_SIZE_MB']} MB size limit."
        )

    raw = uploaded_file.read()
    if not raw:
        raise AudioValidationError("The recording is empty. Please speak clearly and try again.")
    if len(raw) > max_bytes:
        raise AudioValidationError(
            f"Audio file exceeds the {cfg['AUDIO_MAX_SIZE_MB']} MB size limit."
        )

    duration_seconds: float | None = None
    if ext == ".wav" or content_type == "audio/wav":
        try:
            with wave.open(io.BytesIO(raw), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    duration_seconds = frames / float(rate)
        except Exception:
            duration_seconds = None
        if duration_seconds is not None and duration_seconds > max_duration:
            raise AudioValidationError(
                f"Recording is {duration_seconds:.0f}s long, exceeding the {int(max_duration)}s limit."
            )

    return raw, filename, content_type, duration_seconds


def normalize_text_for_speech(text: str, language: str = "en-IN") -> str:
    """Normalize currency amounts into Indian-system spoken words, percentages, URLs, and whitespace."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    lang = normalize_locale(language)
    if lang == "te-IN":
        percent_word = " శాతం"
    elif lang == "hi-IN":
        percent_word = " प्रतिशत"
    else:
        percent_word = " percent"

    cleaned = re.sub(r"https?://\S+", "official source link", cleaned)
    cleaned = re.sub(
        r"(?:₹|Rs\.?|INR)\s*(\d[\d,]*(?:\.\d+)?)",
        lambda m: amount_to_spoken_rupees(m.group(1), lang),
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"(\d+(?:\.\d+)?)\s*%", lambda m: f"{m.group(1)}{percent_word}", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_text_for_tts(text: str, max_chars: int = 1800) -> list[str]:
    """Split long report text on sentence boundaries so chunks stay well under VoiceStudio's 4096-char limit."""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []
    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    # Fallback hard split if a single sentence exceeds max_chars
    final: list[str] = []
    for chunk in chunks:
        while len(chunk) > max_chars:
            final.append(chunk[:max_chars])
            chunk = chunk[max_chars:]
        if chunk:
            final.append(chunk)
    return final


def _voice_cache_root() -> Path:
    base = Path(getattr(settings, "MEDIA_ROOT", None) or (Path(settings.BASE_DIR) / "media"))
    root = base / "voice_cache"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _build_cache_key(
    *,
    workspace_id: str,
    source_version: int,
    section_key: str,
    language: str,
    voice: str,
    speed: float,
    text: str,
    provider: str = "",
) -> tuple[str, str]:
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    raw_key = f"{workspace_id}|v{source_version}|{section_key}|{provider}|{language}|{voice}|{speed:.2f}|{content_hash}"
    cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return cache_key, content_hash


def synthesize_with_cache(
    *,
    text: str,
    language: str,
    voice: str = "default",
    speed: float = 1.0,
    response_format: str = "mp3",
    workspace=None,
    source_version: int = 0,
    section_key: str = "custom",
    provider_override: str | None = None,
) -> tuple[bytes, str, bool, str]:
    """Synthesize speech via TTS provider, caching privately per workspace when workspace is supplied.

    Returns ``(audio_bytes, content_type, cache_hit, provider_name)``.
    """
    ensure_voice_enabled()
    lang = normalize_locale(language)
    speech_text = normalize_text_for_speech(text, lang)
    if not speech_text:
        raise AudioValidationError("No speakable text provided.")
    clamped_speed = max(0.5, min(2.0, float(speed)))
    chosen_voice = (voice or "default").strip()
    tts = get_tts_provider(provider_override=provider_override)

    cache_key = ""
    content_hash = ""
    if workspace is not None:
        cache_key, content_hash = _build_cache_key(
            workspace_id=str(workspace.id),
            source_version=int(source_version),
            section_key=section_key,
            language=lang,
            voice=chosen_voice,
            speed=clamped_speed,
            text=speech_text,
            provider=getattr(tts, "name", ""),
        )
        existing = AudioCacheEntry.objects.filter(cache_key=cache_key, workspace=workspace).first()
        if existing and Path(existing.file_path).is_file():
            return Path(existing.file_path).read_bytes(), existing.mime_type, True, existing.provider

    chunks = split_text_for_tts(speech_text, max_chars=1800)
    if not chunks:
        raise AudioValidationError("No speakable text provided.")

    # Synthesize first chunk (for very long reports, callers should narrate section by section).
    result: SpeechSynthesisResult = tts.synthesize(
        text=chunks[0],
        voice=chosen_voice,
        language=lang,
        speed=clamped_speed,
        response_format=response_format,
    )

    if workspace is not None and cache_key:
        ws_dir = _voice_cache_root() / str(workspace.id)
        ws_dir.mkdir(parents=True, exist_ok=True)
        ext = "wav" if "wav" in result.content_type else "mp3"
        target = ws_dir / f"{cache_key}.{ext}"
        # Atomic temp write inside the workspace cache folder
        fd, tmp_name = tempfile.mkstemp(dir=str(ws_dir), suffix=f".{ext}.tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(result.audio_bytes)
            os.replace(tmp_name, target)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        AudioCacheEntry.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                "workspace": workspace,
                "source_version": int(source_version),
                "section_key": section_key,
                "language": lang,
                "voice": chosen_voice,
                "speed": clamped_speed,
                "content_hash": content_hash,
                "mime_type": result.content_type,
                "file_path": str(target),
                "byte_size": len(result.audio_bytes),
                "provider": result.provider,
            },
        )

    return result.audio_bytes, result.content_type, False, result.provider


def extract_report_section_text(report, section_key: str = "summary", sections_override: dict | None = None) -> str:
    """Build simple, faithful, source-aware narration text for one report section."""
    sections = sections_override if sections_override is not None else (report.sections or {})
    key = (section_key or "summary").lower()
    parts: list[str] = []

    if key == "summary":
        parts.append(f"{report.title}. Version {report.version}. Status: {report.status}.")
        if report.warnings:
            parts.append("Key warnings: " + " ".join(str(w) for w in report.warnings[:3]))
        market = sections.get("market") or {}
        for finding in (market.get("findings") or [])[:2]:
            stmt = finding.get("statement")
            if stmt:
                parts.append(str(stmt))
        financials = sections.get("financials") or {}
        for product in (financials.get("products") or [])[:2]:
            for line in (product.get("explanations") or [])[:2]:
                parts.append(str(line))
        if not report.warnings and not market.get("findings") and not financials.get("products"):
            parts.append("Open each section to listen to detailed findings.")
    elif key == "market":
        market = sections.get("market") or {}
        parts.append("Market analysis.")
        for finding in market.get("findings") or []:
            stmt = finding.get("statement")
            label = finding.get("label") or ""
            if stmt:
                parts.append(f"{label}: {stmt}" if label else str(stmt))
        if len(parts) == 1:
            parts.append("Market findings are not yet available or marked unknown.")
    elif key == "competitors":
        comp = sections.get("competitors") or {}
        parts.append("Competitor analysis.")
        for item in comp.get("competitors") or comp.get("findings") or []:
            text = item.get("statement") or item.get("name") or item.get("description")
            if text:
                parts.append(str(text))
        if len(parts) == 1:
            parts.append("Competitor findings are not yet available or marked unknown.")
    elif key == "financials":
        fin = sections.get("financials") or {}
        parts.append("Financial feasibility.")
        for product in fin.get("products") or []:
            name = product.get("name") or "Product"
            parts.append(f"For {name}:")
            for line in product.get("explanations") or []:
                parts.append(str(line))
        if len(parts) == 1:
            parts.append("Financial calculations are unavailable until required inputs are confirmed.")
    elif key == "requirements":
        req_sec = sections.get("requirements") or {}
        parts.append("Compliance and licensing requirements. Confirm all requirements with the issuing authority.")
        for req in req_sec.get("requirements") or []:
            name = req.get("name") or ""
            status_label = req.get("status_label") or req.get("status") or ""
            if name:
                parts.append(f"{name}: {status_label}.")
        if len(parts) == 1:
            parts.append("No requirements were listed in this report.")
    elif key == "risks":
        parts.append("Business risks and warnings.")
        for w in report.warnings or []:
            parts.append(str(w))
        for a in report.assumptions or []:
            parts.append(f"Assumption: {a}")
        if len(parts) == 1:
            parts.append("No specific warnings were recorded in this report.")
    elif key == "roadmap":
        rm = sections.get("roadmap") or {}
        parts.append("Thirty, sixty, and ninety day roadmap.")
        for phase in rm.get("phases") or rm.get("tasks") or []:
            title = phase.get("title") or phase.get("name") or ""
            desc = phase.get("description") or ""
            if title:
                parts.append(f"{title}. {desc}".strip())
        if len(parts) == 1:
            parts.append("No roadmap actions were saved in this report.")
    elif key == "full":
        for sub in ("summary", "market", "competitors", "financials", "requirements", "risks", "roadmap"):
            parts.append(extract_report_section_text(report, sub, sections_override=sections))
    else:
        raise AudioValidationError(f"Unknown report section '{section_key}'.")

    return " ".join(p.strip() for p in parts if p and p.strip())


def _should_skip_translation(text: str) -> bool:
    stripped = text.strip()
    if not stripped or len(stripped) < 2:
        return True
    if stripped.lower() in PRESERVE_EXACT_VALUES:
        return True
    if stripped.startswith(("http://", "https://")):
        return True
    return False


def _translate_value(value: Any, *, key_name: str, src: str, tgt: str, provider, untranslated: list[str], path: str) -> Any:
    if key_name in PRESERVE_KEYS:
        return value
    if isinstance(value, str):
        if key_name in TRANSLATABLE_KEYS and not _should_skip_translation(value):
            res: TranslationResult = provider.translate(text=value, source_language=src, target_language=tgt)
            if not res.preserved_tokens_ok:
                untranslated.append(path)
                return value  # Retain original when preserved tokens fail validation
            return res.translated_text
        return value
    if isinstance(value, list):
        return [
            _translate_value(item, key_name=key_name, src=src, tgt=tgt, provider=provider, untranslated=untranslated, path=f"{path}[{idx}]")
            for idx, item in enumerate(value)
        ]
    if isinstance(value, dict):
        return {
            k: _translate_value(v, key_name=k, src=src, tgt=tgt, provider=provider, untranslated=untranslated, path=f"{path}.{k}" if path else k)
            for k, v in value.items()
        }
    return value


def translate_report_object(report, target_language: str, source_language: str = "en-IN") -> TranslatedReport:
    """Translate human-readable fields of a BusinessReport into target_language without modifying the original."""
    tgt = normalize_locale(target_language)
    src = normalize_locale(source_language)
    if tgt == src:
        raise TranslationValidationError("Target language matches the source language.")

    provider = get_translation_provider()
    untranslated: list[str] = []

    title_res = provider.translate(text=report.title, source_language=src, target_language=tgt)
    title_out = title_res.translated_text if title_res.preserved_tokens_ok else report.title
    if not title_res.preserved_tokens_ok:
        untranslated.append("title")

    translated_sections = _translate_value(
        report.sections or {},
        key_name="",
        src=src,
        tgt=tgt,
        provider=provider,
        untranslated=untranslated,
        path="sections",
    )
    translated_warnings = _translate_value(
        report.warnings or [],
        key_name="warnings",
        src=src,
        tgt=tgt,
        provider=provider,
        untranslated=untranslated,
        path="warnings",
    )
    translated_assumptions = _translate_value(
        report.assumptions or [],
        key_name="assumptions",
        src=src,
        tgt=tgt,
        provider=provider,
        untranslated=untranslated,
        path="assumptions",
    )

    if not untranslated:
        validation_status = TranslatedReport.ValidationStatus.VERIFIED
    elif len(untranslated) < 5:
        validation_status = TranslatedReport.ValidationStatus.PARTIAL
    else:
        validation_status = TranslatedReport.ValidationStatus.FAILED

    obj, _ = TranslatedReport.objects.update_or_create(
        report=report,
        language=tgt,
        defaults={
            "source_version": report.version,
            "title": title_out[:250],
            "sections": translated_sections,
            "warnings": translated_warnings,
            "assumptions": translated_assumptions,
            "provider": provider.name,
            "model_name": title_res.model,
            "validation_status": validation_status,
            "untranslated_fields": untranslated,
        },
    )
    return obj


def accessibility_health_summary() -> dict[str, Any]:
    cfg = settings.GUIDAI["ACCESSIBILITY"]
    stt = get_stt_provider()
    tts = get_tts_provider()
    translator = get_translation_provider()
    return {
        "voice_enabled": bool(cfg["VOICE_ENABLED"]),
        "default_language": cfg["DEFAULT_LANGUAGE"],
        "supported_languages": supported_languages(),
        "audio_max_size_mb": int(cfg["AUDIO_MAX_SIZE_MB"]),
        "audio_max_duration_seconds": int(cfg["AUDIO_MAX_DURATION_SECONDS"]),
        "stt": stt.health().as_dict(),
        "tts": tts.health().as_dict(),
        "translation": translator.health().as_dict(),
    }
