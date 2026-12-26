from django.contrib import admin

from core.admin import ReadOnlyAdmin

from .models import (FeeHead, FeeLedgerEntry, FeeRefund, FeeStructure, Payment, PaymentAllocation,
                     ReceiptCounter, StudentFee)


@admin.register(FeeHead)
class FeeHeadAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "is_recurring")
    list_filter = ("branch", "is_recurring")


@admin.register(FeeStructure)
class FeeStructureAdmin(admin.ModelAdmin):
    list_display = ("school_class", "fee_head", "academic_year", "installment_no", "amount", "due_date")
    list_filter = ("academic_year", "school_class__branch")


# Money records change only through fees/services.py, so the ledger stays correct.
@admin.register(StudentFee, ReceiptCounter, FeeRefund, PaymentAllocation)
class MoneyRecordAdmin(ReadOnlyAdmin):
    pass


@admin.register(FeeLedgerEntry)
class FeeLedgerEntryAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "enrollment", "entry_type", "amount", "approved_by")
    list_filter = ("entry_type", "branch")


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = ("receipt_no", "payment_date", "enrollment", "amount", "mode", "status")
    list_filter = ("branch", "mode", "status")
    search_fields = ("receipt_no", "reference")
