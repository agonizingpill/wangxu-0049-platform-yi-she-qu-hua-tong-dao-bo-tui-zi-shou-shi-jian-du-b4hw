"""Represent recorded synthetic control gestures and qualified output measurements."""
from hashlib import sha256
import json
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.channel_book import Ref

FIELDS=("travel","gesture_ms","holds","approach")


class Gesture(BaseModel):
    travel:float=Field(ge=0,le=1)
    gesture_ms:int=Field(ge=100,le=2000)
    holds:int=Field(ge=0,le=8)
    approach:float=Field(ge=-1,le=1)


class TrainingInput(Gesture):
    code:Ref
    gain_db:float=Field(ge=-30,le=25)
    delay_ms:float=Field(ge=0,le=2000)


def add(conn,form):
    return conn.execute("INSERT INTO known_gestures VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (form.code,*(getattr(form,key) for key in FIELDS),form.gain_db,form.delay_ms)).fetchone()


def history(conn):
    rows=conn.execute("SELECT * FROM known_gestures ORDER BY code").fetchall()
    if len(rows)<20:
        raise DomainError(409,"Twenty supervisor-approved expert gestures are required")
    return rows,sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
