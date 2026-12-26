from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
from django.views.generic import RedirectView

from . import views
from .forms import LoginForm

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard")),
    path("login/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/", auth_views.PasswordChangeView.as_view(
        template_name="core/form.html", success_url=reverse_lazy("dashboard"),
        extra_context={"title": "Change my password"}), name="password_change"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("branches/", views.branches, name="branches"),
    path("branches/new/", views.create_branch, name="create_branch"),
    path("branches/<int:pk>/", views.edit_branch, name="edit_branch"),
    path("academic-years/", views.academic_years, name="academic_years"),
    path("academic-years/new/", views.create_academic_year, name="create_academic_year"),
    path("users/", views.users, name="users"),
    path("users/new/", views.create_user, name="create_user"),
    path("users/<int:pk>/", views.user_detail, name="user_detail"),
    path("users/<int:pk>/password/", views.set_password, name="set_password"),
    path("access/new/", views.create_access, name="create_access"),
]
