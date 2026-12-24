import csv
from io import TextIOWrapper

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from openpyxl import load_workbook

from core.access import accessible_branch_ids, get_for_user_or_deny
from core.models import AcademicYear, Branch

from .forms import EnrollmentForm, GuardianForm, StudentForm, StudentGuardianForm
from .models import Enrollment, Guardian, Section, Student, StudentGuardian, StudentTransfer
from .services import transfer_student


@login_required
def student_list(request):
    students = Student.objects.for_user(request.user).select_related("branch").order_by("first_name", "last_name")
    query = request.GET.get("q", "").strip()
    if query:
        students = students.filter(first_name__icontains=query) | students.filter(last_name__icontains=query) | students.filter(admission_no__icontains=query)
    return render(request, "students/student_list.html", {"students": students, "query": query})


@login_required
def student_detail(request, pk):
    student = get_for_user_or_deny(Student, request.user, pk)
    enrollments = Enrollment.objects.for_user(request.user).filter(student=student).select_related("academic_year", "branch", "section__school_class")
    guardians = StudentGuardian.objects.filter(student=student).select_related("guardian")
    return render(request, "students/student_detail.html", {
        "student": student,
        "enrollments": enrollments,
        "guardians": guardians,
    })


@login_required
def student_create(request):
    if not (request.user.has_perm("students.add_student") or request.user.has_all_branches):
        raise PermissionDenied
    form = StudentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        student = form.save()
        # After save, enforce the same branch access used by all student workflows.
        get_for_user_or_deny(Student, request.user, student.pk)
        messages.success(request, "Student admitted successfully.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/student_form.html", {"form": form, "title": "Admit Student"})


@login_required
def student_edit(request, pk):
    if not (request.user.has_perm("students.change_student") or request.user.has_all_branches):
        raise PermissionDenied
    student = get_for_user_or_deny(Student, request.user, pk)
    form = StudentForm(request.POST or None, request.FILES or None, instance=student)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Student details updated.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/student_form.html", {"form": form, "title": "Edit Student"})


@login_required
def enrollment_create(request, student_pk):
    student = get_for_user_or_deny(Student, request.user, student_pk)
    from django.utils.timezone import localdate

    initial = {"student": student, "branch": student.branch, "academic_year": AcademicYear.objects.filter(is_current=True).first(), "start_date": localdate()}
    form = EnrollmentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            enrollment = form.save(commit=False)
            if enrollment.branch_id not in accessible_branch_ids(request.user):
                raise PermissionDenied
            enrollment.full_clean()
            enrollment.save()
            messages.success(request, "Enrollment created.")
            return redirect("student_detail", pk=student.pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "students/enrollment_form.html", {"form": form, "student": student})


@login_required
def guardian_add(request, student_pk):
    student = get_for_user_or_deny(Student, request.user, student_pk)
    guardian_form = GuardianForm(request.POST or None, prefix="guardian")
    link_form = StudentGuardianForm(request.POST or None, prefix="link")
    if request.method == "POST" and guardian_form.is_valid() and link_form.is_valid():
        guardian = guardian_form.save()
        link = link_form.save(commit=False)
        link.student = student
        link.guardian = guardian
        link.save()
        messages.success(request, "Guardian linked to student.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "students/guardian_form.html", {
        "student": student,
        "guardian_form": guardian_form,
        "link_form": link_form,
    })


@login_required
def transfer_create(request, enrollment_pk):
    enrollment = get_object_or_404(Enrollment.objects.for_user(request.user), pk=enrollment_pk)
    sections = Section.objects.select_related("school_class", "school_class__branch").exclude(school_class__branch=enrollment.branch)
    if request.method == "POST":
        to_section = get_object_or_404(Section, pk=request.POST.get("to_section"))
        reason = request.POST.get("reason", "")
        transfer_date = request.POST.get("transfer_date")
        try:
            transfer = transfer_student(
                from_enrollment=enrollment,
                to_section=to_section,
                transfer_date=transfer_date,
                approved_by=request.user,
                created_by=request.user,
                reason=reason,
            )
            messages.success(request, "Student transferred and fee balance carried forward.")
            return redirect("student_detail", pk=enrollment.student_id)
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
    return render(request, "students/transfer_form.html", {"enrollment": enrollment, "sections": sections})


