"""Monthly socket-by-socket reconciliation of signed microphone swaps.

The monthly account is built only from signed receipts (``ready_handovers``):

* the swap suggestion is the stored ``gesture_fits`` row attached to the
  handover (the value that was signed off, never recomputed from the current
  expert history -- late expert readings only affect brand-new fits);
* the field "复声" reading is the frozen ``restore`` step inside the receipt's
  ``tested_steps`` snapshot, falling back to ``handover_observations``.

Deviations are signed as ``measured - suggested``, so a positive gain bias is
the CH-02 symptom ("复声总比建议高").  The acceptance lines are 0.5 dB for
gain and 10 ms for latency.  A socket with fewer than ``min_samples`` signed
swaps is marked ``pending_supplement`` (``待补``) and its aggregate figures
are withheld rather than presenting unreliable numbers.

Runs are ledgered per ``YYYY-MM`` period.  Re-running the same period reuses
the stored run and its line items (unique on ``(run_period, handover_code)``),
so one swap is counted at most once per account.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable

from core.errors import DomainError

#: 当月新签换麦的验收线：增益偏差 <= 0.5 dB、时延差 <= 10 ms。
GAIN_TOLERANCE_DB = 0.5
DELAY_TOLERANCE_MS = 10.0

#: 插口当月样本少于该数时标“待补”，不硬给聚合数。
MIN_SAMPLES = 5

STATUS_COMPLIANT = "compliant"
STATUS_BREACH = "breach"
STATUS_PENDING = "pending_supplement"
STATUS_LABELS = {
    STATUS_COMPLIANT: "达标",
    STATUS_BREACH: "超差",
    STATUS_PENDING: "待补",
}

ITEM_WITHIN = "within"
ITEM_BREACH = "breach"

MONTH_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_EPS = 1e-9

ENTRY_SQL = """
SELECT rh.handover_code,
       rh.signed_at,
       rh.tested_steps,
       h.fit_id,
       h.to_code,
       gf.suggested_gain_db,
       gf.suggested_delay_ms,
       a.broadcast_code,
       a.channel_code AS socket_code,
       mi.socket_ref,
       ho.measured_db AS obs_measured_gain_db,
       ho.measured_delay_ms AS obs_measured_delay_ms
  FROM ready_handovers rh
  JOIN handovers h ON h.code = rh.handover_code
  JOIN gesture_fits gf
       ON gf.allocation_code = h.to_code AND gf.id = h.fit_id
  JOIN input_allocations a ON a.code = h.to_code
  JOIN mixer_inputs mi
       ON mi.broadcast_code = a.broadcast_code AND mi.code = a.channel_code
  LEFT JOIN handover_observations ho
       ON ho.handover_code = rh.handover_code AND ho.phase = 'restore'
 WHERE rh.signed_at >= %s AND rh.signed_at < %s
 ORDER BY rh.signed_at, rh.handover_code
