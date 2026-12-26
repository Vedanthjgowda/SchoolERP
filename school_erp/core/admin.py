from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AcademicYear, AuditLog, Branch, User, UserBranchAccess

admin.site.site_header = "School ERP Administration"
admin.site.site_title = "School ERP"
admin.site.index_title = "Manage your school"
admin.site.site_url = "/dashboard/"


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AccessInline(admin.TabularInline):
    model = UserBranchAccess
    extra = 0


@admin.register(User)
class SchoolUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("School access", {"fields": ("has_all_branches",)}),)
    inlines = [AccessInline]  # give branch access on the same screen as the user
    list_display = ("username", "first_name", "last_name", "branch_access_summary", "is_staff", "is_active")
    list_filter = ("is_active", "is_staff", "has_all_branches", "branch_access__branch")

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("branch_access__branch", "branch_access__group")

    @admin.display(description="Branch access")
    def branch_access_summary(self, user):
        if user.is_superuser or user.has_all_branches:
            return "All branches"
        return ", ".join(f"{a.branch.code}: {a.group.name}" for a in user.branch_access.all()) or "None"


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "phone", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


class AcademicYearAdminForm(forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = "__all__"

    def _get_validation_exclusions(self):
        # save() un-marks the old current year, so don't reject ticking a new one.
        return super()._get_validation_exclusions() | {"is_current"}


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    form = AcademicYearAdminForm
    list_display = ("name", "start_date", "end_date", "is_current")
    ordering = ("-start_date",)


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "user", "branch", "action", "model", "object_id")
    list_filter = ("action", "model", "branch")
    search_fields = ("user__username", "object_id")
    list_select_related = ("user", "branch")
