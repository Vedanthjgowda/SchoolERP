from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.messages.views import MessagesMixin
from django.utils.html import format_html

from .models import AcademicYear, AuditLog, Branch, User, UserBranchAccess


@admin.register(User)
class SchoolUserAdmin(MessagesMixin, UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Access", {"fields": ("has_all_branches",)}),)


admin.site.register([Branch, AcademicYear, UserBranchAccess])


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "branch", "action", "model", "object_id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class StudentInline(admin.TabularInline):
    model = "students.Student"
    fields = ("admission_no", "branch", "status")


@admin.register("students.Enrollment")
class EnrollmentAdmin(admin.ModelAdmin):
    inlines = [StudentInline]
    list_display = ("student", "section", "academic_year", "start_date", "status", "created_at")
    readonly_fields = ("student", "section", "academic_year", "start_date", "status", "created_at")

