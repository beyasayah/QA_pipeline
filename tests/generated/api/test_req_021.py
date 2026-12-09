from tests.conftest import future
from datetime import timedelta

def test_req021_tc055_annulation_par_le_proprietaire(make_user, make_room, book, api):
    """TC-055: Annulation par le propriétaire"""
    alice = make_user("Alice")
    room = make_room()
    start = future(24)
    r = book(alice, room, start)
    assert r.status_code == 201
    booking_id = r.json()["id"]

    # delete by owner
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(alice["id"])})
    assert del_resp.status_code == 204

    # verify deletion
    get_resp = api.get(f"/bookings/{booking_id}")
    assert get_resp.status_code == 404
    assert "detail" in get_resp.json()


def test_req021_tc056_annulation_par_un_admin(make_user, admin, make_room, book, api):
    """TC-056: Annulation par un admin"""
    alice = make_user("Alice")
    # admin fixture already creates an admin user
    room = make_room()
    start = future(24)
    r = book(alice, room, start)
    assert r.status_code == 201
    booking_id = r.json()["id"]

    # delete by admin
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(admin["id"])})
    assert del_resp.status_code == 204

    # verify deletion
    get_resp = api.get(f"/bookings/{booking_id}")
    assert get_resp.status_code == 404
    assert "detail" in get_resp.json()


def test_req021_tc057_annulation_interdite_a_un_tiers(make_user, make_room, book, api):
    """TC-057: Annulation interdite à un tiers"""
    alice = make_user("Alice")
    bob = make_user("Bob")
    room = make_room()
    start = future(24)
    r = book(alice, room, start)
    assert r.status_code == 201
    booking_id = r.json()["id"]

    # attempt delete by another user
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(bob["id"])})
    assert del_resp.status_code == 403
    assert "detail" in del_resp.json()

    # booking should still exist
    get_resp = api.get(f"/bookings/{booking_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == booking_id
    assert data["room_id"] == room["id"]
