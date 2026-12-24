from django.core.exceptions import ValidationError
from django.db import transaction

from fees.services import carry_forward

from .models import Enrollment, StudentTransfer


@transaction.atomic
def transfer_student(*, from_enrollment, to_section, transfer_date, approved_by, created_by,
                     reason="", roll_no=None):
    """Move a student to another branch mid-year.

    The old enrollment is closed and keeps all its fee and attendance history. The unpaid balance
    moves to the new enrollment through a carry_forward pair in the fee ledger."""
    if from_enrollment.status != Enrollment.Status.ENROLLED:
        raise ValidationError("Only an active enrollment can be transferred.")
    to_branch_id = to_section.branch_id
    if to_branch_id == from_enrollment.branch_id:
        raise ValidationError("Transfer is between branches. Use a section change within a branch.")

    new = Enrollment(student=from_enrollment.student, academic_year=from_enrollment.academic_year,
                     branch_id=to_branch_id, section=to_section, roll_no=roll_no,
                     start_date=transfer_date, status=Enrollment.Status.ENROLLED)
    new.full_clean(exclude=["roll_no"])
    new.save()

    from_enrollment.end_date = transfer_date
    from_enrollment.status = Enrollment.Status.TRANSFERRED_OUT
    from_enrollment.save(update_fields=["end_date", "status", "updated_at"])

    transfer = StudentTransfer.objects.create(
        student=from_enrollment.student, from_enrollment=from_enrollment, to_enrollment=new,
        from_branch=from_enrollment.branch, to_branch_id=to_branch_id,
        transfer_date=transfer_date, reason=reason, approved_by=approved_by)

    carry_forward(from_enrollment=from_enrollment, to_enrollment=new, created_by=created_by,
                  approved_by=approved_by, reason=f"Transfer to branch {new.branch.code}")
    return transfer
