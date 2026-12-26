# School ERP: Phase 1 models

Django project with the Phase 1 apps from the design doc: `core`, `students`, `fees`, `attendance`.

## Run
```
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver      # app at /, admin at /admin/
python manage.py test           # includes the fee cases from section 8.1
```
SQLite is used by default. For PostgreSQL set `DB_ENGINE=postgres`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`.

## Rules baked into the code
- `fees/services.py` is the only place money moves. Views must call it and never write ledger rows directly.
- `FeeLedgerEntry` is append-only (model and queryset block update and delete). Balance = sum of entries.
- Reversals, refunds, concessions, adjustments and carry-forwards need a reason and an approver who holds
  `fees.approve_fee_changes` and is not the person who entered the change.
- Branch-owned models use `BranchScopedQuerySet.for_user(user)`. Use `get_for_user_or_deny` for single records.
  Denied attempts are written to `AuditLog`.

## Roles
Run `python manage.py setup_roles` (re-running resets these four groups): principal, accountant, office, teacher.
Give each user a role per branch. Only the accountant role collects money and only branch roles mark attendance.
Teachers see attendance only for sections where they are set as class teacher (set in /admin/).
5 wrong passwords lock a username for 15 minutes.

## Production
Set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

## Not done yet
- Promotion, transfer certificates, ID cards, leave-request screens, document upload outside admin.
- Daily cash closing, automatic late-fine rules, PDF receipts (receipts print from the browser).
- Parent alerts (needs an SMS/WhatsApp provider).
- Principals managing their own branch's users. Teachers can still view all student records in their branch.
- PostgreSQL, a database-level ledger trigger, threaded receipt test, backups.
- Phases 2-4 of the design document.
