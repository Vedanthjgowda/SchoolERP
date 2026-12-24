from django.contrib import admin

from .models import (FeeHead, FeeLedgerEntry, FeeRefund, FeeStructure, Payment, PaymentAllocation,
                     ReceiptCounter, StudentFee)

admin.site.register([FeeHead, FeeStructure, StudentFee, ReceiptCounter, FeeRefund, PaymentAllocation])


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FeeLedgerEntry)
class FeeLedgerEntryAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "enrollment", "entry_type", "amount", "approved_by")


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = ("receipt_no", "payment_date", "enrollment", "amount", "mode", "status")
