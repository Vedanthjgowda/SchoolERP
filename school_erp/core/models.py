"""Core models for the School ERP system."""
from django.contrib.auth.models import AbstractUser, Group
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q


class TimeStamped(models.Model):
    """Abstract mixin with timestamp fields - used by all other models."""
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class User(AbstractUser):
    # True only for management. Everyone else gets access through UserBranchAccess.
    has_all_branches = models.BooleanField(default=False)


class Branch(TimeStamped):
    """A physical branch location in the school system."""
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=10, unique=True)  # used in receipt numbers
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    def get_dict(self):
        """Helper for audit logging."""
        return {"name": self.name, "code": self.code, "address": self.address,
                "phone": self.phone, "is_active": self.is_active}


class AcademicYear(TimeStamped):
    """One calendar shared by all branches. If a branch ever differs, add BranchAcademicYear."""
    name = models.CharField(max_length=20, unique=True)  # e.g. 2026-27
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["is_current"], condition=Q(is_current=True),
                                    name="only_one_current_year"),
        ]

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_current:
                AcademicYear.objects.exclude(pk=self.pk).filter(is_current=True).update(is_current=False)
            super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class UserBranchAccess(TimeStamped):
    """Which group a user holds in which branch, optionally for a limited period."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="branch_access")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="user_access")
    group = models.ForeignKey(Group, on_delete=models.PROTECT)
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "branch", "group"], name="uniq_user_branch_group"),
        ]


class AuditLog(models.Model):
    """Audit log of all user actions."""
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    branch = models.ForeignKey(Branch, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=30)  # create, update, cancel, denied ...
    model = models.CharField(max_length=60)
    object_id = models.CharField(max_length=40, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
