from django.urls import path

from apps.accounts import r4_views, views

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/register/", views.RegisterView.as_view(), name="auth-register"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", views.MeView.as_view(), name="auth-me"),
    path("auth/password/", views.PasswordChangeView.as_view(), name="auth-password"),
    path("account/export/", views.AccountExportView.as_view(), name="account-export"),
    path("account/delete/", views.AccountDeleteView.as_view(), name="account-delete"),
    # R4 Admin Audit & Role Management
    path("admin/audit-logs/", r4_views.AdminAuditLogView.as_view(), name="admin-audit-logs"),
    path("admin/users/", r4_views.AdminUserListView.as_view(), name="admin-users"),
    path("admin/users/<uuid:user_id>/roles/", r4_views.AdminUserRoleView.as_view(), name="admin-user-roles"),
    path("admin/users/<uuid:user_id>/status/", r4_views.AdminUserStatusView.as_view(), name="admin-user-status"),
    # R4 Mentor Access, Comments & Recommendations
    path("businesses/<uuid:business_id>/mentor-access/", r4_views.MentorAccessListView.as_view(), name="mentor-access-list"),
    path("mentor-access/<uuid:access_id>/", r4_views.MentorAccessDetailView.as_view(), name="mentor-access-detail"),
    path("mentor-access/<uuid:access_id>/revoke/", r4_views.MentorAccessRevokeView.as_view(), name="mentor-access-revoke"),
    path("businesses/<uuid:business_id>/mentor-comments/", r4_views.MentorCommentListView.as_view(), name="mentor-comment-list"),
    path("mentor-comments/<uuid:comment_id>/", r4_views.MentorCommentDetailView.as_view(), name="mentor-comment-detail"),
    path("businesses/<uuid:business_id>/mentor-recommendations/", r4_views.MentorRecommendationListView.as_view(), name="mentor-recommendation-list"),
    path("mentor-recommendations/<uuid:rec_id>/review/", r4_views.MentorRecommendationReviewView.as_view(), name="mentor-recommendation-review"),
]
