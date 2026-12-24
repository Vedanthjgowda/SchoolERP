from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import SchoolLoginView, dashboard

urlpatterns = [
    path("login/", SchoolLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("", dashboard, name="dashboard"),
]
