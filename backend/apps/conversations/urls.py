from django.urls import path

from apps.conversations import views

urlpatterns = [
    path("conversations/", views.ConversationCreateView.as_view(), name="conversation-create"),
    path("conversations/<uuid:conversation_id>/", views.ConversationDetailView.as_view(), name="conversation-detail"),
    path("conversations/<uuid:conversation_id>/messages/", views.MessageCreateView.as_view(), name="conversation-messages"),
    path("businesses/<uuid:business_id>/conversations/", views.WorkspaceConversationsView.as_view(), name="business-conversations"),
    path("businesses/<uuid:business_id>/onboarding/", views.OnboardingView.as_view(), name="business-onboarding"),
]
