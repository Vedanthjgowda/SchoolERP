"""Dashboard and school setup screens. Setup is for management only."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from students.models import Student

from .access import accessible_branch_ids, is_management, log_denied
from .audit import diff, log
from .forms import AcademicYearForm, AccessForm, BranchForm, NewUserForm, style
from .models import AcademicYear, Branch, User


def management_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_management(request.user):
            log_denied(request.user, view.__name__, request.path[:40])
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def _form_page(request, form, title, success_url, action="create"):
    if request.method == "POST" and form.is_valid():
        changes = diff(form) if action == "update" else None  # never log password fields
        obj = form.save()
        log(request.user, action, obj, changes=changes)
        messages.success(request, "Saved.")
        return redirect(success_url)
    return render(request, "core/form.html", {"form": form, "title": title})


@login_required
def dashboard(request):
    students = Student.objects.visible_to(request.user)
    return render(request, "dashboard.html", {
        "total_students": students.count(),
        "active_students": students.filter(status=Student.Status.ACTIVE).count(),
        "branch_count": len(accessible_branch_ids(request.user)),
        "current_year": AcademicYear.objects.filter(is_current=True).first(),
    })


@management_required
def branches(request):
    return render(request, "core/branches.html", {"branches": Branch.objects.order_by("name")})


@management_required
def create_branch(request):
    return _form_page(request, BranchForm(request.POST or None), "Add Branch", "branches")


@management_required
def edit_branch(request, pk):
    form = BranchForm(request.POST or None, instance=get_object_or_404(Branch, pk=pk))
    return _form_page(request, form, "Edit Branch", "branches", "update")


@management_required
def academic_years(request):
    return render(request, "core/academic_years.html",
                  {"years": AcademicYear.objects.order_by("-start_date")})


@management_required
def create_academic_year(request):
    return _form_page(request, AcademicYearForm(request.POST or None), "Add Academic Year", "academic_years")


@management_required
def users(request):
    return render(request, "core/users.html", {"users": User.objects.order_by("username")})


@management_required
def create_user(request):
    return _form_page(request, NewUserForm(request.POST or None), "Add User", "users")


@management_required
def user_detail(request, pk):
    person = get_object_or_404(User, pk=pk)
    access = person.branch_access.select_related("branch", "group")
    return render(request, "core/user_detail.html", {"person": person, "access": access})


@management_required
def create_access(request):
    form = AccessForm(request.POST or None, initial={"user": request.GET.get("user")})
    return _form_page(request, form, "Add Branch Access", "users")


@management_required
def set_password(request, pk):
    person = get_object_or_404(User, pk=pk)
    if person.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    form = SetPasswordForm(person, request.POST or None)
    style(form)
    return _form_page(request, form, f"Set password for {person.username}", "users", "set_password")