"""

ITEM_COLUMNS = (
    "handover_code", "broadcast_code", "socket_code", "socket_ref",
    "signed_at", "fit_id", "suggested_gain_db", "suggested_delay_ms",
    "measured_gain_db", "measured_delay_ms", "gain_deviation_db",
    "delay_deviation_ms", "gain_within", "delay_within", "verdict",
)


def current_month_key(now: datetime | None = None) -> str:
    """Current UTC month as ``YYYY-MM`` (the backend clock is UTC)."""
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


def parse_period(month: str | None) -> tuple[str, datetime, datetime]:
    """Validate ``YYYY-MM`` and return ``(key, inclusive start, exclusive end)``."""
    key = month or current_month_key()
    match = MONTH_PATTERN.fullmatch(key) if isinstance(key, str) else None
    if match is None:
        raise DomainError(422, "month must be formatted as YYYY-MM")
    year, month_no = int(match.group(1)), int(match.group(2))
    start = datetime(year, month_no, 1, tzinfo=timezone.utc)
    next_year = year + (1 if month_no == 12 else 0)
    next_month = 1 if month_no == 12 else month_no + 1
    end = datetime(next_year, next_month, 1, tzinfo=timezone.utc)
    return key, start, end


def _restore_from_receipt(tested_steps: Any) -> tuple[float, float] | None:
    """Extract the frozen restore reading from a signed receipt snapshot."""
    steps = tested_steps
    if isinstance(steps, str):
        try:
            steps = json.loads(steps)
        except json.JSONDecodeError:
            return None
    if not isinstance(steps, list):
        return None
    for step in steps:
        if isinstance(step, dict) and step.get("phase") == "restore":
            try:
                return float(step["measured_db"]), float(step["measured_delay_ms"])
            except (KeyError, TypeError, ValueError):
                return None
    return None


def load_entries(conn, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Load every signed swap in the half-open month window as reconciled entries."""
    rows = conn.execute(ENTRY_SQL, (start, end)).fetchall()
    entries: list[dict[str, Any]] = []
    for row in rows:
        restored = _restore_from_receipt(row["tested_steps"])
        reading_source = "receipt"
        if restored is None:
            if row["obs_measured_gain_db"] is None or row["obs_measured_delay_ms"] is None:
                raise DomainError(
                    409,
                    f"Signed receipt {row['handover_code']} is missing its frozen restore reading",
                )
            restored = (float(row["obs_measured_gain_db"]),
                        float(row["obs_measured_delay_ms"]))
            reading_source = "observation"
        measured_gain, measured_delay = restored
        entries.append({
            "handover_code": row["handover_code"],
            "broadcast_code": row["broadcast_code"],
            "socket_code": row["socket_code"],
            "socket_ref": row["socket_ref"],
            "signed_at": row["signed_at"],
            "fit_id": int(row["fit_id"]),
            "suggested_gain_db": float(row["suggested_gain_db"]),
            "suggested_delay_ms": float(row["suggested_delay_ms"]),
            "measured_gain_db": measured_gain,
            "measured_delay_ms": measured_delay,
            "reading_source": reading_source,
        })
    return entries


def _round(value: float) -> float:
    # Physical quantities are reported at far coarser precision; rounding keeps
    # derived deviations stable for exact assertions and storage.
    return round(float(value), 6)


def _stats(values: Iterable[float]) -> dict[str, float]:
    values = list(values)
    count = len(values)
    bias = sum(values) / count
    absolute = [abs(value) for value in values]
    return {
        "bias": _round(bias),
        "mean_abs": _round(sum(absolute) / count),
        "max_abs": _round(max(absolute)),
    }


def _decorate(entry: dict[str, Any], gain_tol: float, delay_tol: float) -> dict[str, Any]:
    gain_delta = _round(entry["measured_gain_db"] - entry["suggested_gain_db"])
    delay_delta = _round(entry["measured_delay_ms"] - entry["suggested_delay_ms"])
    gain_within = abs(gain_delta) <= gain_tol + _EPS
    delay_within = abs(delay_delta) <= delay_tol + _EPS
    verdict = ITEM_WITHIN if gain_within and delay_within else ITEM_BREACH
    return {
        "handover_code": entry["handover_code"],
        "broadcast_code": entry["broadcast_code"],
        "socket_code": entry["socket_code"],
        "socket_ref": entry["socket_ref"],
        "signed_at": entry["signed_at"],
        "fit_id": entry["fit_id"],
        "suggested_gain_db": entry["suggested_gain_db"],
        "suggested_delay_ms": entry["suggested_delay_ms"],
        "measured_gain_db": entry["measured_gain_db"],
        "measured_delay_ms": entry["measured_delay_ms"],
        "gain_deviation_db": gain_delta,
        "delay_deviation_ms": delay_delta,
        "gain_within": gain_within,
        "delay_within": delay_within,
        "within_tolerance": verdict == ITEM_WITHIN,
        "verdict": verdict,
        "reading_source": entry.get("reading_source", "receipt"),
        # Short aliases used by report consumers.
        "gain_delta_db": gain_delta,
        "delay_delta_ms": delay_delta,
    }


