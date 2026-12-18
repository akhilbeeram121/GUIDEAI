from django.urls import path

from apps.notifications import views

urlpatterns = [
    path("notifications/", views.NotificationListView.as_view(), name="notification-list"),
    path("notifications/read-all/", views.NotificationReadAllView.as_view(), name="notification-read-all"),
    path("notifications/<uuid:notification_id>/read/", views.NotificationReadView.as_view(), name="notification-read"),
    path("businesses/<uuid:business_id>/notification-preferences/", views.PreferenceView.as_view(), name="notification-preferences"),
    path("businesses/<uuid:business_id>/reminders/", views.ReminderListView.as_view(), name="reminder-list"),
    path("reminders/<uuid:reminder_id>/", views.ReminderDetailView.as_view(), name="reminder-detail"),
    path("dev/run-scheduler/", views.DevRunSchedulerView.as_view(), name="dev-run-scheduler"),
]
