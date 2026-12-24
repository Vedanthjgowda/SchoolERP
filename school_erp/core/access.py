"""Branch scoping. Every branch-owned model uses BranchScopedQuerySet, so access is enforced
in the backend, not in the screens."""
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .models import AuditLog, Branch, UserBranchAccess


def accessible_branch_ids(user, group_names=None):
    if user is None or not user.is_authenticated:
        return set()
    if user.has_all_branches:
        return set(Branch.objects.values_list("id", flat=True))
    today = timezone.localdate()
    qs = (UserBranchAccess.objects.filter(user=user)
          .filter(Q(valid_from__isnull=True) | Q(valid_from__lte=today))
          .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today)))
    if group_names:
        qs = qs.filter(group__name__in=group_names)
    return set(qs.values_list("branch_id", flat=True))


class BranchScopedQuerySet(models.QuerySet):
    def for_user(self, user, group_names=None):
        return self.filter(branch_id__in=accessible_branch_ids(user, group_names))


def get_for_user_or_deny(model, user, pk):
    """Fetch one object for a user. A denied attempt is written to the audit log."""
    obj = model._default_manager.filter(pk=pk).first()
    if obj is None or obj.branch_id not in accessible_branch_ids(user):
        AuditLog.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            branch_id=getattr(obj, "branch_id", None),
            action="denied", model=model.__name__, object_id=str(pk),
        )
        raise PermissionDenied("No access to this record.")
    return obj
