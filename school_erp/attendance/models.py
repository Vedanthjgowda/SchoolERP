from django.conf import settings
from django.db import models

from core.models import TimeStamped


class StudentAttendance(TimeStamped):
    class Status(models.TextChoices):
        PRESENT = "present"
        ABSENT = "absent"
        LATE = "late"
        LEAVE = "leave"

    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="attendance")
    date = models.DateField()
    status = models.CharField(max_length=8, choices=Status.choices)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrollment", "date"], name="uniq_attendance_day")]


class LeaveRequest(TimeStamped):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="leave_requests")
    from_date = models.DateField()
    to_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.PROTECT, related_name="+")


class AttendanceCorrection(TimeStamped):
    """Attendance older than a day (configurable) changes only through an approved correction.
    The original value stays on record here."""
    attendance = models.ForeignKey(StudentAttendance, on_delete=models.PROTECT, related_name="corrections")
    old_status = models.CharField(max_length=8)
    new_status = models.CharField(max_length=8, choices=StudentAttendance.Status.choices)
    reason = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="+")
