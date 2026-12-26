from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

VIEW = "view_student view_payment view_feeledgerentry"
OFFICE = "view_student add_student change_student add_enrollment add_studentguardian add_studenttransfer view_payment"
ROLES = {
    "principal": OFFICE + " view_feeledgerentry approve_fee_changes add_feehead add_feestructure add_studentfee"
                          " add_studentattendance change_attendancecorrection",
    "accountant": VIEW + " collect_payment add_feehead add_feestructure add_studentfee",
    "office": OFFICE,
    "teacher": "view_student add_studentattendance",
}


class Command(BaseCommand):
    help = "Create or reset the standard role groups."

    def handle(self, *args, **options):
        for name, codes in ROLES.items():
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set(Permission.objects.filter(
                codename__in=codes.split(), content_type__app_label__in=["students", "fees", "attendance"]))
            self.stdout.write(f"{name}: {group.permissions.count()} permissions")
