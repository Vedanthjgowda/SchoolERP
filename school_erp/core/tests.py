"""Screen tests: pages load, permissions hold, import and transfer work."""
import datetime as dt

from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from core.models import AcademicYear, Branch, User, UserBranchAccess
from students.models import Enrollment, SchoolClass, Section, Student

PASSWORD = "x-Str0ng-pass!"


class ScreenTests(TestCase):
    def setUp(self):
        self.a = Branch.objects.create(name="Zeta", code="A")
        self.b = Branch.objects.create(name="Alpha", code="B")
        self.year = AcademicYear.objects.create(name="2026-27", start_date=dt.date(2026, 6, 1),
                                                end_date=dt.date(2027, 3, 31), is_current=True)
        self.sec_a = Section.objects.create(school_class=SchoolClass.objects.create(branch=self.a, name="5"), name="A")
        self.sec_b = Section.objects.create(school_class=SchoolClass.objects.create(branch=self.b, name="5"), name="A")
        self.boss = User.objects.create_superuser("boss", password=PASSWORD)
        self.nobody = User.objects.create_user("nobody", password=PASSWORD)
        self.clerk = User.objects.create_user("clerk", password=PASSWORD)
        group = Group.objects.create(name="office")
        group.permissions.set(Permission.objects.filter(content_type__app_label="students"))
        UserBranchAccess.objects.create(user=self.clerk, branch=self.a, group=group)
        self.student = Student.objects.create(branch=self.a, admission_no="1", first_name="Asha")
        self.enr = Enrollment.objects.create(student=self.student, academic_year=self.year, branch=self.a,
                                             section=self.sec_a, start_date=dt.date(2026, 6, 1))

    def pages(self):
        s = self.student.pk
        return ["/dashboard/", "/branches/", "/branches/new/", f"/branches/{self.a.pk}/", "/academic-years/",
                "/academic-years/new/", "/users/", "/users/new/", f"/users/{self.clerk.pk}/",
                f"/users/{self.clerk.pk}/password/", "/access/new/", "/password/", "/students/", "/students/new/",
                f"/students/{s}/", f"/students/{s}/edit/", f"/students/{s}/enroll/",
                f"/students/{s}/guardians/add/", f"/students/enrollment/{self.enr.pk}/transfer/", "/students/import/"]

    def test_every_page_loads(self):
        self.assertEqual(self.client.get("/login/").status_code, 200)
        self.assertRedirects(self.client.get("/dashboard/"), "/login/?next=/dashboard/")
        self.client.force_login(self.boss)
        for url in self.pages():
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_user_without_access_is_refused(self):
        self.client.force_login(self.nobody)
        open_to_all = {"/dashboard/", "/password/", "/students/"}
        for url in self.pages():
            expected = 200 if url in open_to_all else (404 if "transfer" in url else 403)
            self.assertEqual(self.client.get(url).status_code, expected, url)
        self.client.post("/branches/new/", {"name": "HACKED", "code": "A"})
        self.a.refresh_from_db()
        self.assertEqual(self.a.name, "Zeta")

    def test_setup_forms_save(self):
        self.client.force_login(self.boss)
        self.client.post("/branches/new/", {"name": "C", "code": "C", "is_active": "on"})
        self.client.post("/academic-years/new/", {"name": "2027-28", "start_date": "2027-06-01",
                                                  "end_date": "2028-03-31", "make_current": "on"})
        self.client.post("/users/new/", {"username": "t", "password1": PASSWORD, "password2": PASSWORD})
        self.client.post(f"/users/{self.nobody.pk}/password/",
                         {"new_password1": "An0ther-pass!", "new_password2": "An0ther-pass!"})
        self.assertTrue(Branch.objects.filter(code="C").exists())
        self.assertEqual(AcademicYear.objects.get(is_current=True).name, "2027-28")
        self.assertTrue(User.objects.filter(username="t").exists())
        self.nobody.refresh_from_db()
        self.assertTrue(self.nobody.check_password("An0ther-pass!"))

    def test_clerk_admits_and_adds_guardian(self):
        self.client.force_login(self.clerk)
        data = {"branch": self.a.pk, "admission_no": "2", "first_name": "Ravi", "status": "active"}
        self.assertEqual(self.client.post("/students/new/", data).status_code, 302)
        data.update(branch=self.b.pk, admission_no="3")
        self.assertEqual(self.client.post("/students/new/", data).status_code, 200)  # other branch refused
        self.assertFalse(Student.objects.filter(admission_no="3").exists())
        self.client.post(f"/students/{self.student.pk}/guardians/add/",
                         {"guardian-name": "G", "guardian-phone": "9", "link-relation": "mother"})
        self.assertEqual(self.student.guardian_links.count(), 1)

    def upload(self, text):
        return self.client.post("/students/import/", {
            "branch": self.a.pk, "file": SimpleUploadedFile("s.csv", text.encode("utf-8-sig"))})

    def test_import_is_all_or_nothing(self):
        self.client.force_login(self.clerk)
        head = "Admission No.,First Name,Last Name,Gender,Date of Birth\r\n"
        bad = self.upload(head + "10,Aa,Bb,F,05/04/2015\r\n1,Dup,,M,\r\n")
        self.assertContains(bad, "Row 3")
        self.assertFalse(Student.objects.filter(admission_no="10").exists())
        self.assertEqual(self.upload(head + "10,Aa,Bb,F,05/04/2015\r\n11,Cc,,M,\r\n").status_code, 302)
        self.assertEqual(Student.objects.get(admission_no="10").date_of_birth, dt.date(2015, 4, 5))
        self.assertEqual(Student.objects.filter(branch=self.a).count(), 3)

    def test_transfer_needs_a_second_person(self):
        url = f"/students/enrollment/{self.enr.pk}/transfer/"
        data = {"to_section": self.sec_b.pk, "transfer_date": "2026-09-01", "reason": "moved",
                "approver_username": "clerk", "approver_password": PASSWORD}
        self.client.force_login(self.clerk)
        self.assertEqual(self.client.post(url, data).status_code, 200)  # cannot approve own transfer
        self.assertEqual(Enrollment.objects.count(), 1)
        data["approver_username"] = "boss"
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(Enrollment.objects.get(branch=self.b).student, self.student)
        receiver = User.objects.create_user("receiver", password=PASSWORD)
        UserBranchAccess.objects.create(user=receiver, branch=self.b, group=Group.objects.get(name="office"))
        self.client.force_login(receiver)
        self.assertEqual(self.client.get(f"/students/{self.student.pk}/").status_code, 200)
