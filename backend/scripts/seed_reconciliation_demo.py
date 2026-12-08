"""Seed a one-month, 120-swap reconciliation demo matching the CH-02 story.

Run after ``scripts.seed_demo`` (or let the API image's seed run first)::

    python -m scripts.seed_reconciliation_demo [YYYY-MM]

The fixture month contains exactly 120 newly signed swaps:

* CH-01 (60 swaps): restore readings stay within +-0.45 dB / +-9 ms -> 达标;
* CH-02 (57 swaps): the restored gain sits systematically +0.9..+1.4 dB above
  the suggestion (same gesture as CH-01) -> 超差, the "复声总比建议高" fault;
* CH-03 (3 swaps): only three samples -> marked 待补 with no aggregate verdict.

All fixture codes carry the month prefix and the script reset its own fixture
scope before inserting, so it is safe to rerun; the monthly ledger is rebuilt
by ``scripts.reconcile_monthly`` (or the POST endpoint).
"""
from __future__ import annotations

import calendar
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from random import Random

from psycopg.types.json import Jsonb

from core.bootstrap import migrate
from core.db import transaction
from scripts.seed_demo import demo
from domain.reconciliation import reconcile_monthly

TOTAL_SWAPS = 120
PLAN = (("CH-01", "SOCKET-Q1", 60, (2.2, 5.2), (120.0, 300.0)),
        ("CH-02", "SOCKET-Q2", 57, (0.7, 1.7), (80.0, 180.0)),
        ("CH-03", "SOCKET-Q3", 3, (3.0, 7.0), (100.0, 350.0)))


def _digest(code: str) -> str:
    return hashlib.sha256(f"wangxu-recon-demo:{code}".encode()).hexdigest()


def _month_bounds(month: str) -> tuple[datetime, int]:
    year, mon = (int(part) for part in month.split("-"))
    first = datetime(year, mon, 1, tzinfo=timezone.utc)
    return first, calendar.monthrange(year, mon)[1]


def _steps(*, artifact_tag: str, out_performer: str, in_performer: str,
           suggested_gain: float, suggested_delay: float,
           gain_delta: float, delay_delta: float) -> list[dict]:
    restored_gain = round(suggested_gain + gain_delta, 3)
    restored_delay = round(suggested_delay + delay_delta, 2)
    return [
        {"phase": "mute", "source_ref": out_performer,
         "measured_db": -60.0, "measured_delay_ms": 5.0,
         "artifact_ref": f"ART-{artifact_tag}-MUTE", "recorded_by": "operator"},
        {"phase": "patch", "source_ref": in_performer,
         "measured_db": -55.0, "measured_delay_ms": 6.0,
         "artifact_ref": f"ART-{artifact_tag}-PATCH", "recorded_by": "operator"},
        {"phase": "restore", "source_ref": in_performer,
         "measured_db": restored_gain, "measured_delay_ms": restored_delay,
         "artifact_ref": f"ART-{artifact_tag}-RESTORE", "recorded_by": "operator"},
    ]


