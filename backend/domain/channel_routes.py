"""Expose show and physical mixer inventory."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain.channel_book import Broadcast,Channel,add_broadcast,add_channel,broadcast

router=APIRouter(tags=["Console inventory"])


@router.post("/broadcasts",status_code=201)
def register(body:Broadcast,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return add_broadcast(conn,body)


@router.post("/broadcasts/{code}/channels",status_code=201)
def add(code:str,body:Channel,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return add_channel(conn,code,body)


@router.get("/broadcasts/{code}")
def desk(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return {**broadcast(conn,code),"channels":conn.execute(
            "SELECT * FROM mixer_inputs WHERE broadcast_code=%s ORDER BY code",(code,)).fetchall()}
