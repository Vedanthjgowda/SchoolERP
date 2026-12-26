from django.urls import path

from . import views

urlpatterns = [
    path("", views.sections, name="attendance"),
    path("section/<int:pk>/", views.mark, name="attendance_mark"),
    path("section/<int:pk>/month/", views.monthly, name="attendance_month"),
    path("correct/<int:pk>/", views.correct, name="attendance_correct"),
]
