"""All money operations. Each one runs in a single database transaction and only ever adds
ledger entries. Views must call these, never write ledger rows directly."""
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from core.access import branch_ids_with_perm

from .models import (FeeLedgerEntry, FeeRefund, Payment, PaymentAllocation, ReceiptCounter,
                     StudentFee)

T = FeeLedgerEntry.Type
ZERO = Decimal("0.00")
APPROVE_PERM = "fees.approve_fee_changes"


def money(value):
    return Decimal(value).quantize(Decimal("0.01"))


def _sum(qs):
    return qs.aggregate(t=Sum("amount"))["t"] or ZERO


def balance(enrollment):
    """Positive = due, negative = advance."""
    return _sum(FeeLedgerEntry.objects.filter(enrollment=enrollment))


def collected(enrollment):
    """Money received and kept: payments, less reversals and refunds."""
    kinds = [T.PAYMENT, T.PAYMENT_REVERSAL, T.REFUND]
    return -_sum(FeeLedgerEntry.objects.filter(enrollment=enrollment, entry_type__in=kinds))


def fee_outstanding(student_fee):
    return _sum(FeeLedgerEntry.objects.filter(student_fee=student_fee))


def require_approver(approver, created_by, branch_id):
    if approver is None:
        raise ValidationError("An approver is required.")
    if created_by is not None and approver.pk == created_by.pk:
        raise ValidationError("The person who enters a change cannot approve it.")
    if branch_id not in branch_ids_with_perm(approver, APPROVE_PERM):
        raise PermissionDenied("This user cannot approve fee changes for this branch.")


def _entry(enrollment, entry_type, amount, created_by, **extra):
    return FeeLedgerEntry.objects.create(
        branch_id=enrollment.branch_id, enrollment=enrollment, entry_type=entry_type,
        amount=money(amount), created_by=created_by, **extra)


@transaction.atomic
def assign_fee(*, enrollment, fee_structure, created_by):
    if fee_structure.school_class_id != enrollment.section.school_class_id:
        raise ValidationError("Fee structure belongs to a different class.")
    if fee_structure.academic_year_id != enrollment.academic_year_id:
        raise ValidationError("Fee structure belongs to a different academic year.")
    sf = StudentFee.objects.create(enrollment=enrollment, fee_structure=fee_structure,
                                   amount=fee_structure.amount)
    _entry(enrollment, T.CHARGE, sf.amount, created_by, student_fee=sf)
    return sf


def _auto_allocate(enrollment, amount):
    fees = (StudentFee.objects.filter(enrollment=enrollment)
            .select_related("fee_structure")
            .order_by("fee_structure__due_date", "fee_structure__installment_no", "id"))
    left, out = amount, []
    for sf in fees:
        due = fee_outstanding(sf)
        if due <= 0:
            continue
        take = min(due, left)
        out.append((sf, take))
        left -= take
        if left == 0:
            break
    return out


def _next_receipt_no(enrollment):
    counter, _ = (ReceiptCounter.objects.select_for_update()
                  .get_or_create(branch_id=enrollment.branch_id, academic_year_id=enrollment.academic_year_id))
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return f"{enrollment.branch.code}/{enrollment.academic_year.name}/{counter.last_number:05d}"


@transaction.atomic
def record_payment(*, enrollment, amount, mode, idempotency_key, received_by,
                   allocations=None, reference="", payment_date=None):
    """allocations: list of (StudentFee, amount). If omitted, the payment goes to the oldest due
    installments first. Anything left over is held as an advance."""
    amount = money(amount)
    existing = Payment.objects.filter(idempotency_key=idempotency_key).first()
    if existing:  # a double click or a retry
        if existing.enrollment_id != enrollment.id or existing.amount != amount:
            raise ValidationError("This idempotency key was already used for a different payment.")
        return existing
    if amount <= 0:
        raise ValidationError("Amount must be positive.")

    if allocations is None:
        allocations = _auto_allocate(enrollment, amount)
    allocations = [(sf, money(a)) for sf, a in allocations]
    for sf, a in allocations:
        if a <= 0:
            raise ValidationError("Allocation amounts must be positive.")
        if sf.enrollment_id != enrollment.id:
            raise ValidationError("Allocation is for another student's fee.")
    allocated = sum((a for _, a in allocations), ZERO)
    if allocated > amount:
        raise ValidationError("Allocations add up to more than the payment.")

    payment = Payment.objects.create(
        branch_id=enrollment.branch_id, enrollment=enrollment,
        receipt_no=_next_receipt_no(enrollment), payment_date=payment_date or timezone.localdate(),
        amount=amount, mode=mode, reference=reference, idempotency_key=idempotency_key,
        received_by=received_by)
    for sf, a in allocations:
        PaymentAllocation.objects.create(payment=payment, student_fee=sf, amount=a)
        _entry(enrollment, T.PAYMENT, -a, received_by, student_fee=sf, payment=payment)
    if amount > allocated:  # advance
        _entry(enrollment, T.PAYMENT, -(amount - allocated), received_by, payment=payment)
    return payment


