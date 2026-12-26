from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate

from core.access import branch_ids_with_perm, log_denied
from core.audit import diff, log
from core.models import AcademicYear

from .forms import EnrollmentForm, GuardianForm, ImportForm, StudentForm, StudentGuardianForm, TransferForm
from .importer import import_students
from .models import Enrollment, Guardian, Student, StudentGuardian
from .services import transfer_student


def _branches_for(user, perm):
    ids = branch_ids_with_perm(user, perm)
    if not ids:
        raise PermissionDenied
    return ids


def _visible_student(user, pk):
    student = Student.objects.visible_to(user).filter(pk=pk).first()
    if student is None:
        log_denied(user, "Student", pk)
        raise PermissionDenied("No access to this record.")
    return student


def _require_for_student(user, student, perm):
    """The permission must be held in a branch the student belongs to now."""
    theirs = set(student.enrollments.filter(status="enrolled").values_list("branch_id", flat=True))
    theirs = theirs or {student.branch_id}
    if not theirs & set(branch_ids_with_perm(user, perm)):
        raise PermissionDenied


@login_required
def student_list(request):
    students = Student.objects.visible_to(request.user).select_related("branch").order_by("first_name", "last_name")
    query = request.GET.get("q", "").strip()
    if query:
        students = students.filter(Q(first_name__icontains=query) | Q(last_name__icontains=query)
                                   | Q(admission_no__icontains=query))
    return render(request, "students/student_list.html", {"students": students, "query": query})


@login_required
def student_detail(request, pk):
    student = _visible_student(request.user, pk)
    enrollments = (Enrollment.objects.for_user(request.user).filter(student=student)
                   .select_related("academic_year", "branch", "section__school_class").order_by("start_date"))
    guardians = StudentGuardian.objects.filter(student=student).select_related("guardian")
    return render(request, "students/student_detail.html",
                  {"student": student, "enrollments": enrollments, "guardians": guardians})


@login_required
def student_create(request):
    ids = _branches_for(request.user, "students.add_student")
    form = StudentForm(request.POST or None, request.FILES or None, branch_ids=ids)
    if request.method == "POST" and form.is_valid():
        student = form.save()
        log(request.user, "create", student, student.branch_id)
        messages.success(request, "Student admitted successfully.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/student_form.html", {"form": form, "title": "Admit Student"})


@login_required
def student_edit(request, pk):
    student = _visible_student(request.user, pk)
    _require_for_student(request.user, student, "students.change_student")
    ids = branch_ids_with_perm(request.user, "students.change_student")
    form = StudentForm(request.POST or None, request.FILES or None, instance=student, branch_ids=ids)
    if request.method == "POST" and form.is_valid():
        changes = diff(form)
        form.save()
        log(request.user, "update", student, student.branch_id, changes)
        messages.success(request, "Student details updated.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/student_form.html", {"form": form, "title": "Edit Student"})


@login_required
def enrollment_create(request, student_pk):
    student = _visible_student(request.user, student_pk)
    ids = _branches_for(request.user, "students.add_enrollment")
    initial = {"branch": student.branch_id, "start_date": localdate(),
               "academic_year": AcademicYear.objects.filter(is_current=True).first()}
    form = EnrollmentForm(request.POST or None, initial=initial, instance=Enrollment(student=student),
                          branch_ids=ids)
    if request.method == "POST" and form.is_valid():
        enrollment = form.save()
        log(request.user, "create", enrollment, enrollment.branch_id)
        messages.success(request, "Enrollment created.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/enrollment_form.html", {"form": form, "student": student})


@login_required
def guardian_add(request, student_pk):
    student = _visible_student(request.user, student_pk)
    _require_for_student(request.user, student, "students.add_studentguardian")
    guardian_form = GuardianForm(request.POST or None, prefix="guardian")
    link_form = StudentGuardianForm(request.POST or None, prefix="link")
    if request.method == "POST" and guardian_form.is_valid() and link_form.is_valid():
        data = guardian_form.cleaned_data
        with transaction.atomic():
            # Same name and phone means the same parent, so siblings share one record.
            guardian = (Guardian.objects.filter(name__iexact=data["name"], phone=data["phone"]).first()
                        or guardian_form.save())
            link, created = StudentGuardian.objects.get_or_create(
                student=student, guardian=guardian, defaults=link_form.cleaned_data)
        if created:
            log(request.user, "create", link, student.branch_id)
            messages.success(request, "Guardian linked to student.")
        else:
            messages.error(request, "That guardian is already linked.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/guardian_form.html",
                  {"student": student, "guardian_form": guardian_form, "link_form": link_form})


@login_required
def transfer_create(request, enrollment_pk):
    enrollment = get_object_or_404(Enrollment.objects.for_user(request.user), pk=enrollment_pk)
    if enrollment.branch_id not in branch_ids_with_perm(request.user, "students.add_studenttransfer"):
        raise PermissionDenied
    form = TransferForm(request.POST or None, enrollment=enrollment)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        # Second person signs off by entering their own login.
        approver = authenticate(request, username=data["approver_username"], password=data["approver_password"])
        if approver is None:
            form.add_error(None, "Approver username or password is incorrect.")
        else:
            try:
                transfer = transfer_student(
                    from_enrollment=enrollment, to_section=data["to_section"],
                    transfer_date=data["transfer_date"], reason=data["reason"],
                    approved_by=approver, created_by=request.user)
            except (ValidationError, PermissionDenied) as exc:
                enrollment.refresh_from_db()
                form.add_error(None, " ".join(getattr(exc, "messages", [str(exc)])))
            else:
                log(request.user, "create", transfer, transfer.to_branch_id)
                messages.success(request, "Student transferred and fee balance carried forward.")
                return redirect("student_detail", pk=enrollment.student_id)
    return render(request, "students/transfer_form.html", {"enrollment": enrollment, "form": form})


@login_required
def bulk_import_students(request):
    ids = _branches_for(request.user, "students.add_student")
    form = ImportForm(request.POST or None, request.FILES or None, branch_ids=ids)
    errors = []
    if request.method == "POST" and form.is_valid():
        branch = form.cleaned_data["branch"]
        created, errors = import_students(form.cleaned_data["file"], branch)
        if not errors:
            for student in created:
                log(request.user, "import", student, branch.pk)
            messages.success(request, f"{len(created)} students imported.")
            return redirect("student_list")
    return render(request, "students/bulk_import.html", {"form": form, "errors": errors[:50]})
