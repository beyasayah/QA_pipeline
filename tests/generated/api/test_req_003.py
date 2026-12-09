def test_req003_tc006_creation_utilisateur_email_valide(api):
    """TC-006: Création d'un utilisateur avec un email valide"""
    r = api.post("/users", json={"name": "Alice", "email": "alice@example.com"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Alice"
    assert data["email"] == "alice@example.com"
    assert data["role"] == "user"
    assert "id" in data

def test_req003_tc007_creation_utilisateur_email_existant(api):
    """TC-007: Création d'un utilisateur avec un email déjà existant"""
    api.post("/users", json={"name": "Alice", "email": "alice@example.com"})
    r = api.post("/users", json={"name": "Bob", "email": "alice@example.com"})
    assert r.status_code == 409
    assert "detail" in r.json()

def test_req003_tc008_creation_utilisateur_email_casse_different(api):
    """TC-008: Création d'un utilisateur avec un email existant mais en casse différente"""
    api.post("/users", json={"name": "Alice", "email": "alice@example.com"})
    r = api.post("/users", json={"name": "Bob", "email": "ALICE@EXAMPLE.COM"})
    assert r.status_code == 409
    assert "detail" in r.json()
