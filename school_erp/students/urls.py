from django.urls import path

from . import views

urlpatterns = [
    path("", views.student_list, name="student_list"),
    path("new/", views.student_create, name="student_create"),
    path("<int:pk>/", views.student_detail, name="student_detail"),
    path("<int:pk>/edit/", views.student_edit, name="student_edit"),
    path("<int:student_pk>/enroll/", views.enrollment_create, name="enrollment_create"),
    path("<int:student_pk>/guardians/add/", views.guardian_add, name="guardian_add"),
    path("enrollment/<int:enrollment_pk>/transfer/", views.transfer_create, name="transfer_create"),
    path("import/", views.bulk_import_students, name="bulk_import_students"),
]
