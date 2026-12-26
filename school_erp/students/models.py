from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.access import BranchScopedQuerySet, accessible_branch_ids
from core.models import AcademicYear, Branch, TimeStamped


class SchoolClass(TimeStamped):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="classes")
    name = models.CharField(max_length=40)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "name"], name="uniq_class_per_branch")]
        ordering = ["branch", "display_order"]

    def __str__(self):
        return f"{self.branch.code} {self.name}"


class Section(TimeStamped):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=10)
    class_teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                      on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school_class", "name"], name="uniq_section")]

    @property
    def branch_id(self):
        return self.school_class.branch_id

    def __str__(self):
        return f"{self.school_class} {self.name}"


class StudentQuerySet(BranchScopedQuerySet):
    def visible_to(self, user):
        """Admitted in one of the user's branches, or currently enrolled there (transfers)."""
        ids = accessible_branch_ids(user)
        return self.filter(models.Q(branch_id__in=ids) |
                           models.Q(enrollments__branch_id__in=ids, enrollments__status="enrolled")).distinct()


class Student(TimeStamped):
    class Status(models.TextChoices):
        ACTIVE = "active"
        TRANSFERRED = "transferred"
        LEFT = "left"
        ALUMNI = "alumni"

    # Branch of first admission only. The branch attended in a given year comes from Enrollment.
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="students")
    admission_no = models.CharField(max_length=30)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, blank=True)
    address = models.TextField(blank=True)
    photo = models.FileField(upload_to="students/photos/", blank=True)
    admission_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)

    objects = StudentQuerySet.as_manager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "admission_no"], name="uniq_admission_no")]

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()


class Guardian(TimeStamped):
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    occupation = models.CharField(max_length=80, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="guardian_profile")

    def __str__(self):
        return self.name


class StudentGuardian(TimeStamped):
    """Many-to-many link, so siblings share one guardian record, one login and one alert number."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="student_links")
    relation = models.CharField(max_length=30)
    is_primary = models.BooleanField(default=False)
    receives_alerts = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "guardian"], name="uniq_student_guardian")]


class StudentDocument(TimeStamped):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=40)
    file = models.FileField(upload_to="students/documents/")  # serve through access-checked views only
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")


class Enrollment(TimeStamped):
    class Status(models.TextChoices):
        ENROLLED = "enrolled"
        PROMOTED = "promoted"
        DETAINED = "detained"
        LEFT = "left"
        TRANSFERRED_OUT = "transferred_out"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="enrollments")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="enrollments")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="enrollments")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="enrollments")
    roll_no = models.PositiveIntegerField(null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ENROLLED)

    objects = BranchScopedQuerySet.as_manager()

    class Meta:
        # A mid-year transfer closes one enrollment and opens another in a different branch.
        constraints = [models.UniqueConstraint(fields=["student", "academic_year", "branch"],
                                               name="uniq_enrollment")]

    def clean(self):
        if self.section_id and self.section.branch_id != self.branch_id:
            raise ValidationError("Section does not belong to this branch.")

    def __str__(self):
        return f"{self.student} {self.academic_year} {self.section}"


class StudentTransfer(TimeStamped):
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="transfers")
    from_enrollment = models.OneToOneField(Enrollment, on_delete=models.PROTECT, related_name="transfer_out")
    to_enrollment = models.OneToOneField(Enrollment, on_delete=models.PROTECT, related_name="transfer_in")
    from_branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="+")
    to_branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="+")
    transfer_date = models.DateField()
    reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
