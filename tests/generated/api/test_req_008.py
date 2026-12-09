def test_req008_tc020_cree_salle_capacite_minimale(api, make_user):
    """TC-020: Création de salle avec capacité minimale"""
    zoe = make_user("Zoé", "zoe@example.com", "admin")
    r = api.post(
        "/rooms",
        json={"name": "Salle Min", "capacity": 1},
        headers={"X-User-Id": str(zoe["id"])}
    )
    assert r.status_code == 201
    data = r.json()
    assert "id" in data
    assert data["name"] == "Salle Min"
    assert data["capacity"] == 1

def test_req008_tc021_cree_salle_capacite_maximale(api, make_user):
    """TC-021: Création de salle avec capacité maximale"""
    zoe = make_user("Zoé", "zoe@example.com", "admin")
    r = api.post(
        "/rooms",
        json={"name": "Salle Max", "capacity": 500},
        headers={"X-User-Id": str(zoe["id"])}
    )
    assert r.status_code == 201
    data = r.json()
    assert "id" in data
    assert data["name"] == "Salle Max"
    assert data["capacity"] == 500

def test_req008_tc022_cree_salle_capacite_nulle(api, make_user):
    """TC-022: Création de salle avec capacité nulle"""
    zoe = make_user("Zoé", "zoe@example.com", "admin")
    r = api.post(
        "/rooms",
        json={"name": "Salle Nulle", "capacity": 0},
        headers={"X-User-Id": str(zoe["id"])}
    )
    assert r.status_code == 422
    assert "detail" in r.json()

def test_req008_tc023_cree_salle_capacite_negative(api, make_user):
    """TC-023: Création de salle avec capacité négative"""
    zoe = make_user("Zoé", "zoe@example.com", "admin")
    r = api.post(
        "/rooms",
        json={"name": "Salle Négative", "capacity": -1},
        headers={"X-User-Id": str(zoe["id"])}
    )
    assert r.status_code == 422
    assert "detail" in r.json()
