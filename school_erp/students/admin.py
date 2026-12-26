from django.contrib import admin

from core.admin import ReadOnlyAdmin

from .models import (Enrollment, Guardian, SchoolClass, Section, Student, StudentDocument,
                     StudentGuardian, StudentTransfer)


class SectionInline(admin.TabularInline):
    model = Section
    extra = 1


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "display_order", "section_names")
    list_filter = ("branch",)
    search_fields = ("name",)
    inlines = [SectionInline]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("branch").prefetch_related("sections")

    @admin.display(description="Sections")
    def section_names(self, obj):
        return ", ".join(s.name for s in obj.sections.all()) or "-"


class GuardianLinkInline(admin.TabularInline):
    model = StudentGuardian
    extra = 0
    autocomplete_fields = ("guardian",)


class DocumentInline(admin.TabularInline):
    model = StudentDocument
    extra = 0


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("admission_no", "first_name", "last_name", "branch", "status")
    list_display_links = ("admission_no", "first_name")
    list_filter = ("branch", "status", "gender")
    search_fields = ("admission_no", "first_name", "last_name")
    list_select_related = ("branch",)
    inlines = [GuardianLinkInline, DocumentInline]


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "email")
    search_fields = ("name", "phone", "email")


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "academic_year", "branch", "section", "roll_no", "status")
    list_filter = ("academic_year", "branch", "status")
    search_fields = ("student__first_name", "student__last_name", "student__admission_no")
    list_select_related = ("student", "academic_year", "branch", "section__school_class__branch")
    autocomplete_fields = ("student",)


@admin.register(StudentTransfer)
class StudentTransferAdmin(ReadOnlyAdmin):  # create transfers from the app, so fees move too
    list_display = ("student", "from_branch", "to_branch", "transfer_date", "approved_by")
    list_filter = ("from_branch", "to_branch")
