"""Admin Dashboard aggregate summary and daily trends APIs (R4)."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog, MentorWorkspaceAccess, User
from apps.accounts.permissions import IsAdminRole
from apps.accounts.role_service import ROLE_ADMIN, ROLE_ENTREPRENEUR, ROLE_MENTOR
from apps.agents.models import AnalysisRun, ExecutionStatus
from apps.businesses.models import Workspace
from apps.common.envelope import envelope
from apps.common.throttles import UserScopedThrottle
from apps.reports.models import BusinessReport

TREND_PERIODS = {"7d": 7, "30d": 30, "90d": 90}


def _primary_role_counts() -> dict[str, int]:
    """Count each user once by primary role (admin > mentor > entrepreneur)."""
    admin_q = Q(groups__name=ROLE_ADMIN) | Q(is_superuser=True) | (Q(is_staff=True) & ~Q(groups__name__in=[ROLE_MENTOR, ROLE_ENTREPRENEUR]))
    mentor_q = Q(groups__name=ROLE_MENTOR) & ~admin_q

    agg = User.objects.aggregate(
        total=Count("id", distinct=True),
        admins=Count("id", filter=admin_q, distinct=True),
        mentors=Count("id", filter=mentor_q, distinct=True),
    )
    total = agg["total"] or 0
    admins = agg["admins"] or 0
    mentors = agg["mentors"] or 0
    entrepreneurs = max(0, total - admins - mentors)
    return {
        "total": total,
        "entrepreneurs": entrepreneurs,
        "mentors": mentors,
        "admins": admins,
    }


class AdminDashboardSummaryView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_dashboard"

    @extend_schema(summary="Admin dashboard platform summary statistics (aggregate queries only)")
    def get(self, request):
        now = timezone.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        d7 = now - timedelta(days=7)
        d30 = now - timedelta(days=30)
        h24 = now - timedelta(hours=24)

        role_counts = _primary_role_counts()
        user_agg = User.objects.aggregate(
            active=Count("id", filter=Q(is_active=True)),
            inactive=Count("id", filter=Q(is_active=False)),
            new_today=Count("id", filter=Q(created_at__gte=today_start)),
            new_last_7_days=Count("id", filter=Q(created_at__gte=d7)),
            new_last_30_days=Count("id", filter=Q(created_at__gte=d30)),
        )

        biz_agg = Workspace.objects.aggregate(
            total=Count("id"),
            created_last_7_days=Count("id", filter=Q(created_at__gte=d7)),
            created_last_30_days=Count("id", filter=Q(created_at__gte=d30)),
        )

        run_agg = AnalysisRun.objects.aggregate(
            total=Count("id"),
            completed=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
            partial=Count("id", filter=Q(status=ExecutionStatus.PARTIAL)),
            failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
            needs_input=Count("id", filter=Q(status=ExecutionStatus.NEEDS_INPUT)),
            last_7_days=Count("id", filter=Q(created_at__gte=d7)),
        )

        rep_agg = BusinessReport.objects.aggregate(
            total=Count("id"),
            generated_last_7_days=Count("id", filter=Q(created_at__gte=d7)),
            generated_last_30_days=Count("id", filter=Q(created_at__gte=d30)),
        )

        mentor_agg = MentorWorkspaceAccess.objects.aggregate(
            active_assignments=Count("id", filter=Q(status=MentorWorkspaceAccess.Status.ACTIVE)),
            revoked_assignments=Count("id", filter=Q(status=MentorWorkspaceAccess.Status.REVOKED)),
        )
        mentors_with_active = (
            MentorWorkspaceAccess.objects.filter(status=MentorWorkspaceAccess.Status.ACTIVE)
            .values("mentor_id")
            .distinct()
            .count()
        )
        mentors_without = max(0, role_counts["mentors"] - mentors_with_active)

        sec_agg = AuditLog.objects.filter(created_at__gte=h24).aggregate(
            successful_logins=Count("id", filter=Q(action="auth.login_success", outcome=AuditLog.Outcome.SUCCESS)),
            failed_logins=Count("id", filter=Q(action="auth.login_failed")),
            denied_actions=Count("id", filter=Q(outcome=AuditLog.Outcome.DENIED)),
            rate_limits=Count("id", filter=Q(action="rate_limit.triggered")),
            audit_events=Count("id"),
        )

        recent_qs = AuditLog.objects.select_related("actor", "workspace").order_by("-created_at")[:10]
        recent_activity = [
            {
                "id": str(item.id),
                "action": item.action,
                "outcome": item.outcome,
                "actor_email": item.actor.email if item.actor else item.actor_identifier,
                "target_type": item.target_type,
                "target_id": item.target_id,
                "workspace_name": item.workspace.name if item.workspace else None,
                "created_at": item.created_at.isoformat(),
            }
            for item in recent_qs
        ]

        record_audit(
            "admin.dashboard_viewed",
            outcome=AuditLog.Outcome.SUCCESS,
            actor=request.user,
            target_type="admin_dashboard",
            target_id="summary",
            request=request,
        )

        return envelope({
            "users": {
                **role_counts,
                "active": user_agg["active"] or 0,
                "inactive": user_agg["inactive"] or 0,
                "new_today": user_agg["new_today"] or 0,
                "new_last_7_days": user_agg["new_last_7_days"] or 0,
                "new_last_30_days": user_agg["new_last_30_days"] or 0,
            },
            "businesses": {
                "total": biz_agg["total"] or 0,
                "created_last_7_days": biz_agg["created_last_7_days"] or 0,
                "created_last_30_days": biz_agg["created_last_30_days"] or 0,
            },
            "analyses": {
                "total": run_agg["total"] or 0,
                "completed": run_agg["completed"] or 0,
                "partial": run_agg["partial"] or 0,
                "failed": run_agg["failed"] or 0,
                "needs_input": run_agg["needs_input"] or 0,
                "last_7_days": run_agg["last_7_days"] or 0,
            },
            "reports": {
                "total": rep_agg["total"] or 0,
                "generated_last_7_days": rep_agg["generated_last_7_days"] or 0,
                "generated_last_30_days": rep_agg["generated_last_30_days"] or 0,
            },
            "mentor_access": {
                "active_assignments": mentor_agg["active_assignments"] or 0,
                "revoked_assignments": mentor_agg["revoked_assignments"] or 0,
                "mentors_without_assignments": mentors_without,
            },
            "security": {
                "successful_logins_last_24_hours": sec_agg["successful_logins"] or 0,
                "failed_logins_last_24_hours": sec_agg["failed_logins"] or 0,
                "denied_actions_last_24_hours": sec_agg["denied_actions"] or 0,
                "rate_limits_last_24_hours": sec_agg["rate_limits"] or 0,
                "audit_events_last_24_hours": sec_agg["audit_events"] or 0,
            },
            "role_distribution_rule": "Unique users counted once by primary role (admin > mentor > entrepreneur).",
            "role_distribution": [
                {"role": ROLE_ENTREPRENEUR, "count": role_counts["entrepreneurs"]},
                {"role": ROLE_MENTOR, "count": role_counts["mentors"]},
                {"role": ROLE_ADMIN, "count": role_counts["admins"]},
            ],
            "recent_activity": recent_activity,
            "generated_at": now.isoformat(),
        })


class AdminDashboardTrendsView(APIView):
    permission_classes = [IsAdminRole]
    throttle_classes = [UserScopedThrottle]
    throttle_scope = "admin_dashboard"

    @extend_schema(
        parameters=[OpenApiParameter("period", str, description="7d, 30d, or 90d")],
        summary="Admin dashboard daily aggregated trends",
    )
    def get(self, request):
        period = (request.query_params.get("period") or "30d").strip()
        if period not in TREND_PERIODS:
            raise ValidationError({"period": ["Unsupported period. Choose 7d, 30d, or 90d."]})
        days = TREND_PERIODS[period]

        today = timezone.localdate()
        start_date = today - timedelta(days=days - 1)
        start_dt = timezone.make_aware(timezone.datetime.combine(start_date, timezone.datetime.min.time()))

        date_list = [start_date + timedelta(days=i) for i in range(days)]

        # Users
        base_users = User.objects.filter(created_at__lt=start_dt).count()
        user_rows = {
            r["day"]: r
            for r in User.objects.filter(created_at__gte=start_dt)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                new_users=Count("id", distinct=True),
                mentors=Count("id", filter=Q(groups__name=ROLE_MENTOR), distinct=True),
                admins=Count("id", filter=Q(groups__name=ROLE_ADMIN) | Q(is_superuser=True), distinct=True),
            )
        }
        user_growth = []
        cum_users = base_users
        for d in date_list:
            row = user_rows.get(d, {})
            new_u = row.get("new_users", 0) or 0
            ment = row.get("mentors", 0) or 0
            adm = row.get("admins", 0) or 0
            ent = max(0, new_u - ment - adm)
            cum_users += new_u
            user_growth.append({
                "date": d.isoformat(),
                "new_users": new_u,
                "entrepreneurs": ent,
                "mentors": ment,
                "cumulative_users": cum_users,
            })

        # Businesses
        base_biz = Workspace.objects.filter(created_at__lt=start_dt).count()
        biz_rows = {
            r["day"]: r["cnt"]
            for r in Workspace.objects.filter(created_at__gte=start_dt)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(cnt=Count("id"))
        }
        business_growth = []
        cum_biz = base_biz
        for d in date_list:
            nb = biz_rows.get(d, 0) or 0
            cum_biz += nb
            business_growth.append({
                "date": d.isoformat(),
                "new_businesses": nb,
                "cumulative_businesses": cum_biz,
            })

        # Analyses
        run_rows = {
            r["day"]: r
            for r in AnalysisRun.objects.filter(created_at__gte=start_dt)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                completed=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
                partial=Count("id", filter=Q(status=ExecutionStatus.PARTIAL)),
                failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
            )
        }
        analysis_activity = [
            {
                "date": d.isoformat(),
                "completed": (run_rows.get(d, {}).get("completed") or 0),
                "partial": (run_rows.get(d, {}).get("partial") or 0),
                "failed": (run_rows.get(d, {}).get("failed") or 0),
            }
            for d in date_list
        ]

        # Security
        sec_rows = {
            r["day"]: r
            for r in AuditLog.objects.filter(created_at__gte=start_dt)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                successful_logins=Count("id", filter=Q(action="auth.login_success", outcome=AuditLog.Outcome.SUCCESS)),
                failed_logins=Count("id", filter=Q(action="auth.login_failed")),
                denied_actions=Count("id", filter=Q(outcome=AuditLog.Outcome.DENIED)),
                rate_limits=Count("id", filter=Q(action="rate_limit.triggered")),
            )
        }
        security_activity = [
            {
                "date": d.isoformat(),
                "successful_logins": (sec_rows.get(d, {}).get("successful_logins") or 0),
                "failed_logins": (sec_rows.get(d, {}).get("failed_logins") or 0),
                "denied_actions": (sec_rows.get(d, {}).get("denied_actions") or 0),
                "rate_limits": (sec_rows.get(d, {}).get("rate_limits") or 0),
            }
            for d in date_list
        ]

        return envelope({
            "period": period,
            "user_growth": user_growth,
            "business_growth": business_growth,
            "analysis_activity": analysis_activity,
            "security_activity": security_activity,
        })
