import datetime as dt
import io

from django.contrib.auth import authenticate
from django.core.management import call_command
from django.contrib.auth.models import Group
from django.utils import timezone

from attendance.models import AttendanceCorrection, StudentAttendance
from fees import services as fs
from fees.models import FeeHead, Payment
from fees.tests import FeeBase
from core.models import User, UserBranchAccess

PW = "x-Str0ng-pass!"


class Phase1ScreenTests(FeeBase):
    def setUp(self):
        super().setUp()
        call_command("setup_roles", stdout=io.StringIO())
        self.acc = self.person("acc", "accountant")
        self.head = self.person("head", "principal")

    def person(self, name, role):
        user = User.objects.create_user(name, password=PW)
        UserBranchAccess.objects.create(user=user, branch=self.a, group=Group.objects.get(name=role))
        return user

    def test_collect_print_reverse_and_reports(self):
        self.client.force_login(self.acc)
        url = f"/fees/account/{self.enr.pk}/"
        self.assertContains(self.client.get(url), "Collect payment")
        data = {"do": "pay", "amount": "10000", "mode": "cash", "key": "abc"}
        first = self.client.post(url, data)
        self.client.post(url, data)  # double submit
        self.assertEqual(Payment.objects.count(), 1)
        self.assertContains(self.client.get(first.url), "10000")
        for page in ["/fees/collection/", "/fees/collection/?csv=1", "/fees/dues/", "/fees/dues/?csv=1",
                     "/fees/setup/"]:
            self.assertEqual(self.client.get(page).status_code, 200, page)
        self.client.post(first.url, {"do": "reverse", "reason": "typo", "approver_username": "head",
                                     "approver_password": PW})
        self.assertEqual(fs.balance(self.enr), 30000)

    def test_only_accountant_collects(self):
        boss = User.objects.create_superuser("boss", password=PW)
        for user in (boss, self.head):
            self.client.force_login(user)
            r = self.client.post(f"/fees/account/{self.enr.pk}/",
                                 {"do": "pay", "amount": "5", "mode": "cash", "key": "z"})
            self.assertEqual(r.status_code, 403)

    def test_fee_setup_charges_class(self):
        self.client.force_login(self.acc)
        head = FeeHead.objects.get(branch=self.a)
        self.client.post("/fees/setup/", {"do": "structure", "academic_year": self.y1.pk,
                                          "school_class": self.cls_a.pk, "fee_head": head.pk, "amount": "500",
                                          "installment_no": 3, "due_date": "2027-01-31"})
        self.assertEqual(fs.balance(self.enr), 30500)

    def test_attendance_and_correction(self):
        self.client.force_login(self.head)
        url = f"/attendance/section/{self.sec_a.pk}/"
        self.client.post(url, {f"s{self.enr.pk}": "absent"})
        row = StudentAttendance.objects.get()
        row.date = timezone.localdate() - dt.timedelta(days=10)
        row.save()
        self.assertEqual(self.client.post(f"{url}?date={row.date}", {f"s{self.enr.pk}": "present"}).status_code, 403)
        for page in ["/attendance/", url, url + "month/"]:
            self.assertEqual(self.client.get(page).status_code, 200, page)
        data = {"new_status": "present", "reason": "was in class", "approver_username": "head",
                "approver_password": PW}
        self.client.post(f"/attendance/correct/{row.pk}/", data)  # cannot approve own change
        self.assertFalse(AttendanceCorrection.objects.exists())
        self.person("head2", "principal")
        data["approver_username"] = "head2"
        self.client.post(f"/attendance/correct/{row.pk}/", data)
        row.refresh_from_db()
        self.assertEqual(row.status, "present")

    def test_lockout_after_five_failures(self):
        for _ in range(5):
            self.assertIsNone(authenticate(username="acc", password="wrong"))
        self.assertIsNone(authenticate(username="acc", password=PW))
