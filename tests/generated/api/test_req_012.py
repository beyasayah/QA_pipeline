from datetime import timedelta
from tests.conftest import future

def test_req012_tc033_creation_salle_existante(make_user, make_room, book):
    """TC-033: Création de réservation avec une salle existante"""
    alice = make_user("Alice")
    room = make_room()
    r = book(alice, room, future(24))
    assert r.status_code == 201
    body = r.json()
    assert "id" in body
    assert body["room_id"] == room["id"]
    assert body["user_id"] == alice["id"]

def test_req012_tc034_creation_salle_inexistante(make_user, api):
    """TC-034: Création de réservation avec une salle inexistante"""
    alice = make_user("Alice")
    start = future(24)
    end = start + timedelta(hours=1)
    r = api.post(
        "/bookings",
        json={
            "room_id": 9999,
            "start": start.isoformat(),
            "end": end.isoformat()
        },
        headers={"X-User-Id": str(alice["id"])}
    )
    assert r.status_code == 404
    assert "detail" in r.json()
