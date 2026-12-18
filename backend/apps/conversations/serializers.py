from __future__ import annotations

from rest_framework import serializers

from apps.conversations.models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "role", "content", "metadata", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    business_id = serializers.UUIDField(source="workspace_id", read_only=True)
    message_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ["id", "business_id", "kind", "title", "status", "created_at", "updated_at", "message_count", "last_message"]

    def get_message_count(self, obj) -> int:
        return obj.messages.count()

    def get_last_message(self, obj) -> dict | None:
        message = obj.messages.order_by("-created_at").first()
        return {"role": message.role, "content": message.content[:160], "created_at": message.created_at} if message else None


class ConversationDetailSerializer(ConversationSerializer):
    messages = MessageSerializer(many=True, read_only=True)

    class Meta(ConversationSerializer.Meta):
        fields = ConversationSerializer.Meta.fields + ["messages"]


class ConversationCreateSerializer(serializers.Serializer):
    business_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=[Conversation.Kind.FOLLOWUP], default=Conversation.Kind.FOLLOWUP)
    title = serializers.CharField(max_length=160, required=False, allow_blank=True)


class StructuredAnswerSerializer(serializers.Serializer):
    field = serializers.CharField(max_length=60, required=False)
    value = serializers.JSONField(required=False, allow_null=True)


class MessageCreateSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=4000, required=False, allow_blank=True, trim_whitespace=True)
    answer = StructuredAnswerSerializer(required=False)
    action = serializers.ChoiceField(choices=["unknown", "skip", "back"], required=False)

    def validate(self, attrs):
        if not attrs.get("content") and not attrs.get("answer") and not attrs.get("action"):
            raise serializers.ValidationError({"content": ["Type a message, choose an option or use a control."]})
        return attrs
