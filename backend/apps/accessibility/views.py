"""DRF views for GuidAI Voice Assist & multilingual accessibility endpoints."""

from __future__ import annotations

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accessibility.exceptions import AccessibilityError, TranslationProviderUnavailable
from apps.accessibility.models import TranslatedReport, VoiceTranscriptLog
from apps.accessibility.permissions import resolve_owned_report, resolve_owned_workspace
from apps.accessibility.providers import get_stt_fallback_provider, get_stt_provider, get_translation_provider, get_tts_provider
from apps.accessibility.serializers import (
    ReportNarrateSerializer,
    ReportSummaryNarrateSerializer,
    ReportSummaryRequestSerializer,
    ReportTranslateSerializer,
    SpeakRequestSerializer,
    TranscribeRequestSerializer,
    TranslateRequestSerializer,
)
from apps.accessibility.services import (
    accessibility_health_summary,
    ensure_voice_enabled,
    extract_report_section_text,
    normalize_locale,
    supported_languages,
    synthesize_with_cache,
    translate_report_object,
    translate_text_cached,
    validate_audio_upload,
)
from apps.accessibility.summary_service import (
    generate_or_get_summary,
    get_cached_summary,
    get_or_translate_summary,
    narrate_report_summary,
    serialize_summary_payload,
)
from apps.common.envelope import envelope, error_payload


def _handle_accessibility_error(exc: AccessibilityError) -> Response:
    return Response(
        error_payload([{"code": exc.code, "message": str(exc)}]),
        status=exc.http_status,
    )


class AccessibilityHealthView(APIView):
    @extend_schema(summary="VoiceStudio and translation provider health")
    def get(self, request):
        return envelope(accessibility_health_summary())


class AccessibilityLanguagesView(APIView):
    @extend_schema(summary="Supported accessibility languages")
    def get(self, request):
        return envelope({"languages": supported_languages()})


