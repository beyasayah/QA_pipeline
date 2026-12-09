from tests.conftest import future

def test_req019_tc050_reservation_avec_nombre_de_participants_egal_a_la_capacite(make_user, make_room, book, admin):
    """TC-050: Réservation avec nombre de participants égal à la capacité"""
    alice = make_user("Alice")
    room = make_room(name="S1", capacity=10)
    r = book(alice, room, future(24), attendees=10)
    assert r.status_code == 201
    data = r.json()
    assert data["room_id"] == room["id"]
    assert data["user_id"] == alice["id"]
    assert data["attendees"] == 10

def test_req019_tc051_reservation_avec_nombre_de_participants_depasseant_la_capacite(make_user, make_room, book, admin):
    """TC-051: Réservation avec nombre de participants dépassant la capacité"""
    alice = make_user("Alice")
    room = make_room(name="S1", capacity=10)
    r = book(alice, room, future(24), attendees=11)
    assert r.status_code == 422
    assert "detail" in r.json()
