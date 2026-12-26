from django.urls import path

from . import views

urlpatterns = [
    path("account/<int:pk>/", views.account, name="fee_account"),
    path("receipt/<int:pk>/", views.receipt, name="fee_receipt"),
    path("collection/", views.collection_report, name="fee_collection"),
    path("dues/", views.dues, name="fee_dues"),
    path("setup/", views.setup, name="fee_setup"),
]
