"""Audit log writes for ordinary changes."""
from .models import AuditLog


def log(user, action, obj, branch_id=None, changes=None):
    AuditLog.objects.create(user=user, branch_id=branch_id, action=action,
                            model=type(obj).__name__, changes=changes or {}, object_id=str(obj.pk))


def diff(form):
    """Old and new values of the edited model fields."""
    return {k: [str(form.initial.get(k)), str(form.cleaned_data.get(k))] for k in form.changed_data}
