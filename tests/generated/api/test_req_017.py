from datetime import datetime, timedelta
from tests.conftest import future

def test_req017_tc045_contigu_apres(make_user, make_room, book):
    """TC-045: Créneau contigu immédiatement après une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation existante de T à T + 2h
    book(alice, room, t, hours=2)
    
    # Nouvelle réservation de T + 2h à T + 3h
    r = book(alice, room, t + timedelta(hours=2), hours=1)
    
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == room["id"]
    assert datetime.fromisoformat(body["start"].replace("Z", "+00:00")) == t + timedelta(hours=2)
    assert datetime.fromisoformat(body["end"].replace("Z", "+00:00")) == t + timedelta(hours=3)

def test_req017_tc046_contigu_avant(make_user, make_room, book):
    """TC-046: Créneau contigu immédiatement avant une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation existante de T + 2h à T + 4h
    book(alice, room, t + timedelta(hours=2), hours=2)
    
    # Nouvelle réservation de T à T + 2h
    r = book(alice, room, t, hours=2)
    
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == room["id"]
    assert datetime.fromisoformat(body["start"].replace("Z", "+00:00")) == t
    assert datetime.fromisoformat(body["end"].replace("Z", "+00:00")) == t + timedelta(hours=2)

def test_req017_tc047_chevauchement_partiel(make_user, make_room, book):
    """TC-047: Créneau qui chevauche partiellement une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation existante de T à T + 2h
    book(alice, room, t, hours=2)
    
    # Nouvelle réservation de T + 1h à T + 3h (chevauchement)
    r = book(alice, room, t + timedelta(hours=1), hours=2)
    
    assert r.status_code == 409
    assert "detail" in r.json()
