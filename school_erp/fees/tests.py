"""Fee ledger tests, one per case in section 8.1 of the design doc.

Run with: python manage.py test
Note: SQLite cannot run true concurrent writers. Case 9 checks sequential, unique numbering;
run a threaded version against PostgreSQL before go-live."""
import datetime as dt
from decimal import Decimal as D

from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from core.access import get_for_user_or_deny
from core.models import AcademicYear, AuditLog, Branch, User, UserBranchAccess
from fees import services as fs
from fees.models import FeeHead, FeeLedgerEntry, FeeStructure, Payment, StudentFee
from students.models import Enrollment, SchoolClass, Section, Student
from students.services import transfer_student

CASH = Payment.Mode.CASH


def make_user(name, perms=(), **kw):
    user = User.objects.create_user(name, password="x", **kw)
    for codename in perms:
        user.user_permissions.add(Permission.objects.get(codename=codename))
    return User.objects.get(pk=user.pk)  # fresh copy, so the permission cache is empty


class FeeBase(TestCase):
    def setUp(self):
        self.a = Branch.objects.create(name="Branch A", code="A")
        self.b = Branch.objects.create(name="Branch B", code="B")
        self.y1 = AcademicYear.objects.create(name="2026-27", start_date=dt.date(2026, 6, 1),
                                              end_date=dt.date(2027, 3, 31), is_current=True)
        self.accountant = make_user("accountant", ["collect_payment"])
        self.principal = make_user("principal", ["approve_fee_changes"])
        role = Group.objects.create(name="approvers")
        for branch in (self.a, self.b):
            UserBranchAccess.objects.create(user=self.principal, branch=branch, group=role)
        self.cls_a = SchoolClass.objects.create(branch=self.a, name="Class 5")
        self.sec_a = Section.objects.create(school_class=self.cls_a, name="A")
        self.cls_b = SchoolClass.objects.create(branch=self.b, name="Class 5")
        self.sec_b = Section.objects.create(school_class=self.cls_b, name="A")
        head = FeeHead.objects.create(branch=self.a, name="Tuition")
        self.s1 = FeeStructure.objects.create(academic_year=self.y1, school_class=self.cls_a, fee_head=head,
                                              amount=D("15000"), installment_no=1, due_date=dt.date(2026, 6, 30))
        self.s2 = FeeStructure.objects.create(academic_year=self.y1, school_class=self.cls_a, fee_head=head,
                                              amount=D("15000"), installment_no=2, due_date=dt.date(2026, 10, 31))
        self.student = Student.objects.create(branch=self.a, admission_no="1001", first_name="Asha")
        self.enr = self.enroll(self.student, self.y1, self.a, self.sec_a)
        self.f1 = fs.assign_fee(enrollment=self.enr, fee_structure=self.s1, created_by=self.accountant)
        self.f2 = fs.assign_fee(enrollment=self.enr, fee_structure=self.s2, created_by=self.accountant)

    def enroll(self, student, year, branch, section):
        return Enrollment.objects.create(student=student, academic_year=year, branch=branch,
                                         section=section, start_date=dt.date(2026, 6, 1))

    def pay(self, amount, key, **kw):
        return fs.record_payment(enrollment=self.enr, amount=amount, mode=CASH, idempotency_key=key,
                                 received_by=self.accountant, **kw)


