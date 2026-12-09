def test_req002_tc003_creation_email_valide(api):
    """TC-003: Création d'utilisateur avec email valide"""
    r = api.post("/users", json={"name": "Alice", "email": "a@b.c"})
    assert r.status_code == 201
    body = r.json()
    assert "id" in body
    assert body["name"] == "Alice"
    assert body["email"] == "a@b.c"
    assert "role" in body

def test_req002_tc004_creation_email_sans_extension(api):
    """TC-004: Création d'utilisateur avec email sans extension"""
    r = api.post("/users", json={"name": "Bob", "email": "a@b"})
    assert r.status_code == 422
    assert "detail" in r.json()

def test_req002_tc005_creation_email_sans_at(api):
    """TC-005: Création d'utilisateur avec email sans @"""
    r = api.post("/users", json={"name": "Charlie", "email": "abc"})
    assert r.status_code == 422
    assert "detail" in r.json()
