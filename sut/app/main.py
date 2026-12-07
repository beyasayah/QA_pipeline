"""SUT : API de réservation de salles (en mémoire).

Des bugs peuvent être injectés volontairement via la variable d'environnement
SUT_BUGS (liste séparée par des virgules), par exemple :

    SUT_BUGS=overlap_boundary,max_duration uvicorn sut.app.main:app

Bugs disponibles : email_validation, overlap_boundary, max_duration, quota,
delete_authz, capacity.
"""
import itertools
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Room Booking API", version="1.0.0")

MAX_HOURS = 4
QUOTA = 3
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

USERS: dict[int, dict] = {}
ROOMS: dict[int, dict] = {}
BOOKINGS: dict[int, dict] = {}
_ids = {k: itertools.count(1) for k in ("user", "room", "booking")}


def bug(name: str) -> bool:
    return name in os.getenv("SUT_BUGS", "").split(",")


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


# ----------------------------------------------------------------- modèles
class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str
    role: Literal["user", "admin"] = "user"

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        if not bug("email_validation") and not EMAIL_RE.match(v):
            raise ValueError("email invalide")
        return v


class RoomIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    capacity: int = Field(ge=1, le=500)


class BookingIn(BaseModel):
    room_id: int
    start: datetime
    end: datetime
    attendees: int = Field(default=1, ge=1)


# ------------------------------------------------------------------- auth
def current_user(x_user_id: Optional[int] = Header(default=None)) -> dict:
    if x_user_id is None or x_user_id not in USERS:
        raise HTTPException(401, "Authentification requise (en-tête X-User-Id)")
    return USERS[x_user_id]


# -------------------------------------------------------------------- API
@app.post("/reset", status_code=204, include_in_schema=False)
def reset() -> Response:
    """Remet l'état à zéro (utilisé par les tests). Désactivable : SUT_ALLOW_RESET=0."""
    if os.getenv("SUT_ALLOW_RESET", "1") == "0":
        raise HTTPException(404)
    for d in (USERS, ROOMS, BOOKINGS):
        d.clear()
    for k in _ids:
        _ids[k] = itertools.count(1)
    return Response(status_code=204)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Interface web (page unique)."""
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/users", status_code=201)
def create_user(body: UserIn) -> dict:
    if any(u["email"].lower() == body.email.lower() for u in USERS.values()):
        raise HTTPException(409, "Email déjà utilisé")
    uid = next(_ids["user"])
    USERS[uid] = {"id": uid, **body.model_dump()}
    return USERS[uid]


@app.get("/users")
def list_users() -> list[dict]:
    return list(USERS.values())


@app.get("/users/{user_id}")
def get_user(user_id: int) -> dict:
    if user_id not in USERS:
        raise HTTPException(404, "Utilisateur introuvable")
    return USERS[user_id]


@app.post("/rooms", status_code=201)
def create_room(body: RoomIn, user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Réservé aux administrateurs")
    if any(r["name"].lower() == body.name.lower() for r in ROOMS.values()):
        raise HTTPException(409, "Nom de salle déjà utilisé")
    rid = next(_ids["room"])
    ROOMS[rid] = {"id": rid, **body.model_dump()}
    return ROOMS[rid]


@app.get("/rooms")
def list_rooms() -> list[dict]:
    return list(ROOMS.values())


@app.get("/rooms/{room_id}")
def get_room(room_id: int) -> dict:
    if room_id not in ROOMS:
        raise HTTPException(404, "Salle introuvable")
    return ROOMS[room_id]


@app.post("/bookings", status_code=201)
def create_booking(body: BookingIn, user: dict = Depends(current_user)) -> dict:
    room = ROOMS.get(body.room_id)
    if room is None:
        raise HTTPException(404, "Salle introuvable")

    start, end = _utc(body.start), _utc(body.end)
    if end <= start:
        raise HTTPException(422, "La fin doit être postérieure au début")

    max_hours = 5 if bug("max_duration") else MAX_HOURS
    if (end - start).total_seconds() > max_hours * 3600:
        raise HTTPException(422, f"Durée maximale : {MAX_HOURS} h")

    if not bug("capacity") and body.attendees > room["capacity"]:
        raise HTTPException(422, "Capacité de la salle dépassée")

    if start < datetime.now(timezone.utc):
        raise HTTPException(422, "Le début ne peut pas être dans le passé")

    for b in BOOKINGS.values():
        if b["room_id"] != body.room_id:
            continue
        b_start, b_end = _utc(b["start"]), _utc(b["end"])
        if bug("overlap_boundary"):
            overlap = b_start <= end and start <= b_end  # BUG : bords inclus
        else:
            overlap = b_start < end and start < b_end
        if overlap:
            raise HTTPException(409, "Créneau déjà réservé")

    quota = QUOTA + 1 if bug("quota") else QUOTA
    if sum(1 for b in BOOKINGS.values() if b["user_id"] == user["id"]) >= quota:
        raise HTTPException(409, f"Quota de {QUOTA} réservations atteint")

    bid = next(_ids["booking"])
    BOOKINGS[bid] = {
        "id": bid,
        "room_id": body.room_id,
        "user_id": user["id"],
        "start": body.start,
        "end": body.end,
        "attendees": body.attendees,
    }
    return BOOKINGS[bid]


@app.get("/bookings")
def list_bookings(room_id: Optional[int] = None) -> list[dict]:
    items = list(BOOKINGS.values())
    return [b for b in items if room_id is None or b["room_id"] == room_id]


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: int) -> dict:
    if booking_id not in BOOKINGS:
        raise HTTPException(404, "Réservation introuvable")
    return BOOKINGS[booking_id]


@app.delete("/bookings/{booking_id}", status_code=204)
def delete_booking(booking_id: int, user: dict = Depends(current_user)) -> Response:
    b = BOOKINGS.get(booking_id)
    if b is None:
        raise HTTPException(404, "Réservation introuvable")
    allowed = user["role"] == "admin" or b["user_id"] == user["id"] or bug("delete_authz")
    if not allowed:
        raise HTTPException(403, "Seul le propriétaire ou un admin peut annuler")
    del BOOKINGS[booking_id]
    return Response(status_code=204)
