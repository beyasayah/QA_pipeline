def test_req001_tc001_creation_utilisateur_role_par_defaut(api):
    """TC-001: Création d'un utilisateur avec rôle par défaut"""
    r = api.post("/users", json={"name": "Alice", "email": "alice@example.com"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Alice"
    assert data["email"] == "alice@example.com"
    assert data["role"] == "user"
    assert "id" in data

def test_req001_tc002_creation_utilisateur_role_admin(api):
    """TC-002: Création d'un utilisateur avec rôle admin"""
    r = api.post("/users", json={"name": "Zoé", "email": "zoe@example.com", "role": "admin"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Zoé"
    assert data["email"] == "zoe@example.com"
    assert data["role"] == "admin"
    assert "id" in data