@transaction.atomic
def reverse_payment(*, payment, reason, approved_by, created_by):
    require_approver(approved_by, created_by, payment.branch_id)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == Payment.Status.REVERSED:
        raise ValidationError("Payment is already reversed.")
    if payment.refunds.exists():
        raise ValidationError("A payment with refunds cannot be reversed.")
    for entry in payment.ledger_entries.filter(entry_type=T.PAYMENT):
        _entry(payment.enrollment, T.PAYMENT_REVERSAL, -entry.amount, created_by,
               student_fee=entry.student_fee, payment=payment, reverses_entry=entry,
               reason=reason, approved_by=approved_by)
    payment.status = Payment.Status.REVERSED
    payment.save(update_fields=["status", "updated_at"])
    return payment


@transaction.atomic
def refund_payment(*, payment, amount, mode, reason, requested_by, approved_by,
                   reference="", refunded_on=None):
    require_approver(approved_by, requested_by, payment.branch_id)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    amount = money(amount)
    if payment.status != Payment.Status.POSTED:
        raise ValidationError("Only a posted payment can be refunded.")
    already = payment.refunds.aggregate(t=Sum("amount"))["t"] or ZERO
    if amount <= 0 or already + amount > payment.amount:
        raise ValidationError("Refund must be positive and cannot exceed the amount paid.")
    refund = FeeRefund.objects.create(
        payment=payment, amount=amount, mode=mode, reference=reference, reason=reason,
        requested_by=requested_by, approved_by=approved_by,
        refunded_on=refunded_on or timezone.localdate())
    _entry(payment.enrollment, T.REFUND, amount, requested_by, payment=payment,
           reason=reason, approved_by=approved_by)
    return refund


@transaction.atomic
def apply_concession(*, enrollment, amount, reason, approved_by, created_by, student_fee=None):
    require_approver(approved_by, created_by, enrollment.branch_id)
    amount = money(amount)
    if amount <= 0:
        raise ValidationError("Concession amount must be positive.")
    return _entry(enrollment, T.CONCESSION, -amount, created_by, student_fee=student_fee,
                  reason=reason, approved_by=approved_by)


@transaction.atomic
def adjust(*, enrollment, amount, reason, approved_by, created_by, student_fee=None):
    """Signed correction. Use it instead of editing anything."""
    require_approver(approved_by, created_by, enrollment.branch_id)
    return _entry(enrollment, T.ADJUSTMENT, amount, created_by, student_fee=student_fee,
                  reason=reason, approved_by=approved_by)


@transaction.atomic
def add_late_fine(*, student_fee, amount, reason, created_by):
    amount = money(amount)
    if amount <= 0:
        raise ValidationError("Fine must be positive.")
    return _entry(student_fee.enrollment, T.LATE_FINE, amount, created_by,
                  student_fee=student_fee, reason=reason)


@transaction.atomic
def carry_forward(*, from_enrollment, to_enrollment, created_by, approved_by, reason):
    """Move an unpaid balance (or advance) to a new enrollment as a matched pair of entries."""
    require_approver(approved_by, created_by, to_enrollment.branch_id)
    if from_enrollment.student_id != to_enrollment.student_id:
        raise ValidationError("Carry forward is only between enrollments of the same student.")
    due = balance(from_enrollment)
    if due == 0:
        return None
    _entry(from_enrollment, T.CARRY_FORWARD, -due, created_by, reason=reason, approved_by=approved_by)
    _entry(to_enrollment, T.CARRY_FORWARD, due, created_by, reason=reason, approved_by=approved_by)
    return due
