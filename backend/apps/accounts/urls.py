from django.urls import path

from apps.accounts import admin_dashboard, mentor_invitations, r4_views, views

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/register/", views.RegisterView.as_view(), name="auth-register"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", views.MeView.as_view(), name="auth-me"),
    path("auth/password/", views.PasswordChangeView.as_view(), name="auth-password"),
    path("account/export/", views.AccountExportView.as_view(), name="account-export"),
    path("account/delete/", views.AccountDeleteView.as_view(), name="account-delete"),
    # R4 Admin Dashboard, Audit & Role Management
    path("admin/dashboard/summary/", admin_dashboard.AdminDashboardSummaryView.as_view(), name="admin-dashboard-summary"),
    path("admin/dashboard/trends/", admin_dashboard.AdminDashboardTrendsView.as_view(), name="admin-dashboard-trends"),
    path("admin/audit-logs/", r4_views.AdminAuditLogView.as_view(), name="admin-audit-logs"),
    path("admin/users/", r4_views.AdminUserListView.as_view(), name="admin-users"),
    path("admin/users/<uuid:user_id>/roles/", r4_views.AdminUserRoleView.as_view(), name="admin-user-roles"),
    path("admin/users/<uuid:user_id>/roles/<str:role>/", r4_views.AdminUserRoleDeleteView.as_view(), name="admin-user-role-delete"),
    path("admin/users/<uuid:user_id>/status/", r4_views.AdminUserStatusView.as_view(), name="admin-user-status"),
    # R4 Admin Mentor Invitations, Creation & Management
    path("admin/mentors/", mentor_invitations.AdminMentorListView.as_view(), name="admin-mentors"),
    path("admin/mentors/create/", mentor_invitations.AdminMentorCreateView.as_view(), name="admin-mentor-create"),
    path("admin/mentors/invite/", mentor_invitations.MentorInviteCreateView.as_view(), name="admin-mentor-invite"),
    path("admin/mentors/invitations/", mentor_invitations.MentorInvitationListView.as_view(), name="admin-mentor-invitations"),
    path("admin/mentors/invitations/<uuid:invitation_id>/resend/", mentor_invitations.MentorInvitationResendView.as_view(), name="admin-mentor-invitation-resend"),
    path("admin/mentors/invitations/<uuid:invitation_id>/revoke/", mentor_invitations.MentorInvitationRevokeView.as_view(), name="admin-mentor-invitation-revoke"),
    path("admin/mentors/assignments/", mentor_invitations.AdminMentorAssignmentCreateView.as_view(), name="admin-mentor-assignment-create"),
    path("admin/mentors/assignments/<uuid:access_id>/revoke/", mentor_invitations.AdminMentorAssignmentRevokeView.as_view(), name="admin-mentor-assignment-revoke"),
    path("admin/mentors/workspaces/", mentor_invitations.AdminWorkspaceSummaryListView.as_view(), name="admin-mentor-workspaces"),
    path("admin/mentors/<uuid:mentor_id>/", mentor_invitations.AdminMentorDetailView.as_view(), name="admin-mentor-detail"),
    path("mentor-invitations/accept/", mentor_invitations.MentorInvitationAcceptView.as_view(), name="mentor-invitation-accept"),
    # R4 Mentor Access, Comments & Recommendations
    path("businesses/<uuid:business_id>/mentor-access/", r4_views.MentorAccessListView.as_view(), name="mentor-access-list"),
    path("mentor-access/<uuid:access_id>/", r4_views.MentorAccessDetailView.as_view(), name="mentor-access-detail"),
    path("mentor-access/<uuid:access_id>/revoke/", r4_views.MentorAccessRevokeView.as_view(), name="mentor-access-revoke"),
    path("businesses/<uuid:business_id>/mentor-comments/", r4_views.MentorCommentListView.as_view(), name="mentor-comment-list"),
    path("mentor-comments/<uuid:comment_id>/", r4_views.MentorCommentDetailView.as_view(), name="mentor-comment-detail"),
    path("businesses/<uuid:business_id>/mentor-recommendations/", r4_views.MentorRecommendationListView.as_view(), name="mentor-recommendation-list"),
    path("mentor-recommendations/<uuid:rec_id>/review/", r4_views.MentorRecommendationReviewView.as_view(), name="mentor-recommendation-review"),
]
