from datetime import timedelta
from tests.conftest import future

def test_req016_tc042_chevauchement_partiel(make_user, make_room, book):
    """TC-042: Chevauchement partiel d'une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation initiale : T à T + 2h
    book(alice, room, t, hours=2)
    
    # Tentative de réservation : T + 1h à T + 3h (chevauche la première)
    r = book(alice, room, t + timedelta(hours=1), hours=2)
    
    assert r.status_code == 409
    assert "detail" in r.json()

def test_req016_tc043_chevauchement_total(make_user, make_room, book):
    """TC-043: Chevauchement total d'une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation initiale : T à T + 2h
    book(alice, room, t, hours=2)
    
    # Tentative de réservation : T + 30min à T + 1h30 (contenue dans la première)
    r = book(alice, room, t + timedelta(minutes=30), hours=1.5)
    
    assert r.status_code == 409
    assert "detail" in r.json()

def test_req016_tc044_creneau_contigu(make_user, make_room, book):
    """TC-044: Créneau contigu à une réservation existante"""
    alice = make_user("Alice")
    room = make_room()
    t = future(24)
    
    # Réservation initiale : T à T + 2h
    book(alice, room, t, hours=2)
    
    # Tentative de réservation : T + 2h à T + 3h (contigu, pas de chevauchement)
    r = book(alice, room, t + timedelta(hours=2), hours=1)
    
    assert r.status_code == 201
    body = r.json()
    assert body["room_id"] == room["id"]
    
    # Vérification des dates (conversion pour gérer le format Z vs +00:00)
    from datetime import datetime
    start_dt = datetime.fromisoformat(body["start"].replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(body["end"].replace("Z", "+00:00"))
    
    expected_start = t + timedelta(hours=2)
    expected_end = t + timedelta(hours=3)
    
    assert start_dt == expected_start
    assert end_dt == expected_end
