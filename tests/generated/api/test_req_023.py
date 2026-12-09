from tests.conftest import future
from datetime import timedelta

def test_req023_tc061_filtrage_reservations_par_salle_existante(make_user, make_room, book, api):
    """TC-061: Filtrage des réservations par salle existante"""
    admin = make_user("Zoé", role="admin")
    alice = make_user("Alice")
    room1 = make_room(name="S1", capacity=10)
    room2 = make_room(name="S2", capacity=10)

    start = future(24)
    resp1 = book(alice, room1, start)
    assert resp1.status_code == 201
    resa1 = resp1.json()

    resp2 = book(alice, room2, start)
    assert resp2.status_code == 201
    # resa2 = resp2.json()  # not needed for assertions

    r = api.get("/bookings", params={"room_id": room1["id"]})
    assert r.status_code == 200
    bookings = r.json()
    assert isinstance(bookings, list)
    assert len(bookings) == 1
    assert bookings[0]["id"] == resa1["id"]
    assert bookings[0]["room_id"] == room1["id"]


def test_req023_tc062_filtrage_reservations_pour_salle_inconnue(make_user, make_room, api):
    """TC-062: Filtrage des réservations pour une salle inconnue"""
    admin = make_user("Zoé", role="admin")
    room = make_room(name="S1", capacity=10)

    r = api.get("/bookings", params={"room_id": 9999})
    assert r.status_code == 200
    bookings = r.json()
    assert isinstance(bookings, list)
    assert len(bookings) == 0
