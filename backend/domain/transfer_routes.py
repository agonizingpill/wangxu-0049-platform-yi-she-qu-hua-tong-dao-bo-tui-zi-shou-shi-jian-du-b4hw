"""Expose transfer intake, actual observations and supervisor confirmation."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain.handovers import TransferInput,create,handover
from domain.signoff import SignInput,receipt,sign
from domain.steps import Observation,observations,record

router=APIRouter(tags=["Recorded console transfers"])


@router.post("/handovers",status_code=201)
def open_transfer(body:TransferInput,actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return create(conn,body,actor["username"])


@router.get("/handovers/{code}")
def inspect(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return {**handover(conn,code),"observations":observations(conn,code)}


@router.post("/handovers/{code}/observations",status_code=201)
def note(code:str,body:Observation,actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return record(conn,code,body,actor["username"])


@router.post("/handovers/{code}/receipt",status_code=201)
def confirm(code:str,body:SignInput,actor=Depends(allow("admin"))):
    with transaction() as conn:
        return sign(conn,code,body,actor["username"])


@router.get("/handovers/{code}/receipt")
def accept(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return receipt(conn,code)
