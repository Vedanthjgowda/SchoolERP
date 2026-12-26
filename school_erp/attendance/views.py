import datetime as dt

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.access import group_branch_ids
from core.audit import log
from core.forms import Styled
from django import forms
from fees.forms import Approval
from students.models import Enrollment, Section

from .models import AttendanceCorrection, StudentAttendance

MARK = "attendance.add_studentattendance"
APPROVE = "attendance.change_attendancecorrection"


def _sections(user):
    """Principals get every section in the branch, teachers only their own class."""
    principal = group_branch_ids(user, APPROVE)
    return Section.objects.filter(
        Q(school_class__branch_id__in=principal)
        | Q(school_class__branch_id__in=group_branch_ids(user, MARK), class_teacher=user)
    ).select_related("school_class__branch")


@login_required
def sections(request):
    rows = [([s.school_class.branch.code, str(s)], reverse("attendance_mark", args=[s.pk]))
            for s in _sections(request.user)]
    return render(request, "page.html", {"title": "Attendance", "tables": [("Your classes", ["Branch", "Class"], rows)]})


@login_required
def mark(request, pk):
    section = get_object_or_404(_sections(request.user), pk=pk)
    today = timezone.localdate()
    try:
        day = parse_date(request.GET.get("date", "")) or today
    except ValueError:
        day = today
    day = min(day, today)
    editable = day >= today - dt.timedelta(days=1)
    enrollments = (Enrollment.objects.filter(section=section, start_date__lte=day)
                   .filter(Q(end_date__isnull=True) | Q(end_date__gt=day))
                   .select_related("student").order_by("roll_no", "student__first_name"))
    if request.method == "POST":
        if not editable:
            raise PermissionDenied("Older attendance needs a correction.")
        with transaction.atomic():
            for e in enrollments:
                status = request.POST.get(f"s{e.pk}")
                if status in StudentAttendance.Status.values:
                    old = StudentAttendance.objects.filter(enrollment=e, date=day).first()
                    if old is None or old.status != status:
                        row, _ = StudentAttendance.objects.update_or_create(
                            enrollment=e, date=day, defaults={"status": status, "marked_by": request.user})
                        log(request.user, "attendance", row, e.branch_id,
                            {"status": [old.status if old else None, status]})
        messages.success(request, "Attendance saved.")
        return redirect(f"{request.path}?date={day}")
    marked = {a.enrollment_id: a for a in StudentAttendance.objects.filter(enrollment__in=enrollments, date=day)}
    return render(request, "attendance/mark.html", {
        "section": section, "day": day, "editable": editable, "statuses": StudentAttendance.Status.choices,
        "rows": [(e, marked.get(e.pk)) for e in enrollments]})


class CorrectionForm(Styled, Approval):
    new_status = forms.ChoiceField(choices=StudentAttendance.Status.choices)
    reason = forms.CharField()


@login_required
def correct(request, pk):
    row = get_object_or_404(StudentAttendance, pk=pk, enrollment__section__in=_sections(request.user))
    form = CorrectionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        branch = row.enrollment.branch_id
        if d["approver"] == request.user or branch not in group_branch_ids(d["approver"], APPROVE):
            form.add_error(None, "A different person with approval rights in this branch must approve.")
        else:
            with transaction.atomic():
                AttendanceCorrection.objects.create(
                    attendance=row, old_status=row.status, new_status=d["new_status"], reason=d["reason"],
                    requested_by=request.user, approved_by=d["approver"])
                log(request.user, "correction", row, branch, {"status": [row.status, d["new_status"]]})
                row.status = d["new_status"]
                row.save()
            messages.success(request, "Attendance corrected.")
            return redirect("attendance_mark", pk=row.enrollment.section_id)
    return render(request, "page.html", {
        "title": f"Correct {row.enrollment.student} on {row.date} (now {row.status})",
        "forms": [("correct", "Correction", form)]})


@login_required
def monthly(request, pk):
    section = get_object_or_404(_sections(request.user), pk=pk)
    today = timezone.localdate()
    counts = (StudentAttendance.objects.filter(
            enrollment__section=section, date__year=today.year, date__month=today.month)
        .values_list("enrollment__student__admission_no", "enrollment__student__first_name")
        .annotate(p=Count("id", filter=Q(status="present")), a=Count("id", filter=Q(status="absent")),
                  t=Count("id", filter=Q(status="late")), v=Count("id", filter=Q(status="leave")))
        .order_by("enrollment__student__admission_no"))
    return render(request, "page.html", {
        "title": f"{section}: {today:%B %Y}",
        "tables": [("", ["Admission no", "Name", "Present", "Absent", "Late", "Leave"],
                    [(list(c), None) for c in counts])]})