def _socket_report(code: str, entries: list[dict[str, Any]], *,
                   min_samples: int, gain_tol: float, delay_tol: float) -> dict[str, Any]:
    items = [_decorate(entry, gain_tol, delay_tol) for entry in entries]
    items.sort(key=lambda item: (item["signed_at"] or datetime.min.replace(tzinfo=timezone.utc),
                                 item["handover_code"]))
    sample_count = len(items)
    base = {
        "socket_code": code,
        "socket": code,
        "channel_code": code,
        "socket_ref": items[0]["socket_ref"] if items else None,
        "broadcast_code": items[0]["broadcast_code"] if items else None,
        "sample_count": sample_count,
        "samples": sample_count,
        "min_samples": min_samples,
        "items": items,
    }

    if sample_count < min_samples:
        # 样本不足：只回读逐笔事实，不出具插口级可靠结论与聚合偏差。
        base.update({
            "status": STATUS_PENDING,
            "status_label": STATUS_LABELS[STATUS_PENDING],
            "state": STATUS_PENDING,
            "reliable": False,
            "pending_supplement": True,
            "needs_supplement": True,
            "pending": True,
            "within_tolerance": False,
            "ok": False,
            "passed": False,
            "within_count": None,
            "breach_count": None,
            "gain": None,
            "delay": None,
            "gain_bias_db": None,
            "gain_mean_abs_db": None,
            "gain_max_abs_db": None,
            "gain_deviation_db": None,
            "gain_deviation": None,
            "delay_bias_ms": None,
            "delay_mean_abs_ms": None,
            "delay_max_abs_ms": None,
            "delay_deviation_ms": None,
            "delay_deviation": None,
        })
        return base

    gain_stats = _stats(item["gain_deviation_db"] for item in items)
    delay_stats = _stats(item["delay_deviation_ms"] for item in items)
    gain_breach = sum(1 for item in items if not item["gain_within"])
    delay_breach = sum(1 for item in items if not item["delay_within"])
    breach_count = sum(1 for item in items if item["verdict"] == ITEM_BREACH)
    within_count = sample_count - breach_count
    status = STATUS_BREACH if breach_count else STATUS_COMPLIANT

    base.update({
        "status": status,
        "status_label": STATUS_LABELS[status],
        "state": status,
        "reliable": True,
        "pending_supplement": False,
        "needs_supplement": False,
        "pending": False,
        "within_tolerance": status == STATUS_COMPLIANT,
        "ok": status == STATUS_COMPLIANT,
        "passed": status == STATUS_COMPLIANT,
        "within_count": within_count,
        "breach_count": breach_count,
        "gain_breach_count": gain_breach,
        "delay_breach_count": delay_breach,
        "gain": {
            "bias_db": gain_stats["bias"],
            "mean_abs_db": gain_stats["mean_abs"],
            "max_abs_db": gain_stats["max_abs"],
            "tolerance_db": gain_tol,
            "breach_count": gain_breach,
        },
        "delay": {
            "bias_ms": delay_stats["bias"],
            "mean_abs_ms": delay_stats["mean_abs"],
            "max_abs_ms": delay_stats["max_abs"],
            "tolerance_ms": delay_tol,
            "breach_count": delay_breach,
        },
        # Headline “增益偏差 / 时延差”取当月最差一笔的绝对偏差；
        # bias 为带符号均值，用于识别 CH-02 这类系统性偏高。
        "gain_bias_db": gain_stats["bias"],
        "gain_mean_abs_db": gain_stats["mean_abs"],
        "gain_max_abs_db": gain_stats["max_abs"],
        "gain_deviation_db": gain_stats["max_abs"],
        "gain_deviation": gain_stats["max_abs"],
        "delay_bias_ms": delay_stats["bias"],
        "delay_mean_abs_ms": delay_stats["mean_abs"],
        "delay_max_abs_ms": delay_stats["max_abs"],
        "delay_deviation_ms": delay_stats["max_abs"],
        "delay_deviation": delay_stats["max_abs"],
    })
    return base


