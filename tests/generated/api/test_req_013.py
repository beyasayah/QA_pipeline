from datetime import timedelta
from tests.conftest import future

def test_req013_tc035_fin_posterieure_au_debut(make_user, make_room, book):
    """TC-035: Réservation avec fin strictement postérieure au début"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=1)
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == room["id"]
    assert body["user_id"] == user["id"]
    assert body["start"] == start.isoformat().replace("+00:00", "Z") or body["start"] == start.isoformat()
    assert body["end"] == (start + timedelta(hours=1)).isoformat().replace("+00:00", "Z") or body["end"] == (start + timedelta(hours=1)).isoformat()
    assert "attendees" in body

def test_req013_tc036_fin_egale_au_debut(make_user, make_room, book):
    """TC-036: Réservation avec fin égale au début"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=0)
    assert r.status_code == 422
    assert "detail" in r.json()

def test_req013_tc037_fin_anterieure_au_debut(make_user, make_room, book):
    """TC-037: Réservation avec fin antérieure au début"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=-1)
    assert r.status_code == 422
    assert "detail" in r.json()
