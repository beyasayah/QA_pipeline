from tests.conftest import future
from datetime import timedelta

def test_req022_tc058_annulation_par_admin(make_user, admin, make_room, book, api):
    """TC-058: Annulation par l'admin de la réservation d'un utilisateur"""
    alice = make_user("Alice")
    room = make_room(name="S1")
    start = future(24)
    r = book(alice, room, start, hours=2)
    assert r.status_code == 201
    booking_id = r.json()["id"]
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(admin["id"])})
    assert del_resp.status_code == 204

def test_req022_tc059_annulation_par_proprietaire(make_user, admin, make_room, book, api):
    """TC-059: Annulation par le propriétaire de sa réservation"""
    alice = make_user("Alice")
    room = make_room(name="S2")
    start = future(24)
    r = book(alice, room, start, hours=2)
    assert r.status_code == 201
    booking_id = r.json()["id"]
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(alice["id"])})
    assert del_resp.status_code == 204

def test_req022_tc060_annulation_interdite_a_autre_utilisateur(make_user, admin, make_room, book, api):
    """TC-060: Annulation interdite à un autre utilisateur"""
    alice = make_user("Alice")
    bob = make_user("Bob")
    room = make_room(name="S3")
    start = future(24)
    r = book(alice, room, start, hours=2)
    assert r.status_code == 201
    booking_id = r.json()["id"]
    del_resp = api.delete(f"/bookings/{booking_id}", headers={"X-User-Id": str(bob["id"])})
    assert del_resp.status_code == 403
    get_resp = api.get(f"/bookings/{booking_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert isinstance(data, dict)
    assert data["id"] == booking_id
    assert data["room_id"] == room["id"]
    assert data["attendees"] == 1
    # verify dates are parsable
    from datetime import datetime
    start_dt = datetime.fromisoformat(data["start"].replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(data["end"].replace("Z", "+00:00"))
    assert end_dt - start_dt == timedelta(hours=2)
