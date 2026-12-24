import datetime as dt

from django.db import IntegrityError, transaction
from django.test import TestCase

from attendance.models import StudentAttendance
from core.models import AcademicYear, Branch, User
from students.models import Enrollment, SchoolClass, Section, Student


class AttendanceTests(TestCase):
    def test_one_record_per_student_per_day(self):
        branch = Branch.objects.create(name="A", code="A")
        year = AcademicYear.objects.create(name="2026-27", start_date=dt.date(2026, 6, 1), end_date=dt.date(2027, 3, 31))
        section = Section.objects.create(school_class=SchoolClass.objects.create(branch=branch, name="5"), name="A")
        student = Student.objects.create(branch=branch, admission_no="1", first_name="Asha")
        enr = Enrollment.objects.create(student=student, academic_year=year, branch=branch, section=section,
                                        start_date=dt.date(2026, 6, 1))
        teacher = User.objects.create_user("teacher", password="x")
        StudentAttendance.objects.create(enrollment=enr, date=dt.date(2026, 7, 1), status="present", marked_by=teacher)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StudentAttendance.objects.create(enrollment=enr, date=dt.date(2026, 7, 1), status="absent", marked_by=teacher)
