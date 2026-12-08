"""Expose current socket allocations and their exclusive reservation cart."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain.allocations import AllocationInput,allocation,reserve
from domain.channel_book import channel

router=APIRouter(tags=["Performer allocations"])


@router.post("/broadcasts/{code}/channels/{socket}/allocations",status_code=201)
def reserve_channel(code:str,socket:str,body:AllocationInput,_actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return reserve(conn,code,socket,body)


@router.get("/broadcasts/{code}/channels/{socket}/allocations")
def schedule(code:str,socket:str,_actor=Depends(allow())):
    with transaction() as conn:
        home=channel(conn,code,socket)
        return {"socket":home,"allocations":conn.execute(
            "SELECT * FROM input_allocations WHERE broadcast_code=%s AND channel_code=%s ORDER BY starts_at",
            (code,socket)).fetchall()}


@router.get("/allocations/{code}")
def marker(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return allocation(conn,code)
