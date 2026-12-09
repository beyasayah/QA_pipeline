from datetime import timedelta
from tests.conftest import future

def test_req015_tc040_debut_dans_le_passe(make_user, make_room, book):
    """TC-040: Réservation avec début dans le passé"""
    user = make_user("Alice")
    room = make_room()
    start = future(24) - timedelta(days=2)
    r = book(user, room, start, hours=1)
    assert r.status_code == 422
    assert "detail" in r.json()

def test_req015_tc041_debut_futur(make_user, make_room, book):
    """TC-041: Réservation avec début futur"""
    user = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(user, room, start, hours=1)
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == room["id"]
    assert body["user_id"] == user["id"]
    assert "id" in body
    assert "start" in body
    assert "end" in body
    assert "attendees" in body
