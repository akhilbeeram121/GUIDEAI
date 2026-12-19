from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.audit_service import record_audit
from apps.accounts.models import AuditLog, MentorWorkspaceAccess
from apps.accounts.role_service import ROLE_ADMIN, ROLE_ENTREPRENEUR, ROLE_MENTOR, assign_role, ensure_roles_exist
from apps.agents.models import AnalysisRun, ExecutionStatus
from apps.businesses.models import BusinessProfile, ProfileVersion, Workspace
from apps.businesses.profile_schema import make_fact
from apps.finance.models import FinancialRecord, MonthlyBusinessPlan
from apps.requirements.rules import load_compliance_rules
from apps.requirements.support_centres import load_support_centres


class Command(BaseCommand):
    help = "Seed the deterministic Kakinada food-business (bakery) R3 demo (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="bakery-demo@guidai.local", help="Demo owner email.")
        parser.add_argument("--password", default="BakeryDemo123!", help="Demo owner password.")
        parser.add_argument("--force", action="store_true", help="Allow running outside DEBUG/TESTING.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not getattr(settings, "TESTING", False) and not options.get("force"):
            raise CommandError("seed_demo is for development/testing only. Pass --force to override.")
        ensure_roles_exist()
        load_compliance_rules()
        load_support_centres()

        User = get_user_model()
        email = options["email"]
        user, created_user = User.objects.get_or_create(
            email=email,
            defaults={"full_name": "Kakinada Bakery Owner (Demo)"},
        )
        if created_user:
            user.set_password(options["password"])
            user.save()
        assign_role(user, ROLE_ENTREPRENEUR)

        # R4 demo accounts (entrepreneur, mentor, admin)
        dev_pw = options["password"]
        ent_user, ent_created = User.objects.get_or_create(
            email="entrepreneur@guidai.local",
            defaults={"full_name": "Demo Entrepreneur"},
        )
        if ent_created:
            ent_user.set_password(dev_pw)
            ent_user.save()
        assign_role(ent_user, ROLE_ENTREPRENEUR)

        mentor_user, mentor_created = User.objects.get_or_create(
            email="mentor@guidai.local",
            defaults={"full_name": "Demo Mentor"},
        )
        if mentor_created:
            mentor_user.set_password(dev_pw)
            mentor_user.save()
        assign_role(mentor_user, ROLE_MENTOR)

        admin_user, admin_created = User.objects.get_or_create(
            email="admin@guidai.local",
            defaults={"full_name": "Demo Admin", "is_staff": True},
        )
        if admin_created:
            admin_user.set_password(dev_pw)
            admin_user.save()
        assign_role(admin_user, ROLE_ADMIN)

        ent_bakery, _ = Workspace.objects.get_or_create(
            owner=ent_user,
            name="Kakinada Artisan Bakery (Demo)",
            defaults={
                "currency": "INR",
                "locale": "en-IN",
                "timezone": "Asia/Kolkata",
                "onboarding_status": Workspace.OnboardingStatus.CONFIRMED,
            },
        )
        BusinessProfile.objects.get_or_create(workspace=ent_bakery, defaults={"facts": {}})

        unshared_ws, _ = Workspace.objects.get_or_create(
            owner=ent_user,
            name="Private Unshared Cafe (Demo)",
            defaults={
                "currency": "INR",
                "locale": "en-IN",
                "timezone": "Asia/Kolkata",
                "onboarding_status": Workspace.OnboardingStatus.CONFIRMED,
            },
        )
        BusinessProfile.objects.get_or_create(workspace=unshared_ws, defaults={"facts": {}})

        if not MentorWorkspaceAccess.objects.filter(
            workspace=ent_bakery, mentor=mentor_user, status=MentorWorkspaceAccess.Status.ACTIVE
        ).exists():
            access = MentorWorkspaceAccess.objects.create(
                workspace=ent_bakery,
                mentor=mentor_user,
                granted_by=ent_user,
                status=MentorWorkspaceAccess.Status.ACTIVE,
                can_view_profile=True,
                can_view_reports=True,
                can_view_financials=False,
                can_view_tasks=True,
                can_comment=True,
            )
            record_audit(
                "mentor.access_granted",
                outcome=AuditLog.Outcome.SUCCESS,
                actor=ent_user,
                target_type="mentor_access",
                target_id=access.id,
                workspace=ent_bakery,
                metadata={"mentor_email": mentor_user.email, "source": "seed_demo"},
            )

        workspace, _ = Workspace.objects.get_or_create(
            owner=user,
            name="Kakinada Artisan Bakery (Demo)",
            defaults={
                "currency": "INR",
                "locale": "en-IN",
                "timezone": "Asia/Kolkata",
                "onboarding_status": Workspace.OnboardingStatus.CONFIRMED,
            },
        )

        facts = {
            "description": make_fact("Pre-launch artisan bakery in Kakinada selling fresh bread, cakes, and puffs.", source="demo", method="seed_demo"),
            "activity.primary": make_fact("food", source="demo", method="seed_demo"),
            "activity.detail": make_fact("bakery", source="demo", method="seed_demo"),
            "products": make_fact(["bread", "cakes", "puffs"], source="demo", method="seed_demo"),
            "location.country": make_fact("India", source="demo", method="seed_demo"),
            "location.state": make_fact("Andhra Pradesh", source="demo", method="seed_demo"),
            "location.city": make_fact("Kakinada", source="demo", method="seed_demo"),
            "stage": make_fact("pre_launch", source="demo", method="seed_demo"),
            "sales_channels": make_fact(["physical_store", "phone_whatsapp"], source="demo", method="seed_demo"),
            "premises.status": make_fact("available", source="demo", method="seed_demo"),
            "team.size": make_fact(4, source="demo", method="seed_demo"),
            "budget.amount": make_fact("200000", source="demo", method="seed_demo"),
        }
        profile, _ = BusinessProfile.objects.get_or_create(workspace=workspace, defaults={"facts": facts})
        profile.facts = facts
        profile.save(update_fields=["facts", "updated_at"])

        demo_month = date(2026, 12, 1)
        MonthlyBusinessPlan.objects.update_or_create(
            workspace=workspace,
            month=demo_month,
            metric_key="revenue",
            defaults={
                "metric_label": "Monthly Revenue (Demo)",
                "planned_value": Decimal("100000.00"),
                "unit": "INR",
                "currency": "INR",
                "direction": MonthlyBusinessPlan.Direction.HIGHER_IS_BETTER,
                "source": MonthlyBusinessPlan.Source.USER,
                "notes": "Demo data: ₹1,00,000 planned monthly revenue.",
            },
        )
        MonthlyBusinessPlan.objects.update_or_create(
            workspace=workspace,
            month=demo_month,
            metric_key="expenses",
            defaults={
                "metric_label": "Monthly Expenses (Demo)",
                "planned_value": Decimal("50000.00"),
                "unit": "INR",
                "currency": "INR",
                "direction": MonthlyBusinessPlan.Direction.LOWER_IS_BETTER,
                "source": MonthlyBusinessPlan.Source.USER,
                "notes": "Demo data: ₹50,000 planned monthly expenses.",
            },
        )

        FinancialRecord.objects.update_or_create(
            workspace=workspace,
            source_key="r3_demo",
            source_id="demo_dec_sale",
            defaults={
                "kind": FinancialRecord.Kind.SALE,
                "amount": Decimal("80000.00"),
                "currency": "INR",
                "occurred_on": date(2026, 12, 10),
                "settled": True,
                "nature": FinancialRecord.Nature.ACTUAL,
                "category": "Bakery sales",
                "description": "Demo data: ₹80,000 actual monthly revenue (20% below plan).",
                "source": FinancialRecord.Source.MANUAL,
                "created_by": user,
            },
        )
        FinancialRecord.objects.update_or_create(
            workspace=workspace,
            source_key="r3_demo",
            source_id="demo_dec_expense",
            defaults={
                "kind": FinancialRecord.Kind.EXPENSE,
                "amount": Decimal("60000.00"),
                "currency": "INR",
                "occurred_on": date(2026, 12, 10),
                "settled": True,
                "nature": FinancialRecord.Nature.ACTUAL,
                "category": "Ingredients & rent",
                "description": "Demo data: ₹60,000 actual monthly expenses (20% over plan).",
                "source": FinancialRecord.Source.MANUAL,
                "created_by": user,
            },
        )

        # Extra Admin Dashboard demo users, businesses, analysis runs & security events
        now = timezone.now()
        ent2, ent2_created = User.objects.get_or_create(
            email="entrepreneur2@guidai.local",
            defaults={"full_name": "Demo Retail Entrepreneur"},
        )
        if ent2_created:
            ent2.set_password(dev_pw)
            ent2.save()
        assign_role(ent2, ROLE_ENTREPRENEUR)
        User.objects.filter(pk=ent2.pk).update(created_at=now - timedelta(days=5))

        inactive_ent, inact_created = User.objects.get_or_create(
            email="inactive-ent@guidai.local",
            defaults={"full_name": "Inactive Demo User", "is_active": False, "status": "deactivated"},
        )
        if inact_created:
            inactive_ent.set_password(dev_pw)
            inactive_ent.save()
        assign_role(inactive_ent, ROLE_ENTREPRENEUR)
        User.objects.filter(pk=inactive_ent.pk).update(created_at=now - timedelta(days=12))

        mentor2, m2_created = User.objects.get_or_create(
            email="mentor2@guidai.local",
            defaults={"full_name": "Demo Growth Mentor"},
        )
        if m2_created:
            mentor2.set_password(dev_pw)
            mentor2.save()
        assign_role(mentor2, ROLE_MENTOR)
        User.objects.filter(pk=mentor2.pk).update(created_at=now - timedelta(days=3))

        ws_retail, _ = Workspace.objects.get_or_create(
            owner=ent2,
            name="Vijayawada Craft Store (Demo)",
            defaults={"currency": "INR", "locale": "en-IN", "timezone": "Asia/Kolkata", "onboarding_status": Workspace.OnboardingStatus.CONFIRMED},
        )
        BusinessProfile.objects.get_or_create(workspace=ws_retail, defaults={"facts": {}})
        Workspace.objects.filter(pk=ws_retail.pk).update(created_at=now - timedelta(days=4))
        Workspace.objects.filter(pk=unshared_ws.pk).update(created_at=now - timedelta(days=2))

        pv, _ = ProfileVersion.objects.get_or_create(
            workspace=ent_bakery,
            revision=1,
            defaults={"data": {}, "facts": {}, "completeness": 0.8, "confirmed_at": now - timedelta(days=2), "confirmed_by": ent_user},
        )
        for idx, (st, days_ago) in enumerate(
            [
                (ExecutionStatus.COMPLETED, 4),
                (ExecutionStatus.PARTIAL, 3),
                (ExecutionStatus.FAILED, 2),
                (ExecutionStatus.NEEDS_INPUT, 1),
            ],
            start=1,
        ):
            run, run_created = AnalysisRun.objects.get_or_create(
                workspace=ent_bakery,
                request_key=f"demo-r4-run-{idx}",
                defaults={"profile_version": pv, "goals": ["requirements"], "status": st, "is_demo": True, "created_by": ent_user},
            )
            if run_created:
                AnalysisRun.objects.filter(pk=run.pk).update(created_at=now - timedelta(days=days_ago))

        if not AuditLog.objects.filter(action="auth.login_failed", actor_identifier="unknown@demo.local").exists():
            record_audit("auth.login_success", outcome=AuditLog.Outcome.SUCCESS, actor=ent_user, target_type="user", target_id=ent_user.id)
            record_audit("auth.login_failed", outcome=AuditLog.Outcome.FAILED, actor_identifier="unknown@demo.local", target_type="user", target_id="unknown@demo.local")
            record_audit("access.denied", outcome=AuditLog.Outcome.DENIED, actor=mentor_user, target_type="financial_data", target_id=ent_bakery.id, workspace=ent_bakery)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Kakinada bakery demo: user={email}, workspace_id={workspace.id}"
            )
        )
