"""Monthly reconciliation API: signed receipts vs gesture suggestions per socket."""
from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field

from core.access import allow
from core.db import transaction
from domain.reconciliation import (
    DELAY_TOLERANCE_MS,
    GAIN_TOLERANCE_DB,
    MIN_SAMPLES,
    list_runs,
    read_monthly_report,
    reconcile_monthly,
)

router = APIRouter(tags=["Monthly mic-swap reconciliation"])


class ReconcileRequest(BaseModel):
    month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    min_samples: int = Field(default=MIN_SAMPLES, ge=1, le=1000)
    gain_tolerance_db: float = Field(default=GAIN_TOLERANCE_DB, ge=0, le=20)
    delay_tolerance_ms: float = Field(default=DELAY_TOLERANCE_MS, ge=0, le=2000)


def _run(body: ReconcileRequest, actor: dict) -> dict:
    with transaction() as conn:
        return reconcile_monthly(
            conn,
            body.month,
            min_samples=body.min_samples,
            gain_tolerance_db=body.gain_tolerance_db,
            delay_tolerance_ms=body.delay_tolerance_ms,
            actor=actor["username"],
        )


def _read(month: str, min_samples: int, gain_tolerance_db: float,
          delay_tolerance_ms: float) -> dict:
    with transaction() as conn:
        return read_monthly_report(
            conn, month,
            min_samples=min_samples,
            gain_tolerance_db=gain_tolerance_db,
            delay_tolerance_ms=delay_tolerance_ms,
        )


@router.post("/reconciliations/monthly", status_code=201)
@router.post("/reconciliation/monthly", status_code=201)
def run_monthly_report(body: ReconcileRequest | None = Body(default=None),
                      actor=Depends(allow("admin"))):
    """Close (or re-read idempotently) the monthly per-socket reconciliation."""
    return _run(body or ReconcileRequest(), actor)


@router.get("/reconciliations/monthly")
@router.get("/reconciliation/monthly")
def list_monthly_runs(_actor=Depends(allow())):
    """List ledgered monthly accounts."""
    with transaction() as conn:
        return {"runs": list_runs(conn)}


@router.get("/reconciliations/monthly/{month}")
@router.get("/reconciliation/monthly/{month}")
def get_monthly_report(
    month: str,
    min_samples: int = Query(default=MIN_SAMPLES, ge=1, le=1000),
    gain_tolerance_db: float = Query(default=GAIN_TOLERANCE_DB, ge=0, le=20),
    delay_tolerance_ms: float = Query(default=DELAY_TOLERANCE_MS, ge=0, le=2000),
    _actor=Depends(allow()),
):
    """Read one month's report; a ledgered run is returned verbatim on rerun."""
    return _read(month, min_samples, gain_tolerance_db, delay_tolerance_ms)