def evaluate(entries: list[dict[str, Any]], *, period: str,
             min_samples: int = MIN_SAMPLES,
             gain_tolerance_db: float = GAIN_TOLERANCE_DB,
             delay_tolerance_ms: float = DELAY_TOLERANCE_MS,
             generated_at: datetime | None = None) -> dict[str, Any]:
    """Pure aggregation: entries -> the monthly per-socket reconciliation report."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        grouped.setdefault(entry["socket_code"], []).append(entry)

    sockets = [
        _socket_report(code, grouped[code], min_samples=min_samples,
                       gain_tol=gain_tolerance_db, delay_tol=delay_tolerance_ms)
        for code in sorted(grouped)
    ]
    item_total = sum(socket["sample_count"] for socket in sockets)
    # Per-record verdicts are exact facts from signed receipts, so the
    # top-level counts cover every item; socket-level aggregates are withheld
    # only for sockets that are too sparse to be statistically reliable.
    within_total = sum(
        1 for socket in sockets for item in socket["items"]
        if item["verdict"] == ITEM_WITHIN
    )
    breach_total = item_total - within_total
    compliant = [s["socket_code"] for s in sockets if s["status"] == STATUS_COMPLIANT]
    breached = [s["socket_code"] for s in sockets if s["status"] == STATUS_BREACH]
    pending = [s["socket_code"] for s in sockets if s["status"] == STATUS_PENDING]

    if breached:
        overall = STATUS_BREACH
    elif pending or not sockets:
        overall = STATUS_PENDING
    else:
        overall = STATUS_COMPLIANT

    return {
        "period": period,
        "month": period,
        "period_start": None,
        "period_end": None,
        "generated_at": generated_at or datetime.now(timezone.utc),
        "thresholds": {
            "gain_db": gain_tolerance_db,
            "delay_ms": delay_tolerance_ms,
        },
        "gain_tolerance_db": gain_tolerance_db,
        "delay_tolerance_ms": delay_tolerance_ms,
        "min_samples": min_samples,
        "status": overall,
        "status_label": STATUS_LABELS[overall],
        "overall_status": overall,
        "summary": {
            "socket_count": len(sockets),
            "handover_count": item_total,
            "total": item_total,
            "within_count": within_total,
            "breach_count": breach_total,
            "compliant_sockets": compliant,
            "breach_sockets": breached,
            "pending_sockets": pending,
        },
        "sockets": sockets,
    }


def _entries_from_items(rows: list[Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for row in rows:
        entries.append({
            "handover_code": row["handover_code"],
            "broadcast_code": row["broadcast_code"],
            "socket_code": row["socket_code"],
            "socket_ref": row["socket_ref"],
            "signed_at": row["signed_at"],
            "fit_id": int(row["fit_id"]),
            "suggested_gain_db": float(row["suggested_gain_db"]),
            "suggested_delay_ms": float(row["suggested_delay_ms"]),
            "measured_gain_db": float(row["measured_gain_db"]),
            "measured_delay_ms": float(row["measured_delay_ms"]),
        })
    return entries


def _attach_ledger(report: dict[str, Any], run: Any, *, created: bool) -> dict[str, Any]:
    report["period_start"] = run["period_start"]
    report["period_end"] = run["period_end"]
    report["ledger"] = {
        "period_key": run["period_key"],
        "status": run["status"],
        "created_at": run["created_at"],
        "rerun_count": int(run["rerun_count"]),
        "item_count": int(run["item_count"]),
        "created_by": run["created_by"],
    }
    report["persisted"] = True
    report["created"] = created
    report["idempotent"] = not created
    report["rerun"] = not created
    return report


def list_runs(conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT period_key, period_start, period_end, status, socket_count, item_count, "
        "created_by, created_at, rerun_count FROM reconciliation_runs ORDER BY period_key DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def read_monthly_report(conn, month: str | None = None, *,
                        min_samples: int = MIN_SAMPLES,
                        gain_tolerance_db: float = GAIN_TOLERANCE_DB,
                        delay_tolerance_ms: float = DELAY_TOLERANCE_MS) -> dict[str, Any]:
    """Read the ledgered account for a month; fall back to a live read-only computation."""
    key, start, end = parse_period(month)
    run = conn.execute(
        "SELECT * FROM reconciliation_runs WHERE period_key=%s", (key,)
    ).fetchone()
    if run is not None:
        rows = conn.execute(
            "SELECT * FROM reconciliation_items WHERE run_period=%s "
            "ORDER BY socket_code, signed_at, handover_code", (key,)
        ).fetchall()
        report = evaluate(
            _entries_from_items(rows), period=key,
            min_samples=int(run["min_samples"]),
            gain_tolerance_db=float(run["gain_tolerance_db"]),
            delay_tolerance_ms=float(run["delay_tolerance_ms"]),
            generated_at=run["created_at"],
        )
        return _attach_ledger(report, run, created=False)

    entries = load_entries(conn, start, end)
    report = evaluate(entries, period=key, min_samples=min_samples,
                      gain_tolerance_db=gain_tolerance_db,
                      delay_tolerance_ms=delay_tolerance_ms)
    report["period_start"] = start
    report["period_end"] = end
    report["ledger"] = None
    report["persisted"] = False
    report["created"] = False
    report["idempotent"] = True
    report["rerun"] = False
    return report


def reconcile_monthly(conn, month: str | None = None, *,
                     min_samples: int = MIN_SAMPLES,
                     gain_tolerance_db: float = GAIN_TOLERANCE_DB,
                     delay_tolerance_ms: float = DELAY_TOLERANCE_MS,
                     actor: str | None = None) -> dict[str, Any]:
    """Run (or reuse) the monthly account and return the full report.

    Idempotent per period: a second call reuses the ledger run and never adds
    the same handover twice.  The caller owns the transaction.
    """
    key, start, end = parse_period(month)
    existing = conn.execute(
        "SELECT * FROM reconciliation_runs WHERE period_key=%s FOR UPDATE", (key,)
    ).fetchone()
    if existing is not None:
        conn.execute(
            "UPDATE reconciliation_runs SET rerun_count = rerun_count + 1 "
            "WHERE period_key=%s", (key,)
        )
        rows = conn.execute(
            "SELECT * FROM reconciliation_items WHERE run_period=%s "
            "ORDER BY socket_code, signed_at, handover_code", (key,)
        ).fetchall()
        run = conn.execute(
            "SELECT * FROM reconciliation_runs WHERE period_key=%s", (key,)
        ).fetchone()
        report = evaluate(
            _entries_from_items(rows), period=key,
            min_samples=int(run["min_samples"]),
            gain_tolerance_db=float(run["gain_tolerance_db"]),
            delay_tolerance_ms=float(run["delay_tolerance_ms"]),
            generated_at=run["created_at"],
        )
        return _attach_ledger(report, run, created=False)

    entries = load_entries(conn, start, end)
    report = evaluate(entries, period=key, min_samples=min_samples,
                      gain_tolerance_db=gain_tolerance_db,
                      delay_tolerance_ms=delay_tolerance_ms)

    conn.execute(
        "INSERT INTO reconciliation_runs ("
        "period_key, period_start, period_end, gain_tolerance_db, delay_tolerance_ms, "
        "min_samples, status, socket_count, item_count, created_by"
        ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (key, start, end, gain_tolerance_db, delay_tolerance_ms, min_samples,
         report["status"], report["summary"]["socket_count"],
         report["summary"]["handover_count"], actor),
    )

    item_rows = []
    for socket in report["sockets"]:
        for item in socket["items"]:
            item_rows.append((
                key, item["handover_code"], item["broadcast_code"],
                item["socket_code"], item["socket_ref"], item["signed_at"],
                item["fit_id"], item["suggested_gain_db"], item["suggested_delay_ms"],
                item["measured_gain_db"], item["measured_delay_ms"],
                item["gain_deviation_db"], item["delay_deviation_ms"],
                item["gain_within"], item["delay_within"], item["verdict"],
            ))
    if item_rows:
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO reconciliation_items ("
                "run_period, handover_code, broadcast_code, socket_code, socket_ref, "
                "signed_at, fit_id, suggested_gain_db, suggested_delay_ms, "
                "measured_gain_db, measured_delay_ms, gain_deviation_db, "
                "delay_deviation_ms, gain_within, delay_within, verdict"
                ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                item_rows,
            )

    run = conn.execute(
        "SELECT * FROM reconciliation_runs WHERE period_key=%s", (key,)
    ).fetchone()
    report["period_start"] = start
    report["period_end"] = end
    return _attach_ledger(report, run, created=True)


# Backwards-friendly aliases for callers that think of the entry point as a run.
run_monthly = reconcile_monthly
# Shorter entry-point names used by scripts and direct callers.
monthly_report = read_monthly_report
reconcile = reconcile_monthly
build_report = evaluate
