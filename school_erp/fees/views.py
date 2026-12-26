import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.access import branch_ids_with_perm, group_branch_ids
from core.audit import log
from students.models import Enrollment

from . import forms as f
from . import services as fs
from .models import FeeHead, FeeRefund, FeeStructure, Payment, StudentFee

VIEW = "fees.view_payment"


def _ids(user, perm):
    ids = branch_ids_with_perm(user, perm)
    if not ids:
        raise PermissionDenied
    return ids


def _run(request, action):
    """Run a money operation; show its refusal as a message instead of crashing."""
    try:
        result = action()
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, " ".join(getattr(exc, "messages", [str(exc) or "Not allowed."])))
        return None
    messages.success(request, "Saved.")
    return result


def _assign_missing(enrollment, user):
    missing = FeeStructure.objects.filter(
        school_class_id=enrollment.section.school_class_id, academic_year_id=enrollment.academic_year_id
    ).exclude(studentfee__enrollment=enrollment)
    for structure in missing:
        fs.assign_fee(enrollment=enrollment, fee_structure=structure, created_by=user)
    return len(missing)


@login_required
def account(request, pk):
    enr = get_object_or_404(Enrollment.objects.filter(branch_id__in=_ids(request.user, VIEW)), pk=pk)
    collect = enr.branch_id in group_branch_ids(request.user, "fees.collect_payment")
    setup = enr.branch_id in branch_ids_with_perm(request.user, "fees.add_studentfee")
    fees = StudentFee.objects.filter(enrollment=enr).select_related("fee_structure__fee_head")
    do = request.POST.get("do")
    data = lambda name: request.POST if do == name else None
    forms = {}
    if collect:
        forms["pay"] = ("Collect payment", f.PaymentForm(data("pay")))
        forms["concession"] = ("Concession (needs approval)", f.ConcessionForm(data("concession")))
        forms["fine"] = ("Late fine", f.FineForm(data("fine"), fees=fees))
    if request.method == "POST":
        if do == "assign" and setup:
            _run(request, lambda: _assign_missing(enr, request.user))
            return redirect("fee_account", pk=pk)
        if do not in forms:
            raise PermissionDenied
        form = forms[do][1]
        if form.is_valid():
            d = form.cleaned_data
            if do == "pay":
                done = _run(request, lambda: fs.record_payment(
                    enrollment=enr, amount=d["amount"], mode=d["mode"], reference=d["reference"],
                    idempotency_key=d["key"], received_by=request.user))
                if done:
                    log(request.user, "create", done, enr.branch_id)
                    return redirect("fee_receipt", pk=done.pk)
            else:
                if do == "concession":
                    done = _run(request, lambda: fs.apply_concession(
                        enrollment=enr, amount=d["amount"], reason=d["reason"],
                        approved_by=d["approver"], created_by=request.user))
                else:
                    done = _run(request, lambda: fs.add_late_fine(
                        student_fee=d["installment"], amount=d["amount"], reason=d["reason"],
                        created_by=request.user))
                if done:
                    log(request.user, do, done, enr.branch_id)
                    return redirect("fee_account", pk=pk)
    payments = enr.payments.order_by("-id")
    ledger = enr.ledger.order_by("id")
    return render(request, "page.html", {
        "title": f"Fees: {enr.student}", "summary": f"Balance due: ₹{fs.balance(enr)}",
        "assign": setup,
        "forms": [(name, title, form) for name, (title, form) in forms.items()],
        "tables": [
            ("Receipts", ["Receipt", "Date", "Amount", "Status"],
             [([p.receipt_no, p.payment_date, p.amount, p.status], reverse("fee_receipt", args=[p.pk]))
              for p in payments]),
            ("Ledger", ["Date", "Type", "Amount", "Reason"],
             [([timezone.localtime(e.created_at).date(), e.get_entry_type_display(), e.amount, e.reason], None)
              for e in ledger]),
        ]})


