"""Bulk student import. All rows are saved, or none are."""
import csv
import datetime as dt
import io

from django.db import transaction
from openpyxl import load_workbook

from .forms import StudentForm

MAX_ROWS = 2000


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _date(value):
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    text = _text(value)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return text  # the form reports it as invalid


def _rows(upload):
    if upload.name.lower().endswith(".xlsx"):
        sheet = load_workbook(upload, read_only=True, data_only=True).active
        yield from sheet.iter_rows(values_only=True)
    else:
        yield from csv.reader(io.StringIO(upload.read().decode("utf-8-sig"), newline=""))


def import_students(upload, branch):
    """Returns (students_created, errors)."""
    try:
        rows = list(_rows(upload))
    except Exception:  # corrupt or wrongly encoded file
        return [], ["Could not read the file. Save it as CSV UTF-8 or .xlsx."]
    if not rows:
        return [], ["The file is empty."]
    headers = [_text(h).lower().rstrip(".").replace(" ", "_") for h in rows[0]]
    missing = {"first_name", "admission_no"} - set(headers)
    if missing:
        return [], [f"Missing column(s): {', '.join(sorted(missing))}."]
    if len(rows) - 1 > MAX_ROWS:
        return [], [f"Import at most {MAX_ROWS} students at a time."]

    created, errors = [], []
    with transaction.atomic():
        for number, row in enumerate(rows[1:], start=2):
            data = dict(zip(headers, row))
            if not any(_text(v) for v in data.values()):
                continue
            gender = _text(data.get("gender")).lower()
            values = {
                "branch": branch.pk,
                "admission_no": _text(data.get("admission_no")),
                "first_name": _text(data.get("first_name")),
                "last_name": _text(data.get("last_name")),
                "gender": {"m": "male", "f": "female"}.get(gender, gender),
                "date_of_birth": _date(data.get("date_of_birth")),
                "address": _text(data.get("address")),
                "status": _text(data.get("status")).lower() or "active",
            }
            form = StudentForm(values, branch_ids=[branch.pk])
            if form.is_valid():
                created.append(form.save())
            else:
                problems = "; ".join(f"{k}: {' '.join(v)}" for k, v in form.errors.items())
                errors.append(f"Row {number}: {problems}")
        if errors:
            transaction.set_rollback(True)
            return [], errors
    return created, []
