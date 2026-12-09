from datetime import timedelta
from tests.conftest import future

def test_req014_tc038_reservation_4h_exactes(make_user, make_room, book):
    """TC-038: Réservation de 4 heures exactement"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=4)
    assert r.status_code == 201
    data = r.json()
    assert data["room_id"] == room["id"]
    assert data["user_id"] == user["id"]
    assert data["start"] == start.isoformat().replace("+00:00", "Z") or data["start"] == start.isoformat()

def test_req014_tc039_reservation_4h01min_refusee(make_user, make_room, book):
    """TC-039: Réservation de 4 heures et 1 minute"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=4 + 1/60)
    assert r.status_code == 422
    assert "detail" in r.json()