def seed_month(conn, month: str) -> int:
    compact = month.replace("-", "")
    prefix = f"R{compact}-"
    start, days = _month_bounds(month)
    rng = Random(20261208 + int(compact))

    # Reset only this demo's fixture scope (ledger items reference handovers).
    conn.execute("DELETE FROM reconciliation_items WHERE run_period=%s", (month,))
    conn.execute("DELETE FROM reconciliation_runs WHERE period_key=%s", (month,))
    conn.execute("DELETE FROM ready_handovers WHERE handover_code LIKE %s", (prefix + "%",))
    conn.execute("DELETE FROM handovers WHERE code LIKE %s", (prefix + "%",))
    conn.execute("DELETE FROM gesture_fits WHERE allocation_code LIKE %s", (prefix + "%",))
    conn.execute("DELETE FROM input_allocations WHERE code LIKE %s", (prefix + "%",))

    conn.execute(
        "INSERT INTO mixer_inputs (broadcast_code, code, socket_ref, max_gain_db, max_delay_ms) "
        "VALUES ('QUAY-LIVE','CH-03','SOCKET-Q3',8,400) ON CONFLICT DO NOTHING"
    )

    index = 0
    for socket_code, socket_ref, count, gain_range, delay_range in PLAN:
        for j in range(count):
            index += 1
            tag = f"{index:03d}"
            ho_code = f"{prefix}{tag}-HO"
            out_code = f"{prefix}{tag}-OUT"
            in_code = f"{prefix}{tag}-IN"
            day = 1 + (index % days)
            signed_at = start.replace(day=day, hour=8 + (index % 12),
                                     minute=(index * 7) % 60, second=0, microsecond=0)
            out_start = signed_at - timedelta(minutes=10)
            in_end = signed_at + timedelta(minutes=10)

            suggested_gain = round(rng.uniform(*gain_range), 3)
            suggested_delay = round(rng.uniform(*delay_range), 2)
            if socket_code == "CH-02":
                # 系统性偏高：同一手势在 CH-02 的复声始终比建议高 0.9~1.4 dB。
                gain_delta = round(0.9 + rng.random() * 0.5, 3)
                delay_delta = round(rng.uniform(-8.0, 8.0), 2)
            elif socket_code == "CH-01":
                gain_delta = round(rng.uniform(-0.42, 0.42), 3)
                delay_delta = round(rng.uniform(-9.0, 9.0), 2)
            else:
                gain_delta = round(rng.uniform(-1.2, 1.2), 3)
                delay_delta = round(rng.uniform(-20.0, 20.0), 2)

            conn.execute(
                "INSERT INTO input_allocations "
                "(code, broadcast_code, channel_code, performer_ref, starts_at, ends_at) "
                "VALUES (%s,'QUAY-LIVE',%s,%s,%s,%s)",
                (out_code, socket_code, f"PERF-{prefix}{tag}-OUT", out_start, signed_at),
            )
            conn.execute(
                "INSERT INTO input_allocations "
                "(code, broadcast_code, channel_code, performer_ref, starts_at, ends_at) "
                "VALUES (%s,'QUAY-LIVE',%s,%s,%s,%s)",
                (in_code, socket_code, f"PERF-{prefix}{tag}-IN", signed_at, in_end),
            )
            fit = conn.execute(
                "INSERT INTO gesture_fits "
                "(allocation_code, requested, suggested_gain_db, suggested_delay_ms, "
                " training_digest, metrics) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (in_code,
                 Jsonb({"travel": round(rng.uniform(0.05, 0.95), 3),
                        "gesture_ms": rng.randint(150, 1400), "holds": rng.randrange(0, 5),
                        "approach": round(rng.uniform(-1, 1), 3)}),
                 suggested_gain, suggested_delay, _digest(in_code),
                 Jsonb({"rows": 48, "rmse": [0.21, 4.6], "coefficients": []})),
            ).fetchone()
            fit_id = int(fit["id"])
            conn.execute(
                "INSERT INTO handovers (code, from_code, to_code, fit_id, planned_by) "
                "VALUES (%s,%s,%s,%s,'admin')",
                (ho_code, out_code, in_code, fit_id),
            )
            steps = _steps(
                artifact_tag=f"{compact}-{tag}",
                out_performer=f"PERF-{prefix}{tag}-OUT",
                in_performer=f"PERF-{prefix}{tag}-IN",
                suggested_gain=suggested_gain, suggested_delay=suggested_delay,
                gain_delta=gain_delta, delay_delta=delay_delta,
            )
            conn.execute(
                "INSERT INTO ready_handovers "
                "(handover_code, certificate_ref, tested_steps, signed_by, signed_at) "
                "VALUES (%s,%s,%s,'admin',%s)",
                (ho_code, f"CERT-{compact}-{tag}", Jsonb(steps), signed_at),
            )
    return index


def main(argv: list[str] | None = None) -> int:
    month = (argv[0] if argv else None) or datetime.now(timezone.utc).strftime("%Y-%m")
    if not __import__("re").fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        print(f"invalid month: {month}", file=sys.stderr)
        return 2
    migrate()
    demo()
    with transaction() as conn:
        count = seed_month(conn, month)
        report = reconcile_monthly(conn, month, actor="admin")
    print(json.dumps({
        "month": month, "seeded_swaps": count,
        "summary": report["summary"],
        "sockets": [
            {"socket": s["socket_code"], "status": s["status"],
             "status_label": s["status_label"], "samples": s["sample_count"],
             "gain_bias_db": s["gain_bias_db"], "gain_max_abs_db": s["gain_max_abs_db"],
             "delay_max_abs_ms": s["delay_max_abs_ms"]}
            for s in report["sockets"]
        ],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
