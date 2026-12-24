# School ERP: Phase 1 models

Django project with the Phase 1 apps from the design doc: `core`, `students`, `fees`, `attendance`.

## Run
```
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver      # admin at /admin/
python manage.py test           # 18 tests, including the fee cases from section 8.1
```
SQLite is used by default. For PostgreSQL set `DB_ENGINE=postgres`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`.

## Rules baked into the code
- `fees/services.py` is the only place money moves. Views must call it and never write ledger rows directly.
- `FeeLedgerEntry` is append-only (model and queryset block update and delete). Balance = sum of entries.
- Reversals, refunds, concessions, adjustments and carry-forwards need a reason and an approver who holds
  `fees.approve_fee_changes` and is not the person who entered the change.
- Branch-owned models use `BranchScopedQuerySet.for_user(user)`. Use `get_for_user_or_deny` for single records.
  Denied attempts are written to `AuditLog`.

## Not done yet
- Views, forms and screens (Django admin only).
- A PostgreSQL trigger that blocks ledger UPDATE/DELETE at database level.
- A threaded receipt-number test on PostgreSQL (SQLite cannot test concurrent writers).
- Permission checks for `fees.collect_payment` (to be applied in views).
- Audit log writes for ordinary changes (only denied access is logged so far).
- Marks, timetable, communication, and the later modules.
