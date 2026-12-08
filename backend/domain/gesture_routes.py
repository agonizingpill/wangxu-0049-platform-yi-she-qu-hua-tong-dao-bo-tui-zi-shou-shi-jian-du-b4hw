"""Expose supervised history and actual multi-output worker requests."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain.gesture_fits import fit_row,queue
from domain.gesture_history import Gesture,TrainingInput,add

router=APIRouter(tags=["Gesture regression"])


@router.post("/known-gestures",status_code=201)
def reference(body:TrainingInput,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return add(conn,body)


@router.post("/allocations/{code}/fits",status_code=202)
def infer(code:str,body:Gesture,_actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return {"job":queue(conn,code,body)}


@router.get("/allocations/{code}/fits/{fit_id}")
def result(code:str,fit_id:int,_actor=Depends(allow())):
    with transaction() as conn:
        return fit_row(conn,code,fit_id)
