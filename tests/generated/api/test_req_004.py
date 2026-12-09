def test_req004_tc009_nom_un_caractere(api):
    """TC-009: Création d'utilisateur avec nom de 1 caractère"""
    r = api.post("/users", json={"name": "A", "email": "a@b.c"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "A"
    assert data["email"] == "a@b.c"
    assert "id" in data

def test_req004_tc010_nom_cent_caracteres(api):
    """TC-010: Création d'utilisateur avec nom de 100 caractères"""
    name = "A" * 100
    r = api.post("/users", json={"name": name, "email": "b@b.c"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == name
    assert data["email"] == "b@b.c"
    assert "id" in data

def test_req004_tc011_nom_vide(api):
    """TC-011: Création d'utilisateur avec nom vide"""
    r = api.post("/users", json={"name": "", "email": "c@b.c"})
    assert r.status_code == 422
    assert "detail" in r.json()

def test_req004_tc012_nom_cent_un_caracteres(api):
    """TC-012: Création d'utilisateur avec nom de 101 caractères"""
    name = "A" * 101
    r = api.post("/users", json={"name": name, "email": "d@b.c"})
    assert r.status_code == 422
    assert "detail" in r.json()
