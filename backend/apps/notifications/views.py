from __future__ import annotations

from datetime import datetime

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.views import APIView

from apps.common.envelope import envelope
from apps.common.scoping import WorkspaceScopedMixin
from apps.notifications.models import Notification, NotificationPreference, Reminder
from apps.notifications.scheduler import dispatch_due, preference_for, schedule


class NotificationSerializer(serializers.ModelSerializer):
    business_id = serializers.UUIDField(source="workspace_id", read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = ["id", "business_id", "kind", "title", "body", "link", "read_at", "created_at"]


class PreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ["in_app_enabled", "task_reminders", "review_reminders", "reminder_time", "timezone", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_timezone(self, value: str) -> str:
        from zoneinfo import available_timezones

        if value not in available_timezones():
            raise serializers.ValidationError("Choose a valid IANA time zone.")
        return value


class ReminderSerializer(serializers.ModelSerializer):
    task_title = serializers.CharField(source="task.title", read_only=True, allow_null=True)

    class Meta:
        model = Reminder
        fields = ["id", "kind", "task", "task_title", "title", "local_time", "weekdays", "timezone", "enabled", "next_fire_at", "last_fired_at", "created_at"]
        read_only_fields = ["id", "next_fire_at", "last_fired_at", "created_at", "task_title"]

    def validate_weekdays(self, value):
        if not isinstance(value, list) or any(not isinstance(v, int) or v < 0 or v > 6 for v in value):
            raise serializers.ValidationError("Weekdays must be numbers 0 (Monday) to 6 (Sunday).")
        return sorted(set(value))

    def validate_timezone(self, value: str) -> str:
        from zoneinfo import available_timezones

        if value not in available_timezones():
            raise serializers.ValidationError("Choose a valid IANA time zone.")
        return value

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        task = attrs.get("task", getattr(self.instance, "task", None))
        if kind == Reminder.Kind.TASK and task is None:
            raise serializers.ValidationError({"task": ["Choose the task to be reminded about."]})
        workspace = self.context["workspace"]
        if task is not None and task.workspace_id != workspace.id:
            raise serializers.ValidationError({"task": ["Task not found."]})
        return attrs


class NotificationListView(APIView):
    @extend_schema(responses=NotificationSerializer(many=True), summary="In-app notifications")
    def get(self, request):
        qs = Notification.objects.filter(user=request.user)
        if request.query_params.get("unread") == "true":
            qs = qs.filter(read_at__isnull=True)
        if request.query_params.get("business_id"):
            qs = qs.filter(workspace_id=request.query_params["business_id"])
        unread = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
        return envelope({"unread": unread, "results": NotificationSerializer(qs[:100], many=True).data})


class NotificationReadView(APIView):
    @extend_schema(summary="Mark a notification as read")
    def post(self, request, notification_id):
        notification = Notification.objects.filter(id=notification_id, user=request.user).first()
        if notification is None:
            raise NotFound()
        notification.read_at = notification.read_at or timezone.now()
        notification.save(update_fields=["read_at"])
        return envelope(NotificationSerializer(notification).data)


class NotificationReadAllView(APIView):
    @extend_schema(summary="Mark all notifications as read")
    def post(self, request):
        count = Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return envelope({"marked": count})


class PreferenceView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=PreferenceSerializer, summary="Notification preferences for this business")
    def get(self, request, business_id):
        return envelope(PreferenceSerializer(preference_for(request.user, self.get_workspace())).data)

    @extend_schema(request=PreferenceSerializer, responses=PreferenceSerializer, summary="Update notification preferences (opt-in)")
    def put(self, request, business_id):
        workspace = self.get_workspace()
        pref = preference_for(request.user, workspace)
        serializer = PreferenceSerializer(pref, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        pref = serializer.save()
        # Keep default reminders in sync with the opt-in switches.
        if pref.task_reminders:
            reminder, created = Reminder.objects.get_or_create(
                user=request.user, workspace=workspace, kind=Reminder.Kind.TASK_DIGEST,
                defaults={"title": "Tasks due this week", "local_time": pref.reminder_time, "timezone": pref.timezone},
            )
            if not created:
                reminder.local_time = pref.reminder_time
                reminder.timezone = pref.timezone
                reminder.enabled = True
                reminder.save()
            schedule(reminder)
        else:
            Reminder.objects.filter(user=request.user, workspace=workspace, kind=Reminder.Kind.TASK_DIGEST).update(enabled=False, next_fire_at=None)
        if pref.review_reminders:
            reminder, created = Reminder.objects.get_or_create(
                user=request.user, workspace=workspace, kind=Reminder.Kind.REQUIREMENT_REVIEW,
                defaults={"title": "Requirement records review", "local_time": pref.reminder_time, "timezone": pref.timezone},
            )
            if not created:
                reminder.enabled = True
                reminder.local_time = pref.reminder_time
                reminder.timezone = pref.timezone
                reminder.save()
            schedule(reminder)
        else:
            Reminder.objects.filter(user=request.user, workspace=workspace, kind=Reminder.Kind.REQUIREMENT_REVIEW).update(enabled=False, next_fire_at=None)
        return envelope(PreferenceSerializer(pref).data)


class ReminderListView(WorkspaceScopedMixin, APIView):
    @extend_schema(responses=ReminderSerializer(many=True), summary="Reminders for this business")
    def get(self, request, business_id):
        qs = Reminder.objects.filter(workspace=self.get_workspace(), user=request.user).select_related("task")
        return envelope(ReminderSerializer(qs, many=True).data)

    @extend_schema(request=ReminderSerializer, responses=ReminderSerializer, summary="Create a reminder")
    def post(self, request, business_id):
        workspace = self.get_workspace()
        data = {"timezone": workspace.timezone, **request.data}
        serializer = ReminderSerializer(data=data, context={"workspace": workspace})
        serializer.is_valid(raise_exception=True)
        reminder = serializer.save(workspace=workspace, user=request.user)
        schedule(reminder)
        return envelope(ReminderSerializer(reminder).data, status=status.HTTP_201_CREATED)


class ReminderDetailView(APIView):
    def _get(self, request, reminder_id) -> Reminder:
        reminder = Reminder.objects.filter(id=reminder_id, user=request.user, workspace__owner=request.user).select_related("workspace").first()
        if reminder is None:
            raise NotFound()
        return reminder

    @extend_schema(request=ReminderSerializer, responses=ReminderSerializer, summary="Update, enable or disable a reminder")
    def patch(self, request, reminder_id):
        reminder = self._get(request, reminder_id)
        serializer = ReminderSerializer(reminder, data=request.data, partial=True, context={"workspace": reminder.workspace})
        serializer.is_valid(raise_exception=True)
        reminder = serializer.save()
        schedule(reminder)
        return envelope(ReminderSerializer(reminder).data)

    @extend_schema(summary="Delete a reminder")
    def delete(self, request, reminder_id):
        self._get(request, reminder_id).delete()
        return envelope({"deleted": True})


class DevRunSchedulerView(APIView):
    """Development-only trigger for one scheduler pass (used by E2E tests)."""

    @extend_schema(summary="[Dev only] Run one scheduler pass, optionally at a given time")
    def post(self, request):
        if not settings.GUIDAI["DEV_TOOLS"]:
            raise NotFound()
        now = None
        if request.data.get("now"):
            try:
                now = datetime.fromisoformat(str(request.data["now"]))
            except ValueError:
                raise ValidationError({"now": ["Use an ISO datetime with offset."]})
            if now.tzinfo is None:
                raise ValidationError({"now": ["Include a UTC offset."]})
        return envelope(dispatch_due(now))
