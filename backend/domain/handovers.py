"""Open a rehearsed same-socket transfer at an exact handoff boundary."""
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.allocations import allocation
from domain.channel_book import Ref,channel
from domain.gesture_fits import fit_row


class TransferInput(BaseModel):
    code:Ref
    from_code:Ref
    to_code:Ref
    fit_id:int=Field(gt=0)


def handover(conn,code,*,lock=False):
    sql="SELECT * FROM handovers WHERE code=%s"
    row=conn.execute(sql+(" FOR UPDATE" if lock else ""),(code,)).fetchone()
    if not row:
        raise DomainError(404,"Mixer handover not found")
    return row


def create(conn,body,actor):
    before,after=(allocation(conn,key) for key in (body.from_code,body.to_code))
    if ((before["broadcast_code"],before["channel_code"])!=(after["broadcast_code"],after["channel_code"])
        or before["ends_at"]!=after["starts_at"] or before["performer_ref"]==after["performer_ref"]):
        raise DomainError(409,"Handover requires adjacent distinct performers on the same channel")
    limits=channel(conn,after["broadcast_code"],after["channel_code"])
    targeted=fit_row(conn,after["code"],body.fit_id)
    if targeted["suggested_gain_db"]>limits["max_gain_db"] or targeted["suggested_delay_ms"]>limits["max_delay_ms"]:
        raise DomainError(409,"Suggested gesture exceeds the authorized channel ceiling")
    return conn.execute("INSERT INTO handovers VALUES (%s,%s,%s,%s,%s) RETURNING *",
                        (body.code,body.from_code,body.to_code,body.fit_id,actor)).fetchone()


def changing(conn,code):
    row=handover(conn,code,lock=True)
    if conn.execute("SELECT 1 FROM ready_handovers WHERE handover_code=%s",(code,)).fetchone():
        raise DomainError(409,"This mixer handover was already signed")
    return row