class PaymentTests(FeeBase):
    def test_01_partial_payment(self):
        self.assertEqual(fs.balance(self.enr), D("30000"))
        p = self.pay("10000", "k1")
        self.assertEqual(fs.balance(self.enr), D("20000"))
        self.assertTrue(p.receipt_no)
        self.assertEqual(p.allocations.count(), 1)
        self.assertEqual(p.allocations.get().student_fee, self.f1)

    def test_02_split_across_installments(self):
        p = self.pay("20000", "k1")
        amounts = sorted(a.amount for a in p.allocations.all())
        self.assertEqual(amounts, [D("5000"), D("15000")])
        self.assertEqual(fs.fee_outstanding(self.f1), D("0"))
        self.assertEqual(fs.fee_outstanding(self.f2), D("10000"))
        self.assertEqual(fs.balance(self.enr), D("10000"))

    def test_03_overpayment_becomes_advance(self):
        self.pay("32000", "k1")
        self.assertEqual(fs.balance(self.enr), D("-2000"))
        advance = FeeLedgerEntry.objects.get(enrollment=self.enr, student_fee__isnull=True,
                                             entry_type="payment")
        self.assertEqual(advance.amount, D("-2000"))

    def test_09_receipt_numbers_are_unique_and_sequential(self):
        numbers = [self.pay("1000", f"k{i}").receipt_no for i in range(5)]
        self.assertEqual(numbers, [f"A/2026-27/{i:05d}" for i in range(1, 6)])

    def test_10_same_submit_twice_creates_one_receipt(self):
        first = self.pay("5000", "same")
        second = self.pay("5000", "same")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(fs.balance(self.enr), D("25000"))
        with self.assertRaises(ValidationError):
            self.pay("6000", "same")

    def test_11_allocations_above_payment_refused(self):
        with self.assertRaises(ValidationError):
            self.pay("1000", "k1", allocations=[(self.f1, D("800")), (self.f2, D("800"))])
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(FeeLedgerEntry.objects.filter(entry_type="payment").count(), 0)


class CorrectionTests(FeeBase):
    def test_04_reversal(self):
        p = self.pay("10000", "k1")
        with self.assertRaises(ValidationError):  # no approver
            fs.reverse_payment(payment=p, reason="wrong amount", approved_by=None, created_by=self.accountant)
        fs.reverse_payment(payment=p, reason="wrong amount", approved_by=self.principal,
                           created_by=self.accountant)
        p.refresh_from_db()
        self.assertEqual(p.status, Payment.Status.REVERSED)
        self.assertEqual(fs.balance(self.enr), D("30000"))
        self.assertEqual(fs.collected(self.enr), D("0"))
        self.assertEqual(FeeLedgerEntry.objects.filter(entry_type="payment").count(), 1)  # original kept
        with self.assertRaises(ValidationError):  # cannot reverse twice
            fs.reverse_payment(payment=p, reason="again", approved_by=self.principal,
                               created_by=self.accountant)

    def test_05_partial_refund(self):
        p = self.pay("10000", "k1")
        fs.refund_payment(payment=p, amount="2000", mode=CASH, reason="excess collected",
                          requested_by=self.accountant, approved_by=self.principal)
        p.refresh_from_db()
        self.assertEqual(p.amount, D("10000"))  # original payment untouched
        self.assertEqual(fs.collected(self.enr), D("8000"))
        with self.assertRaises(ValidationError):
            fs.refund_payment(payment=p, amount="9000", mode=CASH, reason="too much",
                              requested_by=self.accountant, approved_by=self.principal)

    def test_06_concession_with_approver(self):
        e = fs.apply_concession(enrollment=self.enr, amount="3000", reason="sibling discount",
                                approved_by=self.principal, created_by=self.accountant)
        self.assertEqual(fs.balance(self.enr), D("27000"))
        self.assertEqual(e.approved_by, self.principal)
        self.assertEqual(e.reason, "sibling discount")

    def test_07_concession_needs_a_real_approver(self):
        with self.assertRaises(ValidationError):  # no approver
            fs.apply_concession(enrollment=self.enr, amount="3000", reason="x",
                                approved_by=None, created_by=self.accountant)
        with self.assertRaises(PermissionDenied):  # approver without the permission
            other = make_user("clerk")
            fs.apply_concession(enrollment=self.enr, amount="3000", reason="x",
                                approved_by=other, created_by=self.accountant)
        with self.assertRaises(ValidationError):  # approving your own entry
            fs.apply_concession(enrollment=self.enr, amount="3000", reason="x",
                                approved_by=self.principal, created_by=self.principal)
        self.assertEqual(fs.balance(self.enr), D("30000"))

    def test_08_structure_change_does_not_touch_existing_fees(self):
        self.s1.amount = D("20000")
        self.s1.save()
        self.f1.refresh_from_db()
        self.assertEqual(self.f1.amount, D("15000"))
        self.assertEqual(fs.balance(self.enr), D("30000"))
        newcomer = Student.objects.create(branch=self.a, admission_no="1002", first_name="Ravi")
        enr2 = self.enroll(newcomer, self.y1, self.a, self.sec_a)
        sf = fs.assign_fee(enrollment=enr2, fee_structure=self.s1, created_by=self.accountant)
        self.assertEqual(sf.amount, D("20000"))

    def test_12_late_fine_is_a_separate_entry(self):
        fs.add_late_fine(student_fee=self.f1, amount="500", reason="Paid after 30 June",
                         created_by=self.accountant)
        self.f1.refresh_from_db()
        self.assertEqual(self.f1.amount, D("15000"))
        self.assertEqual(fs.balance(self.enr), D("30500"))
        self.assertEqual(FeeLedgerEntry.objects.filter(entry_type="late_fine").count(), 1)

    def test_16_ledger_is_immutable(self):
        entry = FeeLedgerEntry.objects.first()
        entry.amount = D("1")
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()
        with self.assertRaises(ValidationError):
            FeeLedgerEntry.objects.all().update(amount=0)
        with self.assertRaises(ValidationError):
            FeeLedgerEntry.objects.all().delete()
        with self.assertRaises(ValidationError):
            self.pay("1000", "k1").delete()


