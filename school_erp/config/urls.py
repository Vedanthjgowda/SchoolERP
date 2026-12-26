from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("fees/", include("fees.urls")),
    path("attendance/", include("attendance.urls")),
    path("students/", include("students.urls")),
]
