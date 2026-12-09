def test_req010_tc027_liste_salles(api, make_room):
    """TC-027: Liste des salles existantes"""
    s1 = make_room("S1")
    s2 = make_room("S2")
    r = api.get("/rooms")
    assert r.status_code == 200
    rooms = r.json()
    ids = [room["id"] for room in rooms]
    assert s1["id"] in ids
    assert s2["id"] in ids

def test_req010_tc028_consultation_salle_existante(api, make_room):
    """TC-028: Consultation d'une salle existante"""
    s1 = make_room("S1")
    r = api.get(f"/rooms/{s1['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == s1["id"]

def test_req010_tc029_consultation_salle_inexistante(api):
    """TC-029: Consultation d'une salle inexistante"""
    r = api.get("/rooms/9999")
    assert r.status_code == 404
    assert "detail" in r.json()
