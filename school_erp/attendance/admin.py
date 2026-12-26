from django.contrib import admin

from .models import AttendanceCorrection, LeaveRequest, StudentAttendance


@admin.register(StudentAttendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("date", "enrollment", "status", "marked_by")
    list_filter = ("status", "date", "enrollment__branch")
    search_fields = ("enrollment__student__first_name", "enrollment__student__admission_no")


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("enrollment", "from_date", "to_date", "status", "decided_by")
    list_filter = ("status",)


admin.site.register(AttendanceCorrection)
