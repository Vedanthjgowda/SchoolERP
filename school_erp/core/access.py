"""Branch scoping and permissions, enforced in the backend rather than in the screens."""
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .models import AuditLog, Branch, UserBranchAccess


def is_management(user):
    return user.is_authenticated and (user.is_superuser or user.has_all_branches)


def _current_access(user):
    today = timezone.localdate()
    return (UserBranchAccess.objects.filter(user=user)
            .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=today))
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today)))


def accessible_branch_ids(user, group_names=None):
    if user is None or not user.is_authenticated:
        return set()
    if is_management(user):
        return set(Branch.objects.values_list("id", flat=True))
    qs = _current_access(user)
    if group_names:
        qs = qs.filter(group__name__in=group_names)
    return set(qs.values_list("branch_id", flat=True))


def group_branch_ids(user, perm):
    """Only branches where the user's assigned role grants `perm`. Superuser and management get no
    shortcut: used for duties that belong to a named role, such as collecting money."""
    app_label, codename = perm.split(".")
    return set(_current_access(user).filter(
        group__permissions__content_type__app_label=app_label,
        group__permissions__codename=codename,
    ).values_list("branch_id", flat=True))


def branch_ids_with_perm(user, perm):
    """Branches where the user may do `perm` ("app_label.codename"), either through a
    permission of their own or through the group they hold in that branch."""
    if is_management(user) or user.has_perm(perm):
        return accessible_branch_ids(user)
    app_label, codename = perm.split(".")
    return set(_current_access(user).filter(
        group__permissions__content_type__app_label=app_label,
        group__permissions__codename=codename,
    ).values_list("branch_id", flat=True))


class BranchScopedQuerySet(models.QuerySet):
    def for_user(self, user, group_names=None):
        return self.filter(branch_id__in=accessible_branch_ids(user, group_names))


def log_denied(user, model_name, pk, branch_id=None):
    AuditLog.objects.create(user=user if user.is_authenticated else None, branch_id=branch_id,
                            action="denied", model=model_name, object_id=str(pk))


def get_for_user_or_deny(model, user, pk):
    """Fetch one object for a user. A denied attempt is written to the audit log."""
    obj = model._default_manager.filter(pk=pk).first()
    if obj is None or obj.branch_id not in accessible_branch_ids(user):
        log_denied(user, model.__name__, pk, getattr(obj, "branch_id", None))
        raise PermissionDenied("No access to this record.")
    return obj
