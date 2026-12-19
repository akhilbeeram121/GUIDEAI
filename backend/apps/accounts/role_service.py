"""Role management service backed by Django Groups (R4)."""

from __future__ import annotations

from collections.abc import Iterable

from django.contrib.auth.models import Group
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

ROLE_ENTREPRENEUR = "entrepreneur"
ROLE_MENTOR = "mentor"
ROLE_ADMIN = "admin"
VALID_ROLES = (ROLE_ENTREPRENEUR, ROLE_MENTOR, ROLE_ADMIN)


def ensure_roles_exist(**kwargs) -> None:
    """Idempotently ensure the three R4 Django Groups exist."""
    for role in VALID_ROLES:
        Group.objects.get_or_create(name=role)


def get_user_roles(user) -> list[str]:
    """Return sorted list of valid R4 roles held by the user."""
    if not user or not getattr(user, "is_authenticated", False):
        return []
    roles = list(user.groups.filter(name__in=VALID_ROLES).values_list("name", flat=True))
    if getattr(user, "is_superuser", False) and ROLE_ADMIN not in roles:
        roles.append(ROLE_ADMIN)
    if not roles:
        # Existing users created before R4 groups default to entrepreneur unless they are staff/admin
        roles = [ROLE_ADMIN] if getattr(user, "is_staff", False) else [ROLE_ENTREPRENEUR]
    return sorted(set(roles))


def has_role(user, role: str) -> bool:
    if role not in VALID_ROLES:
        return False
    return role in get_user_roles(user)


def require_role(user, allowed_roles: str | Iterable[str]) -> None:
    if isinstance(allowed_roles, str):
        allowed = {allowed_roles}
    else:
        allowed = set(allowed_roles)
    user_roles = set(get_user_roles(user))
    if not (user_roles & allowed):
        raise PermissionDenied("Your role does not have permission to perform this action.")


@transaction.atomic
def assign_role(user, role: str) -> list[str]:
    if role not in VALID_ROLES:
        raise ValidationError({"role": [f"Invalid role '{role}'. Allowed: {', '.join(VALID_ROLES)}."]})
    ensure_roles_exist()
    group = Group.objects.get(name=role)
    user.groups.add(group)
    if role == ROLE_ADMIN and not user.is_staff:
        user.is_staff = True
        user.save(update_fields=["is_staff"])
    return get_user_roles(user)


@transaction.atomic
def remove_role(user, role: str) -> list[str]:
    if role not in VALID_ROLES:
        raise ValidationError({"role": [f"Invalid role '{role}'. Allowed: {', '.join(VALID_ROLES)}."]})
    if role == ROLE_ADMIN:
        from apps.accounts.models import User

        active_admins = (
            User.objects.filter(is_active=True, groups__name=ROLE_ADMIN)
            .exclude(pk=user.pk)
            .distinct()
            .count()
        )
        if active_admins == 0:
            raise ValidationError({"role": ["Cannot remove the last active admin."]})
    group = Group.objects.filter(name=role).first()
    if group is not None:
        user.groups.remove(group)
    if role == ROLE_ADMIN and user.is_staff and not user.is_superuser:
        user.is_staff = False
        user.save(update_fields=["is_staff"])
    return get_user_roles(user)
