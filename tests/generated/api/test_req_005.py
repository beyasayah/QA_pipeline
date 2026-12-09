def test_req005_tc013_consultation_utilisateur_existant(api, make_user):
    """TC-013: Consultation d'un utilisateur existant"""
    alice = make_user("Alice")
    r = api.get(f"/users/{alice['id']}")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == alice["id"]
    assert data["name"] == "Alice"
    assert data["email"] == "alice@example.com"
    assert data["role"] == "user"

def test_req005_tc014_consultation_utilisateur_inconnu(api):
    """TC-014: Consultation d'un utilisateur inconnu"""
    r = api.get("/users/9999")
    assert r.status_code == 404
    assert "detail" in r.json()
