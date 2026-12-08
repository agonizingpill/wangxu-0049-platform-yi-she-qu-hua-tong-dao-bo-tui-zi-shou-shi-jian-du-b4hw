"""Require the actual muted, switched and restored flow in order."""
from enum import StrEnum
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.allocations import allocation
from domain.channel_book import Ref,channel
from domain.gesture_fits import fit_row
from domain.handovers import changing


class Phase(StrEnum):
    MUTE="mute"
    PATCH="patch"
    RESTORE="restore"


class Observation(BaseModel):
    phase:Phase
    source_ref:Ref
    measured_db:float=Field(ge=-120,le=25)
    measured_delay_ms:float=Field(ge=0,le=2000)
    artifact_ref:Ref


def observations(conn,code):
    rows=conn.execute("SELECT * FROM handover_observations WHERE handover_code=%s",(code,)).fetchall()
    return sorted(rows,key=lambda item:list(Phase).index(item["phase"]))


def record(conn,code,form,actor):
    job=changing(conn,code)
    done=observations(conn,code)
    if len(done)==3 or form.phase!=list(Phase)[len(done)]:
        raise DomainError(409,"Measured handover sequence is mute, patch, then restore")
    old,new=(allocation(conn,key) for key in (job["from_code"],job["to_code"]))
    expected=old if form.phase==Phase.MUTE else new
    if form.source_ref!=expected["performer_ref"]:
        raise DomainError(409,"Observed sound source is not assigned to this handover step")
    elif form.phase in (Phase.MUTE,Phase.PATCH) and form.measured_db>-50:
        raise DomainError(409,"Both outgoing mute and new patch must prove the input stayed muted")
    elif form.phase==Phase.RESTORE:
        limits=channel(conn,new["broadcast_code"],new["channel_code"])
        fit=fit_row(conn,new["code"],job["fit_id"])
        if form.measured_db>limits["max_gain_db"] or form.measured_delay_ms>limits["max_delay_ms"]:
            raise DomainError(409,"Actual restored gain or delay exceeded the socket limits")
        if abs(form.measured_db-fit["suggested_gain_db"])>2 or abs(form.measured_delay_ms-fit["suggested_delay_ms"])>40:
            raise DomainError(409,"Physical restoration disagrees with the rehearsed gesture")
    return conn.execute("INSERT INTO handover_observations VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (code,form.phase.value,form.source_ref,form.measured_db,form.measured_delay_ms,
                         form.artifact_ref,actor)).fetchone()