class TransferPromotionTests(FeeBase):
    def test_13_mid_year_transfer(self):
        self.pay("10000", "k1")
        transfer_student(from_enrollment=self.enr, to_section=self.sec_b, transfer_date=dt.date(2026, 9, 1),
                         approved_by=self.principal, created_by=self.accountant, reason="Family moved")
        self.enr.refresh_from_db()
        self.assertEqual(self.enr.status, Enrollment.Status.TRANSFERRED_OUT)
        self.assertEqual(self.enr.end_date, dt.date(2026, 9, 1))
        new = Enrollment.objects.get(student=self.student, branch=self.b)
        self.assertEqual(fs.balance(self.enr), D("0"))
        self.assertEqual(fs.balance(new), D("20000"))
        self.assertEqual(self.enr.ledger.filter(entry_type="payment").count(), 1)  # history kept
        self.assertEqual(self.student.transfers.count(), 1)

    def test_14_promotion_with_unpaid_dues(self):
        self.pay("10000", "k1")
        y2 = AcademicYear.objects.create(name="2027-28", start_date=dt.date(2027, 6, 1),
                                         end_date=dt.date(2028, 3, 31))
        cls6 = SchoolClass.objects.create(branch=self.a, name="Class 6")
        sec6 = Section.objects.create(school_class=cls6, name="A")
        head = FeeHead.objects.get(branch=self.a)
        st = FeeStructure.objects.create(academic_year=y2, school_class=cls6, fee_head=head,
                                         amount=D("16000"), installment_no=1, due_date=dt.date(2027, 6, 30))
        new = self.enroll(self.student, y2, self.a, sec6)
        fs.assign_fee(enrollment=new, fee_structure=st, created_by=self.accountant)
        fs.carry_forward(from_enrollment=self.enr, to_enrollment=new, created_by=self.accountant,
                         approved_by=self.principal, reason="Promotion to Class 6")
        self.assertEqual(fs.balance(self.enr), D("0"))
        self.assertEqual(fs.balance(new), D("36000"))  # 16,000 new + 20,000 carried forward


class BranchIsolationTests(FeeBase):
    def test_15_branch_access(self):
        group = Group.objects.create(name="accountant")
        UserBranchAccess.objects.create(user=self.accountant, branch=self.a, group=group)
        other_student = Student.objects.create(branch=self.b, admission_no="2001", first_name="Meera")
        enr_b = self.enroll(other_student, self.y1, self.b, self.sec_b)

        visible = Enrollment.objects.for_user(self.accountant)
        self.assertIn(self.enr, visible)
        self.assertNotIn(enr_b, visible)

        self.assertEqual(get_for_user_or_deny(Enrollment, self.accountant, self.enr.pk), self.enr)
        with self.assertRaises(PermissionDenied):
            get_for_user_or_deny(Enrollment, self.accountant, enr_b.pk)
        log = AuditLog.objects.get(action="denied")
        self.assertEqual((log.user, log.branch), (self.accountant, self.b))

        manager = make_user("owner", has_all_branches=True)
        self.assertEqual(Enrollment.objects.for_user(manager).count(), 2)

    def test_temporary_access_expires(self):
        group = Group.objects.create(name="accountant")
        UserBranchAccess.objects.create(user=self.accountant, branch=self.a, group=group,
                                        valid_to=dt.date(2020, 1, 1))
        self.assertEqual(Enrollment.objects.for_user(self.accountant).count(), 0)
