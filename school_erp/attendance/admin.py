from django.contrib import admin

from .models import AttendanceCorrection, LeaveRequest, StudentAttendance

admin.site.register([StudentAttendance, LeaveRequest, AttendanceCorrection])
