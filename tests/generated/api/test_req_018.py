from tests.conftest import future
from datetime import timedelta

def test_req018_tc048_réservation_simultanée_dans_deux_salles_differentes(make_user, make_room, book):
    """TC-048: Réservation simultanée dans deux salles différentes"""
    alice = make_user("Alice")
    room1 = make_room("Salle S1")
    room2 = make_room("Salle S2")
    start = future(24)
    r1 = book(alice, room1, start, hours=2)
    r2 = book(alice, room2, start, hours=2)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["room_id"] == room1["id"]
    assert r2.json()["room_id"] == room2["id"]

def test_req018_tc049_chevauchement_dans_la_même_salle_refusé(make_user, make_room, book):
    """TC-049: Chevauchement dans la même salle refusé"""
    alice = make_user("Alice")
    room = make_room("Salle S1")
    start = future(24)
    r1 = book(alice, room, start, hours=2)
    assert r1.status_code == 201
    r2 = book(alice, room, start + timedelta(hours=1), hours=2)
    assert r2.status_code == 409
    assert "detail" in r2.json()
