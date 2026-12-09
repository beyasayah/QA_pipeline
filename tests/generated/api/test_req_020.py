from tests.conftest import future
from datetime import timedelta


def test_req020_tc052_creation_de_la_3e_reservation_autorisee(admin, make_user, make_room, book):
    """TC-052: Création de la 3e réservation autorisée"""
    # Utilisation du fixture admin déjà fourni
    alice = make_user("Alice")
    room = make_room(name="S1")
    start1 = future(24)
    book(alice, room, start1, hours=1)
    start2 = start1 + timedelta(hours=2)
    book(alice, room, start2, hours=1)
    start3 = start1 + timedelta(hours=4)
    r = book(alice, room, start3, hours=1)
    assert r.status_code == 201
    data = r.json()
    assert data["room_id"] == room["id"]
    assert data["user_id"] == alice["id"]
    assert "id" in data


def test_req020_tc053_refus_de_la_4e_reservation(admin, make_user, make_room, book):
    """TC-053: Refus de la 4e réservation"""
    alice = make_user("Alice")
    room = make_room(name="S1")
    start1 = future(24)
    book(alice, room, start1, hours=1)
    start2 = start1 + timedelta(hours=2)
    book(alice, room, start2, hours=1)
    start3 = start1 + timedelta(hours=4)
    book(alice, room, start3, hours=1)
    start4 = start1 + timedelta(hours=6)
    r = book(alice, room, start4, hours=1)
    assert r.status_code == 409


def test_req020_tc054_quota_independant_par_utilisateur(admin, make_user, make_room, book):
    """TC-054: Quota indépendant par utilisateur"""
    alice = make_user("Alice")
    bob = make_user("Bob")
    room = make_room(name="S1")
    start1 = future(24)
    book(alice, room, start1, hours=1)
    start2 = start1 + timedelta(hours=2)
    book(alice, room, start2, hours=1)
    start3 = start1 + timedelta(hours=4)
    book(alice, room, start3, hours=1)
    start4 = start1 + timedelta(hours=6)
    r = book(bob, room, start4, hours=1)
    assert r.status_code == 201
    data = r.json()
    assert data["room_id"] == room["id"]
    assert data["user_id"] == bob["id"]
    assert "id" in data
