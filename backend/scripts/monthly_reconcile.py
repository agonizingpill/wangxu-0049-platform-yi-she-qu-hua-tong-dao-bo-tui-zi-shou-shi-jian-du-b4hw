"""Compatibility wrapper for ``python -m scripts.reconcile_monthly``."""
from scripts.reconcile_monthly import main

if __name__ == "__main__":
    raise SystemExit(main())
