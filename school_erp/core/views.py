from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import render

from core.access import accessible_branch_ids
from students.models import Enrollment, Student


class SchoolLoginView(LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True


@login_required
def dashboard(request):
    student_ids = accessible_branch_ids(request.user)
    branch_count = len(student_ids)
    students = Student.objects.for_user(request.user)
    enrollments = Enrollment.objects.for_user(request.user)

    context = {
        "branch_count": branch_count,
        "student_count": students.count(),
        "active_enrollment_count": enrollments.filter(status="enrolled").count(),
        "recent_students": students.select_related("branch").order_by("-created_at")[:8],
    }
    return render(request, "dashboard.html", context)
