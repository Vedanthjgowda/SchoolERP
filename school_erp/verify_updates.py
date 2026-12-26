"""Verification script - checks for errors in updated code."""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Configure Django before any imports
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
sys.path.insert(0, str(BASE_DIR))

try:
    import django
    django.setup()
except Exception as e:
    print(f"Django setup failed: {e}")
    sys.exit(1)

# Test importing the core modules
print("=== Verifying Updates ===")

ok = 0
fail = 0

try:
    print("\n[OK] Testing core/models.py...")
    from core.models import Branch, AcademicYear, User
    print("[OK]  core/models.py imports OK")
    ok += 1
except Exception as e:
    print(f"[FAIL] core/models.py ERROR: {e}")
    fail += 1

try:
    print("\n[OK] Testing core/audit.py...")
    from core.audit import create_audit_entry
    print("[OK]  core/audit.py imports OK")
    ok += 1
except Exception as e:
    print(f"[FAIL] core/audit.py ERROR: {e}")
    fail += 1

try:
    print("\n[OK] Testing fees/models.py...")
    from fees.models import FeeLedgerEntry, Payment
    print("[OK]  fees/models.py imports OK")
    ok += 1
except Exception as e:
    print(f"[FAIL] fees/models.py ERROR: {e}")
    fail += 1

try:
    print("\n[OK] Testing fees/permission.py...")
    from fees.permission import require_fee_permission
    print("[OK]  fees/permission.py imports OK")
    ok += 1
except Exception as e:
    print(f"[FAIL] fees/permission.py ERROR: {e}")
    fail += 1

try:
    print("\n[OK] Testing Django checks...")
    result = None
    from django.core.management import call_command
    import io
    stdout_capture = io.StringIO()
    result = call_command("check", stdout=stdout_capture, verbosity=0)
    print("[OK]  Django system check passed")
    ok += 1
except Exception as e:
    print(f"[FAIL] Django check ERROR: {e}")
    fail += 1

print("\n=== Verification Complete ===")
print(f"\nResults: {ok} OK, {fail} FAIL")

if fail > 0:
    print("\nTo run the updated application:")
    print("  1. python manage.py migrate")
    print("  2. python manage.py createsuperuser")
    print("  3. python manage.py runserver OR double-click run_server.bat")
    sys.exit(fail)

print("\n[OK] All checks passed!")