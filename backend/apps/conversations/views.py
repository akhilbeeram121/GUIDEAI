from __future__ import annotations

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.agents.business_understanding.onboarding import progress
from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin, owned_workspace
from apps.conversations.followup import FollowupService
from apps.conversations.models import Conversation
from apps.conversations.onboarding import handle_turn, onboarding_conversation
from apps.conversations.serializers import (
    ConversationCreateSerializer,
    ConversationDetailSerializer,
    ConversationSerializer,
    MessageCreateSerializer,
)


def _owned_conversation(request, conversation_id) -> Conversation:
    return get_object_or_404(Conversation.objects.select_related("workspace", "workspace__profile"), id=conversation_id, workspace__owner=request.user)


class ConversationCreateView(APIView):
    @extend_schema(request=ConversationCreateSerializer, responses=ConversationSerializer, summary="Start a business conversation")
    def post(self, request):
        serializer = ConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workspace = owned_workspace(request, serializer.validated_data["business_id"])
        conversation = Conversation.objects.create(workspace=workspace, kind=serializer.validated_data["kind"], title=serializer.validated_data.get("title", ""))
        return envelope(ConversationSerializer(conversation).data, status=status.HTTP_201_CREATED)


class WorkspaceConversationsView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ConversationSerializer(many=True), summary="List conversations for a business")
    def get(self, request, business_id):
        qs = self.get_workspace().conversations.all()
        kind = request.query_params.get("kind")
        if kind:
            qs = qs.filter(kind=kind)
        return envelope(ConversationSerializer(qs, many=True).data)


class OnboardingView(WorkspaceScopedMixin, APIView):
    @extend_schema(summary="Resume the onboarding conversation (saved draft)")
    def get(self, request, business_id):
        workspace = self.get_workspace()
        conversation = onboarding_conversation(workspace)
        state = workspace.profile.onboarding_state or {}
        return envelope(
            {
                "conversation": ConversationDetailSerializer(conversation).data,
                "next_question": state.get("pending"),
                "progress": progress(workspace.profile.facts, state),
                "onboarding_status": workspace.onboarding_status,
                "facts": workspace.profile.facts,
            }
        )


class ConversationDetailView(APIView):
    @extend_schema(responses=ConversationDetailSerializer, summary="Conversation with messages")
    def get(self, request, conversation_id):
        return envelope(ConversationDetailSerializer(_owned_conversation(request, conversation_id)).data)

    @extend_schema(summary="Archive or rename a conversation")
    def patch(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        title = request.data.get("title")
        status_value = request.data.get("status")
        if title is not None:
            if not isinstance(title, str) or len(title) > 160:
                raise ValidationError({"title": ["Title must be text up to 160 characters."]})
            conversation.title = title
        if status_value is not None:
            if status_value not in Conversation.Status.values:
                raise ValidationError({"status": ["Invalid status."]})
            conversation.status = status_value
        conversation.save()
        return envelope(ConversationSerializer(conversation).data)


class MessageCreateView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    @extend_schema(request=MessageCreateSerializer, summary="Send a message; receive the reply or next question")
    def post(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if conversation.kind == Conversation.Kind.ONBOARDING:
            payload = handle_turn(conversation, request.user, content=data.get("content", ""), structured=data.get("answer"), action=data.get("action"))
        else:
            if not data.get("content"):
                raise ValidationError({"content": ["Type a question."]})
            payload = FollowupService(conversation, request.user).respond(data["content"])
        return envelope(payload, status=status.HTTP_201_CREATED)
