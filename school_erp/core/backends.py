import datetime as dt

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from .models import AuditLog

LIMIT, WINDOW = 5, dt.timedelta(minutes=15)


class LockoutBackend(ModelBackend):
    """Blocks a username for 15 minutes after 5 wrong passwords (login, admin and approvals)."""
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        key = username.lower()[:40]
        if AuditLog.objects.filter(action="login_failed", object_id=key,
                                   created_at__gte=timezone.now() - WINDOW).count() >= LIMIT:
            raise PermissionDenied
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is None:
            AuditLog.objects.create(action="login_failed", model="User", object_id=key)
        return user
