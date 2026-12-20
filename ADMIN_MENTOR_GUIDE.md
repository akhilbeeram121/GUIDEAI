# GuidAI Admin & Mentor Reference Guide

This document summarizes the **Admin** and **Mentor** routes, navigation items, and backend API endpoints in GuidAI (non-secret reference).

---

## 1. Frontend Routes (`frontend/src/App.tsx`)

### Admin Routes (requires `admin` role)
| Route | Page Component | Sidebar Label |
|---|---|---|
| `/admin` | `AdminDashboard` | Dashboard |
| `/admin/users` | `AdminUsers` | Users |
| `/admin/mentors` | `AdminMentors` | Mentors |
| `/admin/audit-logs` | `AdminAudit` | Audit Logs |

### Mentor Routes
| Route | Page Component | Purpose |
|---|---|---|
| `/mentor-invite/accept` | `AcceptMentorInvitation` | Accept a mentor invitation |
| `/app/b/:businessId/mentor-access` | `MentorAccess` | Manage mentor access for a business |
| `/app/b/:businessId/mentor-recommendations` | `MentorRecommendations` | Mentor Connect / recommendations |

---

## 2. Backend API Endpoints (`backend/apps/accounts/urls.py`)

### Admin Dashboard, Users & Audit
- `GET /api/admin/dashboard/summary/` — Admin dashboard summary (`admin_dashboard.AdminDashboardSummaryView`)
- `GET /api/admin/dashboard/trends/` — Admin dashboard trends (`admin_dashboard.AdminDashboardTrendsView`)
- `GET /api/admin/audit-logs/` — Audit logs (`r4_views.AdminAuditLogView`)
- `GET /api/admin/users/` — User list (`r4_views.AdminUserListView`)
- `POST /api/admin/users/<uuid:user_id>/roles/` — Assign user role (`r4_views.AdminUserRoleView`)
- `DELETE /api/admin/users/<uuid:user_id>/roles/<str:role>/` — Remove user role (`r4_views.AdminUserRoleDeleteView`)
- `PATCH /api/admin/users/<uuid:user_id>/status/` — Update user status (`r4_views.AdminUserStatusView`)

### Admin Mentor Management & Invitations
- `GET /api/admin/mentors/` — List mentors (`mentor_invitations.AdminMentorListView`)
- `POST /api/admin/mentors/create/` — Create mentor (`mentor_invitations.AdminMentorCreateView`)
- `POST /api/admin/mentors/invite/` — Create mentor invitation (`mentor_invitations.MentorInviteCreateView`)
- `GET /api/admin/mentors/invitations/` — List mentor invitations (`mentor_invitations.MentorInvitationListView`)
- `POST /api/admin/mentors/invitations/<uuid:invitation_id>/resend/` — Resend invitation
- `POST /api/admin/mentors/invitations/<uuid:invitation_id>/revoke/` — Revoke invitation
- `POST /api/admin/mentors/assignments/` — Assign mentor to workspace
- `POST /api/admin/mentors/assignments/<uuid:access_id>/revoke/` — Revoke mentor assignment
- `GET /api/admin/mentors/workspaces/` — List workspaces for mentor assignment
- `GET /api/admin/mentors/<uuid:mentor_id>/` — Mentor details

### Mentor Access, Comments & Recommendations
- `POST /api/mentor-invitations/accept/` — Accept mentor invitation
- `GET/POST /api/businesses/<uuid:business_id>/mentor-access/` — List/grant mentor access
- `GET/PATCH /api/mentor-access/<uuid:access_id>/` — Mentor access detail
- `POST /api/mentor-access/<uuid:access_id>/revoke/` — Revoke mentor access
- `GET/POST /api/businesses/<uuid:business_id>/mentor-comments/` — List/create mentor comments
- `GET/PATCH/DELETE /api/mentor-comments/<uuid:comment_id>/` — Mentor comment detail
- `GET/POST /api/businesses/<uuid:business_id>/mentor-recommendations/` — List/create mentor recommendations
- `POST /api/mentor-recommendations/<uuid:rec_id>/review/` — Review mentor recommendation
