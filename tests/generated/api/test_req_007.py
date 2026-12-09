def test_req007_tc018_creation_salle_admin(api, admin):
    """TC-018: Création de salle par un administrateur"""
    r = api.post(
        "/rooms",
        json={"name": "Salle Admin", "capacity": 10},
        headers={"X-User-Id": str(admin["id"])}
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Salle Admin"
    assert data["capacity"] == 10
    assert "id" in data

def test_req007_tc019_creation_salle_utilisateur_simple(api, make_user):
    """TC-019: Création de salle par un utilisateur simple"""
    user = make_user("Alice")
    r = api.post(
        "/rooms",
        json={"name": "Salle Interdite", "capacity": 10},
        headers={"X-User-Id": str(user["id"])}
    )
    assert r.status_code == 403
    assert "detail" in r.json()
