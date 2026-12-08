"""Attach a fitted gesture target to one allocation without granting quota."""
from psycopg.types.json import Jsonb
from core.errors import DomainError
from core.jobs import enqueue
from domain.allocations import allocation
from domain.gesture_history import history
from domain.ridge_model import predict


def queue(conn,code,form):
    allocation(conn,code)
    return enqueue(conn,"estimate_fader",{"code":code,"form":form.model_dump()})


def fit_row(conn,code,fit_id):
    row=conn.execute("SELECT * FROM gesture_fits WHERE allocation_code=%s AND id=%s",(code,fit_id)).fetchone()
    if not row:
        raise DomainError(404,"Gesture fit does not belong to this performer allocation")
    return row


def calculate(conn,code,form):
    rows,digest=history(conn)
    gain,delay,metrics=predict(form,rows)
    return conn.execute("INSERT INTO gesture_fits(allocation_code,requested,suggested_gain_db,suggested_delay_ms,training_digest,metrics) "
                        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
                        (code,Jsonb(form),gain,delay,digest,Jsonb(metrics))).fetchone()