def _process_student_csv(io_obj, student_data, current_user):
    """Convert CSV/XLSX row to Student record. Returns (created, errors)."""
    records = []
    io = TextIOWrapper(io_obj, encoding="utf-8")
    try:
        reader = csv.DictReader(io)
        for idx, row in enumerate(reader):
            data = {
                "first_name": row.get("First Name", "").strip(),
                "last_name": row.get("Last Name", "").strip(),
                "gender": (row.get("Gender", "") or "Select").lower().strip(),
                "admission_no": (row.get("Admission No", "") or "").strip(),
                "date_of_birth": row.get("Date of Birth", ""),
                "address": row.get("Address", ""),
                "status": row.get("Status", "active"),
            }
            if data["first_name"].isdigit() and not any(data[k] for k in ["last_name", "gender", "admission_no"]):
                continue
            try:
                student, errors = _create_student_from_csv(current_user, data)
                if not student:
                    records.append((idx, errors))
            except PermissionDenied as exc:
                messages.error(request, f"Student {idx + 1}: Branch access denied")
                continue
    except Exception:
        return False, ["Import failed due to file format error."]
    return True, records


def _create_student_from_csv(current_user, data):
    from .models import Student
    if not all(data[k].strip() for k in ["first_name", "last_name"]):
        return None, ["Name is required"]

    if len(data["first_name"]) > 80 or len(data["last_name"]) > 80:
        return None, ["Name too long"]

    try:
        branch = Branch.objects.select_for_update().filter(is_active=True).order_by("name").first()
    except PermissionDenied as exc:
        messages.error(request, "No accessible branches.")
        return None, ["Branch access error"]
    if not branch:
        return None, ["Branch access error"]

    try:
        admission_no = data["admission_no"].strip()
    except (ValidationError, PermissionDenied):
        return None, ["Invalid admission number"]

    student = Student.objects.create(
        branch=branch,
        admission_no=admission_no,
        first_name=data["first_name"],
        last_name=data["last_name"],
        date_of_birth=(_parse_date(data.get("Date of Birth", ""), data["date_of_birth"])),
        gender=data.get("Gender", "").lower().strip(),
        address=data.get("Address", ""),
        status=_normalize_status(data.get("Status", "active")),
    )
    return student, None


def _parse_date(date_str, raw):
    from datetime import date
    if isinstance(date_str, date):
        return date_str
    try:
        d = date(int(raw[:4]), int(raw[5:7]), int(raw[8:10]))
    except (ValueError, IndexError):
        pass
    return raw


def _normalize_status(val):
    from .models import Student as Model
    s = str(val).lower().strip()
    if s in ["active"]:
        return "active"
    try:
        st = getattr(Model.Status, s.upper())
    except AttributeError:
        pass
    return "active"


@login_required
@login_required
def bulk_import_students(request):
    from .models import Student, Enrollment

    # Serve CSV/Excel as-is or process.
    if request.method == "POST":
        file_name = request.FILES.get("file")
        if not file_name:
            messages.error(request, "No file uploaded.")
            return redirect("bulk_import_students")

        # Read the file content and serve it inline (for CSV/XLSX).
        def stream_file(io):
            if hasattr(io, "read"):
                return io.read().replace("\r\n", "\n").decode("utf-8")
            return str(io)

        file_stream = stream_file(file_name)
        lines = [l for l in file_stream.split("\n") if l.strip()]

        # For CSV files: comma-separated, first row = headers.
        if lines and "Admission No." in lines[0] or "admission_no" in lines[0]:
            io_obj = TextIOWrapper(io.BytesIO(file_stream.encode("utf-8")), encoding="utf-8")
            try:
                records = []
                reader = csv.DictReader(io_obj)
                for idx, row in enumerate(reader):
                    data = {
                        "first_name": row.get("First Name", "").strip(),
                        "last_name": row.get("Last Name", "").strip(),
                        "gender": (row.get("Gender", "") or "Select").lower().strip(),
                        "admission_no": (row.get("Admission No.", "") or "").strip(),
                        "date_of_birth": row.get("Date of Birth", ""),
                        "address": row.get("Address", ""),
                        "status": _normalize_status(row.get("Status", "active")),
                    }
                    if data["first_name"].isdigit() and not any(data[k] for k in ["last_name", "gender", "admission_no"]):
                        continue
                    try:
                        student, errors = _create_student_from_csv(request.user, data)
                        if not student:
                            records.append((idx + 1, errors))
                    except PermissionDenied as exc:
                        messages.error(request, f"Student {idx + 1}: Branch access denied")
                messages.success(request, f"{records.count(None)} students created.")
            except Exception as exc:
                messages.error(request, f"Import failed: {exc}")

    elif request.method == "GET":
        return render(request, "students/bulk_import.html")

