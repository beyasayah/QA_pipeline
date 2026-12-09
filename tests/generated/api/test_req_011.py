from datetime import timedelta
from tests.conftest import future

def test_req011_tc030_creation_valide(make_user, make_room, book):
    """TC-030: Création d'une réservation valide"""
    alice = make_user("Alice")
    s1 = make_room("S1")
    start = future(24)
    r = book(alice, s1, start, hours=2, attendees=5)
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == s1["id"]
    assert body["user_id"] == alice["id"]
    assert body["attendees"] == 5
    assert body["start"] == start.isoformat().replace("+00:00", "Z") or body["start"] == start.isoformat()
    assert body["end"] == (start + timedelta(hours=2)).isoformat().replace("+00:00", "Z") or body["end"] == (start + timedelta(hours=2)).isoformat()

def test_req011_tc031_un_participant(make_user, make_room, book):
    """TC-031: Création de réservation avec 1 participant"""
    bob = make_user("Bob")
    s2 = make_room("S2")
    start = future(24)
    r = book(bob, s2, start, hours=1, attendees=1)
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == s2["id"]
    assert body["user_id"] == bob["id"]
    assert body["attendees"] == 1

def test_req011_tc032_sans_auth(make_room, api):
    """TC-032: Création de réservation sans authentification"""
    s1 = make_room("S1")
    start = future(24)
    r = api.post("/bookings", json={
        "room_id": s1["id"],
        "start": start.isoformat(),
        "end": (start + timedelta(hours=2)).isoformat(),
        "attendees": 5
    })
    assert r.status_code == 401
    assert "detail" in r.json()
