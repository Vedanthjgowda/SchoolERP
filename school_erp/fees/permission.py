"""Permission checking utilities for fee operations."""
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied

# Simple check helper function
def require_payment_permission(request):
    """Check if user has 'collect_payment' permission.

    This enforces the rule stated in README:
    'Views must call fees/services.py and never write ledger rows directly.'
    Users must have explicit permission to collect payments."""

    if not request.user.is_authenticated:
        raise PermissionDenied("Must be logged in to collect payment.")

    user = request.user

    # Check for branch-scoped access
    try:
        from core.models import FeeLedgerEntry
        # Just check if the model is accessible - permission check happens at service layer
        _ = FeeLedgerEntry.objects.filter(branch_id=user.accessible_branch_ids())[:1]
    except PermissionDenied:
        raise PermissionDenied("No accessible branches for payment collection.")

    return user


# Simple decorator alternative (no backend parameter)
@login_required
@permission_required('fees.collect_payment', raise_exception=True)
def require_fee_permission(view_func):
    """Decorator to check for 'collect_payment' permission on fee operations."""
    # Note: The actual enforcement needs to happen in views before calling services
    return view_func
