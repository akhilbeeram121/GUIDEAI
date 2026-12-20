from __future__ import annotations

from rest_framework import serializers


class TranscribeRequestSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.CharField(max_length=16, required=False, allow_blank=True, default="auto")
    business_id = serializers.UUIDField(required=False, allow_null=True)
    prompt = serializers.CharField(max_length=500, required=False, allow_blank=True)
    translate_to_english = serializers.BooleanField(required=False, default=False)


class SpeakRequestSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=1, max_length=4000)
    language = serializers.CharField(max_length=16, required=False, default="en-IN")
    source_language = serializers.CharField(max_length=16, required=False, default="en-IN")
    auto_translate = serializers.BooleanField(required=False, default=False)
    voice = serializers.CharField(max_length=80, required=False, default="default")
    speed = serializers.FloatField(min_value=0.5, max_value=2.0, required=False, default=1.0)
    response_format = serializers.ChoiceField(choices=["mp3", "wav", "opus"], required=False, default="mp3")
    business_id = serializers.UUIDField(required=False, allow_null=True)
    section_key = serializers.CharField(max_length=64, required=False, default="custom")


class TranslateRequestSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=1, max_length=8000)
    source_language = serializers.CharField(max_length=16, required=False, default="en-IN")
    target_language = serializers.CharField(max_length=16)


class ReportTranslateSerializer(serializers.Serializer):
    target_language = serializers.CharField(max_length=16)
    source_language = serializers.CharField(max_length=16, required=False, default="en-IN")
    force = serializers.BooleanField(required=False, default=False)


class ReportNarrateSerializer(serializers.Serializer):
    section = serializers.ChoiceField(
        choices=["summary", "market", "competitors", "financials", "requirements", "risks", "roadmap", "full"],
        required=False,
        default="summary",
    )
    language = serializers.CharField(max_length=16, required=False, default="en-IN")
    voice = serializers.CharField(max_length=80, required=False, default="default")
    speed = serializers.FloatField(min_value=0.5, max_value=2.0, required=False, default=1.0)
    response_format = serializers.ChoiceField(choices=["mp3", "wav", "opus"], required=False, default="mp3")


class ReportSummaryRequestSerializer(serializers.Serializer):
    language = serializers.CharField(max_length=16, required=False, default="en-IN")
    force = serializers.BooleanField(required=False, default=False)


class ReportSummaryNarrateSerializer(serializers.Serializer):
    language = serializers.CharField(max_length=16, required=False, default="en-IN")
    voice = serializers.CharField(max_length=80, required=False, default="default")
    speed = serializers.FloatField(min_value=0.5, max_value=2.0, required=False, default=1.0)
    response_format = serializers.ChoiceField(choices=["mp3", "wav", "opus"], required=False, default="mp3")