class AccessibilityVoicesView(APIView):
    @extend_schema(summary="List available VoiceStudio TTS voices")
    def get(self, request):
        try:
            ensure_voice_enabled()
            voices = get_tts_provider().list_voices()
            return envelope({"voices": [v.as_dict() for v in voices]})
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class TranscribeView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_stt"

    @extend_schema(request=TranscribeRequestSerializer, summary="Transcribe uploaded speech audio via VoiceStudio")
    def post(self, request):
        serializer = TranscribeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            ensure_voice_enabled()
            workspace = resolve_owned_workspace(request, data.get("business_id"))
            raw, filename, content_type, duration_s = validate_audio_upload(data["audio"])
            req_lang = (data.get("language") or "auto").strip()
            stt = get_stt_provider()
            warnings: list[str] = []
            try:
                result = stt.transcribe(
                    audio_bytes=raw,
                    filename=filename,
                    content_type=content_type,
                    language=None if req_lang.lower() == "auto" else req_lang,
                    prompt=data.get("prompt") or None,
                )
            except AccessibilityError as primary_exc:
                fallback = get_stt_fallback_provider()
                if fallback is None:
                    raise
                warnings.append(
                    f"Primary STT ({stt.name}) unavailable ({primary_exc}); fell back to {fallback.name}."
                )
                result = fallback.transcribe(
                    audio_bytes=raw,
                    filename=filename,
                    content_type=content_type,
                    language=None if req_lang.lower() == "auto" else req_lang,
                    prompt=data.get("prompt") or None,
                )

            english_translation = ""
            translation_provider = ""
            detected_locale = normalize_locale(result.language or req_lang)

            if data.get("translate_to_english") and result.text and not detected_locale.startswith("en"):
                try:
                    t_res = get_translation_provider().translate(
                        text=result.text,
                        source_language=detected_locale,
                        target_language="en-IN",
                    )
                    if t_res.preserved_tokens_ok:
                        english_translation = t_res.translated_text
                        translation_provider = t_res.provider
                    else:
                        warnings.append(
                            "Some numbers or identifiers could not be verified in the translation; please review carefully."
                        )
                except TranslationProviderUnavailable as exc:
                    warnings.append(str(exc))

            log = VoiceTranscriptLog.objects.create(
                workspace=workspace,
                user=request.user,
                language_requested=req_lang,
                language_detected=result.language or "",
                original_transcript=result.text,
                english_translation=english_translation,
                translation_provider=translation_provider,
                stt_provider=result.provider,
                model_name=result.model,
                duration_seconds=result.duration_seconds if result.duration_seconds is not None else duration_s,
            )
            return envelope(
                {
                    "id": str(log.id),
                    "transcript": result.text,
                    "original_transcript": result.text,
                    "english_translation": english_translation,
                    "language": result.language,
                    "language_locale": detected_locale,
                    "provider": result.provider,
                    "model": result.model,
                    "duration_seconds": log.duration_seconds,
                    "segments": result.segments,
                },
                warnings=warnings,
                status=status.HTTP_200_OK,
            )
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class SpeakView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_tts"

    @extend_schema(request=SpeakRequestSerializer, summary="Synthesize speech audio via VoiceStudio")
    def post(self, request):
        serializer = SpeakRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            workspace = resolve_owned_workspace(request, data.get("business_id"))
            text_to_speak = data["text"]
            target_lang = normalize_locale(data["language"])
            source_lang = normalize_locale(data.get("source_language", "en-IN"))
            was_translated = False
            if data.get("auto_translate") and target_lang != source_lang:
                t_res = translate_text_cached(
                    text=text_to_speak,
                    source_language=source_lang,
                    target_language=target_lang,
                )
                if not t_res.preserved_tokens_ok:
                    return Response(
                        error_payload([{"code": "translation_validation_failed", "message": "Could not safely verify numbers/links in the translated speech text."}]),
                        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                text_to_speak = t_res.translated_text
                was_translated = True
            audio_bytes, content_type, cache_hit, provider_name = synthesize_with_cache(
                text=text_to_speak,
                language=target_lang,
                voice=data["voice"],
                speed=data["speed"],
                response_format=data["response_format"],
                workspace=workspace,
                section_key=data["section_key"],
            )
            response = HttpResponse(audio_bytes, content_type=content_type)
            response["X-GuidAI-Voice-Provider"] = provider_name
            response["X-GuidAI-Cache-Hit"] = "true" if cache_hit else "false"
            response["X-GuidAI-Translated"] = "true" if was_translated else "false"
            response["X-GuidAI-Language"] = target_lang
            response["Cache-Control"] = "private, max-age=3600"
            return response
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class TranslateView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_translate"

    @extend_schema(request=TranslateRequestSerializer, summary="Translate text via self-hosted IndicTrans2")
    def post(self, request):
        serializer = TranslateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            result = translate_text_cached(
                text=data["text"],
                source_language=data["source_language"],
                target_language=data["target_language"],
            )
            warnings = []
            if not result.preserved_tokens_ok:
                warnings.append(
                    "One or more numbers, currency amounts, or links could not be verified after translation."
                )
            return envelope(
                {
                    "original_text": data["text"],
                    "translated_text": result.translated_text if result.preserved_tokens_ok else data["text"],
                    "source_language": result.source_language,
                    "target_language": result.target_language,
                    "provider": result.provider,
                    "model": result.model,
                    "preserved_tokens_ok": result.preserved_tokens_ok,
                    "missing_tokens": result.missing_tokens,
                },
                warnings=warnings,
            )
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class ReportTranslateView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_translate"

    @extend_schema(request=ReportTranslateSerializer, summary="Translate a report into a regional language without overwriting the original")
    def post(self, request, report_id):
        report = resolve_owned_report(request, report_id)
        serializer = ReportTranslateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        target_lang = normalize_locale(data["target_language"])
        try:
            if not data.get("force"):
                cached = TranslatedReport.objects.filter(report=report, language=target_lang).first()
                if cached and cached.validation_status != TranslatedReport.ValidationStatus.FAILED:
                    return envelope(
                        {
                            "report_id": str(report.id),
                            "source_version": cached.source_version,
                            "language": cached.language,
                            "title": cached.title,
                            "sections": cached.sections,
                            "warnings": cached.warnings,
                            "assumptions": cached.assumptions,
                            "provider": cached.provider,
                            "model": cached.model_name,
                            "validation_status": cached.validation_status,
                            "untranslated_fields": cached.untranslated_fields,
                            "cached": True,
                        }
                    )
            translated = translate_report_object(report, target_lang, data["source_language"])
            warnings = []
            if translated.untranslated_fields:
                warnings.append(
                    f"{len(translated.untranslated_fields)} field(s) retained original text because validation failed."
                )
            return envelope(
                {
                    "report_id": str(report.id),
                    "source_version": translated.source_version,
                    "language": translated.language,
                    "title": translated.title,
                    "sections": translated.sections,
                    "warnings": translated.warnings,
                    "assumptions": translated.assumptions,
                    "provider": translated.provider,
                    "model": translated.model_name,
                    "validation_status": translated.validation_status,
                    "untranslated_fields": translated.untranslated_fields,
                    "cached": False,
                },
                warnings=warnings,
            )
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class ReportNarrateView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_tts"

    @extend_schema(request=ReportNarrateSerializer, summary="Narrate a report section via VoiceStudio")
    def post(self, request, report_id):
        report = resolve_owned_report(request, report_id)
        serializer = ReportNarrateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        lang = normalize_locale(data["language"])
        try:
            sections_override = None
            was_translated = False
            if not lang.startswith("en"):
                translated = TranslatedReport.objects.filter(report=report, language=lang).first()
                if translated and translated.validation_status != TranslatedReport.ValidationStatus.FAILED:
                    sections_override = translated.sections
                    was_translated = True
            text = extract_report_section_text(report, data["section"], sections_override=sections_override)
            if not lang.startswith("en") and not was_translated:
                # Never silently speak English text with a regional language tag.
                t_res = translate_text_cached(text=text, source_language="en-IN", target_language=lang)
                if not t_res.preserved_tokens_ok:
                    return Response(
                        error_payload([{"code": "translation_validation_failed", "message": "Could not safely verify numbers/links in the translated report narration."}]),
                        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                text = t_res.translated_text
                was_translated = True
            audio_bytes, content_type, cache_hit, provider_name = synthesize_with_cache(
                text=text,
                language=lang,
                voice=data["voice"],
                speed=data["speed"],
                response_format=data["response_format"],
                workspace=report.workspace,
                source_version=report.version,
                section_key=data["section"],
            )
            response = HttpResponse(audio_bytes, content_type=content_type)
            response["X-GuidAI-Voice-Provider"] = provider_name
            response["X-GuidAI-Cache-Hit"] = "true" if cache_hit else "false"
            response["X-GuidAI-Section"] = data["section"]
            response["X-GuidAI-Translated"] = "true" if was_translated else "false"
            response["X-GuidAI-Language"] = lang
            response["Cache-Control"] = "private, max-age=3600"
            return response
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class ReportSummaryView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_translate"

    @extend_schema(summary="Get cached AI business summary for a report")
    def get(self, request, report_id):
        report = resolve_owned_report(request, report_id)
        lang = normalize_locale(request.query_params.get("language") or "en-IN")
        summary = get_cached_summary(report)
        if summary is None:
            return envelope(None)
        if lang.startswith("en"):
            return envelope(
                serialize_summary_payload(
                    summary,
                    language=lang,
                    localized_text=summary.summary_text,
                    summary_cached=True,
                    translation_cached=True,
                    translation_ms=0,
                    translation_provider="identity",
                    translation_model="identity",
                )
            )
        from apps.accessibility.models import TranslatedReportSummary

        cached_tr = TranslatedReportSummary.objects.filter(summary=summary, language=lang).first()
        if cached_tr and cached_tr.preserved_tokens_ok:
            return envelope(
                serialize_summary_payload(
                    summary,
                    language=lang,
                    localized_text=cached_tr.translated_text,
                    summary_cached=True,
                    translation_cached=True,
                    translation_ms=cached_tr.translation_ms,
                    translation_provider=cached_tr.provider,
                    translation_model=cached_tr.model_name,
                )
            )
        return envelope(
            serialize_summary_payload(
                summary,
                language=lang,
                localized_text=summary.summary_text,
                summary_cached=True,
                translation_cached=False,
                translation_ms=0,
            )
        )

    @extend_schema(
        request=ReportSummaryRequestSerializer,
        summary="Generate (or reuse) a grounded AI business summary and optionally translate only the summary",
    )
    def post(self, request, report_id):
        report = resolve_owned_report(request, report_id)
        serializer = ReportSummaryRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        lang = normalize_locale(data["language"])
        try:
            summary, summary_cached = generate_or_get_summary(report, force=data["force"])
            translation_error = None
            translation_cached = True
            translation_ms = 0
            translation_provider = "identity"
            translation_model = "identity"
            preserved_ok = True
            missing_tokens: list[str] = []
            localized_text = summary.summary_text
            warnings: list[str] = []

            if not lang.startswith("en"):
                try:
                    (
                        localized_text,
                        translation_cached,
                        translation_ms,
                        translation_provider,
                        translation_model,
                        preserved_ok,
                        missing_tokens,
                    ) = get_or_translate_summary(summary, lang, force=data["force"])
                    if not preserved_ok:
                        translation_error = (
                            "Some numbers or links could not be verified after translation; original English summary is retained."
                        )
                        warnings.append(translation_error)
                except AccessibilityError as exc:
                    translation_error = str(exc)
                    translation_cached = False
                    preserved_ok = False
                    warnings.append(translation_error)

            return envelope(
                serialize_summary_payload(
                    summary,
                    language=lang,
                    localized_text=localized_text,
                    summary_cached=summary_cached,
                    translation_cached=translation_cached,
                    translation_ms=translation_ms,
                    translation_provider=translation_provider,
                    translation_model=translation_model,
                    translation_error=translation_error,
                    preserved_tokens_ok=preserved_ok,
                    missing_tokens=missing_tokens,
                ),
                warnings=warnings,
            )
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)


class ReportSummaryNarrateView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_tts"

    @extend_schema(
        request=ReportSummaryNarrateSerializer,
        summary="Narrate only the validated AI business summary via VoiceStudio",
    )
    def post(self, request, report_id):
        report = resolve_owned_report(request, report_id)
        serializer = ReportSummaryNarrateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            audio_bytes, content_type, cache_hit, provider_name, was_translated, lang = narrate_report_summary(
                report,
                language=data["language"],
                voice=data["voice"],
                speed=data["speed"],
                response_format=data["response_format"],
            )
            response = HttpResponse(audio_bytes, content_type=content_type)
            response["X-GuidAI-Voice-Provider"] = provider_name
            response["X-GuidAI-Cache-Hit"] = "true" if cache_hit else "false"
            response["X-GuidAI-Translated"] = "true" if was_translated else "false"
            response["X-GuidAI-Language"] = lang
            response["X-GuidAI-Section"] = "ai_summary"
            response["Cache-Control"] = "private, max-age=3600"
            return response
        except AccessibilityError as exc:
            return _handle_accessibility_error(exc)
