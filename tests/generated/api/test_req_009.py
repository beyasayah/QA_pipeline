def test_req009_tc024_creation_deux_salles_noms_distincts(api, admin):
    """TC-024: Création de deux salles avec des noms distincts"""
    r1 = api.post("/rooms", json={"name": "Salle A", "capacity": 10}, headers={"X-User-Id": str(admin["id"])})
    assert r1.status_code == 201
    room1 = r1.json()
    assert "id" in room1
    assert room1["name"] == "Salle A"

    r2 = api.post("/rooms", json={"name": "Salle B", "capacity": 10}, headers={"X-User-Id": str(admin["id"])})
    assert r2.status_code == 201
    room2 = r2.json()
    assert "id" in room2
    assert room2["name"] == "Salle B"

    assert room1["id"] != room2["id"]

def test_req009_tc025_creation_salle_nom_casse_different(api, admin, make_room):
    """TC-025: Création d'une salle avec un nom identique en casse différente"""
    make_room(name="Salle A", capacity=10)
    r = api.post("/rooms", json={"name": "salle a", "capacity": 10}, headers={"X-User-Id": str(admin["id"])})
    assert r.status_code == 409
    assert "detail" in r.json()

def test_req009_tc026_creation_salle_nom_casse_identique(api, admin, make_room):
    """TC-026: Création d'une salle avec un nom identique en casse identique"""
    make_room(name="Salle A", capacity=10)
    r = api.post("/rooms", json={"name": "Salle A", "capacity": 10}, headers={"X-User-Id": str(admin["id"])})
    assert r.status_code == 409
    assert "detail" in r.json()