@login_required
def receipt(request, pk):
    pay = get_object_or_404(Payment.objects.filter(branch_id__in=_ids(request.user, VIEW)), pk=pk)
    do = request.POST.get("do")
    forms = []
    if pay.status == "posted" and pay.branch_id in group_branch_ids(request.user, "fees.collect_payment"):
        forms = [("reverse", "Reverse (needs approval)", f.ReverseForm(request.POST if do == "reverse" else None)),
                 ("refund", "Refund (needs approval)", f.RefundForm(request.POST if do == "refund" else None))]
    if request.method == "POST":
        form = {name: form for name, _, form in forms}.get(do)
        if form is None:
            raise PermissionDenied
        if form.is_valid():
            d = form.cleaned_data
            if do == "reverse":
                done = _run(request, lambda: fs.reverse_payment(
                    payment=pay, reason=d["reason"], approved_by=d["approver"], created_by=request.user))
            else:
                done = _run(request, lambda: fs.refund_payment(
                    payment=pay, amount=d["amount"], mode=d["mode"], reason=d["reason"],
                    requested_by=request.user, approved_by=d["approver"]))
            if done:
                log(request.user, do, done, pay.branch_id)
                return redirect("fee_receipt", pk=pk)
    enr = pay.enrollment
    rows = [("Receipt no", pay.receipt_no), ("Date", pay.payment_date), ("Branch", pay.branch),
            ("Student", f"{enr.student} ({enr.student.admission_no})"), ("Class", enr.section),
            ("Amount", f"₹{pay.amount}"), ("Mode", pay.get_mode_display()), ("Reference", pay.reference or "-"),
            ("Received by", pay.received_by), ("Status", pay.status),
            ("Refunded", pay.refunds.aggregate(t=Sum("amount"))["t"] or 0)]
    return render(request, "page.html", {
        "title": "Fee receipt", "printable": True, "forms": forms,
        "back": reverse("fee_account", args=[enr.pk]),
        "tables": [("", ["Item", "Detail"], [([k, v], None) for k, v in rows])]})


def _csv(name, head, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    writer = csv.writer(response)
    writer.writerow(head)
    for row in rows:  # stop spreadsheet formulas hiding in names
        writer.writerow([f"'{v}" if str(v)[:1] in ("=", "+", "@") else v for v in row])
    return response


@login_required
def collection_report(request):
    ids = _ids(request.user, VIEW)
    try:
        day = parse_date(request.GET.get("date", "")) or timezone.localdate()
    except ValueError:
        day = timezone.localdate()
    pays = (Payment.objects.filter(branch_id__in=ids, payment_date=day, status="posted")
            .select_related("branch", "enrollment__student").order_by("id"))
    head = ["Receipt", "Branch", "Student", "Mode", "Amount"]
    rows = [[p.receipt_no, p.branch.code, str(p.enrollment.student), p.mode, p.amount] for p in pays]
    if "csv" in request.GET:
        return _csv(f"collection-{day}", head, rows)
    totals = pays.order_by().values_list("branch__code", "mode").annotate(Sum("amount"))
    refunds = FeeRefund.objects.filter(payment__branch_id__in=ids, refunded_on=day)
    return render(request, "page.html", {
        "title": f"Collection on {day}", "date": day, "csv": f"?date={day}&csv=1",
        "summary": f"Collected ₹{sum(p.amount for p in pays)}, refunded ₹{sum(r.amount for r in refunds)}",
        "tables": [("By branch and mode", ["Branch", "Mode", "Total"], [(list(t), None) for t in totals]),
                   ("Receipts", head, [(r, None) for r in rows])]})


@login_required
def dues(request):
    enrollments = (Enrollment.objects.filter(branch_id__in=_ids(request.user, VIEW))
                   .annotate(due=Sum("ledger__amount")).filter(due__gt=0)
                   .select_related("student", "branch", "section__school_class").order_by("-due"))
    head = ["Admission no", "Student", "Branch", "Class", "Due"]
    rows = [([e.student.admission_no, str(e.student), e.branch.code, str(e.section), e.due], e) for e in enrollments]
    if "csv" in request.GET:
        return _csv("dues", head, [r for r, _ in rows])
    return render(request, "page.html", {
        "title": "Outstanding fees", "csv": "?csv=1",
        "tables": [("", head, [(r, reverse("fee_account", args=[e.pk])) for r, e in rows])]})


@login_required
def setup(request):
    ids = _ids(request.user, "fees.add_feestructure")
    do = request.POST.get("do")
    forms = [("head", "New fee head", f.HeadForm(request.POST if do == "head" else None, branch_ids=ids)),
             ("structure", "New class fee", f.StructureForm(request.POST if do == "structure" else None,
                                                            branch_ids=ids))]
    for name, _, form in forms:
        if do == name and form.is_valid():
            obj = form.save()
            count = 0
            if name == "structure":  # charge everyone already in that class
                for enr in Enrollment.objects.filter(status="enrolled", academic_year=obj.academic_year,
                                                     section__school_class=obj.school_class):
                    count += _assign_missing(enr, request.user)
            log(request.user, "create", obj)
            messages.success(request, f"Saved. {count} charges added.")
            return redirect("fee_setup")
    structures = FeeStructure.objects.filter(school_class__branch_id__in=ids).select_related(
        "school_class__branch", "fee_head", "academic_year")
    return render(request, "page.html", {
        "title": "Fee setup", "forms": forms,
        "tables": [("Class fees", ["Year", "Branch", "Class", "Head", "Installment", "Amount", "Due"],
                    [([s.academic_year.name, s.school_class.branch.code, s.school_class.name, s.fee_head.name,
                       s.installment_no, s.amount, s.due_date], None) for s in structures])]})
