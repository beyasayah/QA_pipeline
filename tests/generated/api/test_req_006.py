def test_req006_tc015_sans_en_tete(api, admin):
    """TC-015: Création de salle sans en-tête d'authentification"""
    r = api.post("/rooms", json={"name": "Salle Test", "capacity": 10})
    assert r.status_code == 401
    assert "detail" in r.json()

def test_req006_tc016_identifiant_inconnu(api, admin):
    """TC-016: Création de salle avec identifiant inconnu"""
    r = api.post(
        "/rooms",
        json={"name": "Salle Test", "capacity": 10},
        headers={"X-User-Id": "9999"}
    )
    assert r.status_code == 401
    assert "detail" in r.json()

def test_req006_tc017_authentification_valide(api, admin):
    """TC-017: Création de salle avec authentification valide"""
    r = api.post(
        "/rooms",
        json={"name": "Salle Test", "capacity": 10},
        headers={"X-User-Id": str(admin["id"])}
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Salle Test"
    assert data["capacity"] == 10
    assert "id" in data
