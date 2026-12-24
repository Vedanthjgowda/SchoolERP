from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from core.access import BranchScopedQuerySet
from core.models import AcademicYear, Branch, TimeStamped

MONEY = dict(max_digits=12, decimal_places=2)


class FeeHead(TimeStamped):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="fee_heads")
    name = models.CharField(max_length=60)
    is_recurring = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "name"], name="uniq_fee_head")]

    def __str__(self):
        return self.name


class FeeStructure(TimeStamped):
    """What a class is charged. Changing it never alters fees already assigned to students."""
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    school_class = models.ForeignKey("students.SchoolClass", on_delete=models.PROTECT, related_name="fee_structures")
    fee_head = models.ForeignKey(FeeHead, on_delete=models.PROTECT)
    amount = models.DecimalField(**MONEY)
    installment_no = models.PositiveSmallIntegerField(default=1)
    due_date = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["academic_year", "school_class", "fee_head", "installment_no"], name="uniq_fee_structure")]


class StudentFee(TimeStamped):
    """What one student is charged. The amount is copied from the structure at assignment."""
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="fees")
    fee_structure = models.ForeignKey(FeeStructure, on_delete=models.PROTECT)
    amount = models.DecimalField(**MONEY)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrollment", "fee_structure"], name="uniq_student_fee")]


class ReceiptCounter(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "academic_year"], name="uniq_receipt_counter")]


class Payment(TimeStamped):
    class Mode(models.TextChoices):
        CASH = "cash"
        UPI = "upi"
        CHEQUE = "cheque"
        BANK_TRANSFER = "bank_transfer"
        ONLINE = "online"

    class Status(models.TextChoices):
        POSTED = "posted"
        REVERSED = "reversed"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="payments")
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="payments")
    receipt_no = models.CharField(max_length=40, unique=True)
    payment_date = models.DateField()
    amount = models.DecimalField(**MONEY)
    mode = models.CharField(max_length=14, choices=Mode.choices)
    reference = models.CharField(max_length=60, blank=True)
    idempotency_key = models.CharField(max_length=80, unique=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.POSTED)

    objects = BranchScopedQuerySet.as_manager()

    def delete(self, *args, **kwargs):
        raise ValidationError("Payments are never deleted. Reverse them instead.")


class PaymentAllocation(TimeStamped):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    student_fee = models.ForeignKey(StudentFee, on_delete=models.PROTECT, related_name="allocations")
    amount = models.DecimalField(**MONEY)


class FeeRefund(TimeStamped):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(**MONEY)
    mode = models.CharField(max_length=14, choices=Payment.Mode.choices)
    reference = models.CharField(max_length=60, blank=True)
    reason = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    refunded_on = models.DateField()


class LedgerQuerySet(BranchScopedQuerySet):
    """Ledger rows are append-only."""

    def update(self, **kwargs):
        raise ValidationError("Ledger entries cannot be changed.")

    def delete(self):
        raise ValidationError("Ledger entries cannot be deleted.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("Ledger entries cannot be changed.")


class FeeLedgerEntry(models.Model):
    """Single source of truth for balances. amount is signed: positive increases what the student
    owes, negative reduces it. Balance = sum of amounts for the enrollment."""

    class Type(models.TextChoices):
        CHARGE = "charge"
        PAYMENT = "payment"
        PAYMENT_REVERSAL = "payment_reversal"
        REFUND = "refund"
        CONCESSION = "concession"
        ADJUSTMENT = "adjustment"
        LATE_FINE = "late_fine"
        CARRY_FORWARD = "carry_forward"

    NEEDS_APPROVAL = {Type.CONCESSION, Type.PAYMENT_REVERSAL, Type.REFUND, Type.ADJUSTMENT, Type.CARRY_FORWARD}
    NO_REASON_NEEDED = {Type.CHARGE, Type.PAYMENT}

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="+")
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="ledger")
    student_fee = models.ForeignKey(StudentFee, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger")
    entry_type = models.CharField(max_length=20, choices=Type.choices)
    amount = models.DecimalField(**MONEY)
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_entries")
    reverses_entry = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversals")
    reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = LedgerQuerySet.as_manager()

    class Meta:
        permissions = [
            ("approve_fee_changes", "Can approve concessions, reversals, refunds and adjustments"),
            ("collect_payment", "Can collect fee payments"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["reverses_entry"], condition=Q(reverses_entry__isnull=False),
                                    name="one_reversal_per_entry"),
        ]
        indexes = [models.Index(fields=["enrollment", "entry_type"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Ledger entries cannot be changed. Add a reversal or adjustment instead.")
        if self.entry_type not in self.NO_REASON_NEEDED and not self.reason.strip():
            raise ValidationError("A reason is required for this entry type.")
        if self.entry_type in self.NEEDS_APPROVAL and self.approved_by_id is None:
            raise ValidationError("An approver is required for this entry type.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Ledger entries cannot be deleted.")
