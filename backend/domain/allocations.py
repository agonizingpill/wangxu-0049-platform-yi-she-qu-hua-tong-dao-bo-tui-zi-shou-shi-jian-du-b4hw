"""Reserve disjoint performer intervals against a physical socket."""
from datetime import timedelta
from pydantic import AwareDatetime,BaseModel
from core.errors import DomainError
from domain.channel_book import Ref,channel


class AllocationInput(BaseModel):
    code:Ref
    performer_ref:Ref
    starts_at:AwareDatetime
    ends_at:AwareDatetime


def allocation(conn,code):
    row=conn.execute("SELECT * FROM input_allocations WHERE code=%s",(code,)).fetchone()
    if not row:
        raise DomainError(404,"Channel allocation not found")
    return row


def reserve(conn,show,channel_code,body):
    channel(conn,show,channel_code,lock=True)
    if not timedelta(seconds=10)<=body.ends_at-body.starts_at<=timedelta(hours=8):
        raise DomainError(422,"Channel allocation must last ten seconds to eight hours")
    collision=conn.execute("SELECT 1 FROM input_allocations WHERE broadcast_code=%s AND channel_code=%s "
                           "AND starts_at<%s AND ends_at>%s",
                           (show,channel_code,body.ends_at,body.starts_at)).fetchone()
    if collision:
        raise DomainError(409,"Mixer socket cannot have overlapping performer ownership")
    return conn.execute("INSERT INTO input_allocations VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
                        (body.code,show,channel_code,body.performer_ref,body.starts_at,body.ends_at)).fetchone()
