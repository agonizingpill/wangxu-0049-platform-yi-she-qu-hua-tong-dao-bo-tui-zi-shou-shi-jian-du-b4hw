"""Run the monthly socket reconciliation from the command line.

Examples (run from the ``backend`` directory or inside the API container):

    python -m scripts.reconcile_monthly 2026-12
    python -m scripts.reconcile_monthly            # current UTC month
    python -m scripts.reconcile_monthly 2026-12 --read

The report is printed as JSON on stdout; timing and the verdict line go to
stderr so the JSON can be piped directly.  Re-running the same month reuses
the ledgered account and never double-counts a signed swap.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any

from core.bootstrap import migrate
from core.db import transaction
from domain.reconciliation import (
    DELAY_TOLERANCE_MS,
    GAIN_TOLERANCE_DB,
    MIN_SAMPLES,
    read_monthly_report,
    reconcile_monthly,
)


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Monthly per-socket mic-swap reconciliation")
    parser.add_argument("month", nargs="?", default=None,
                        help="account month YYYY-MM (default: current UTC month)")
    parser.add_argument("--min-samples", type=int, default=MIN_SAMPLES,
                        help=f"sockets with fewer samples are marked 待补 (default {MIN_SAMPLES})")
    parser.add_argument("--gain-tolerance-db", type=float, default=GAIN_TOLERANCE_DB,
                        help="gain deviation acceptance line in dB (default 0.5)")
    parser.add_argument("--delay-tolerance-ms", type=float, default=DELAY_TOLERANCE_MS,
                        help="latency difference acceptance line in ms (default 10)")
    parser.add_argument("--read", action="store_true",
                        help="read the ledgered report only; do not create/rerun the account")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    month = args.month or datetime.now(timezone.utc).strftime("%Y-%m")

    migrate()
    started = time.perf_counter()
    with transaction() as conn:
        if args.read:
            report = read_monthly_report(
                conn, month, min_samples=args.min_samples,
                gain_tolerance_db=args.gain_tolerance_db,
                delay_tolerance_ms=args.delay_tolerance_ms,
            )
        else:
            report = reconcile_monthly(
                conn, month, min_samples=args.min_samples,
                gain_tolerance_db=args.gain_tolerance_db,
                delay_tolerance_ms=args.delay_tolerance_ms,
                actor=None,
            )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    report["elapsed_ms"] = elapsed_ms

    print(json.dumps(report, ensure_ascii=False, indent=2, default=_json_default))
    summary = report["summary"]
    print(
        f"[reconcile] {month}: {summary['handover_count']} signed swaps across "
        f"{summary['socket_count']} sockets in {elapsed_ms:.1f} ms; "
        f"compliant={summary['compliant_sockets']} breach={summary['breach_sockets']} "
        f"pending={summary['pending_sockets']}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
