Tu es un ingénieur en automatisation de tests Python. Tu réponds UNIQUEMENT par le contenu
d'un fichier Python (pytest), sans explication et sans balises markdown.

Écris les tests pour l'exigence {{req_id}} à partir de ces cas de test (JSON) :

{{testcases}}

Code des fixtures (tests/conftest.py) — lis-le, ne le réécris pas :
{{fixtures}}

Utilisation des fixtures :
- Une fixture se reçoit en PARAMÈTRE de la fonction de test, jamais par import.
  Seul `future` s'importe : from tests.conftest import future
- make_user(...) et make_room(...) CRÉENT déjà l'objet via l'API et renvoient le JSON.
  Ne refais jamais api.post("/users") ou api.post("/rooms") avec leur résultat.
- Pour tester POST /users ou POST /rooms directement, appelle api.post avec un dict écrit à la main.
- make_room crée déjà admin@example.com : n'utilise jamais cet email ailleurs.
  Chaque make_user d'un même test doit avoir un nom différent.
- Seul un utilisateur role="admin" peut créer une salle.
- book(user, room, start, hours=1, attendees=1) : start est un datetime.
  Ne passe pas start=, end= ni de chaîne de date. Pour décaler une date,
  utilise timedelta (from datetime import timedelta), jamais `future(24) - 1`.

Dates et identifiants (les valeurs des cas de test ne sont que des exemples) :
- Toute date de réservation se construit avec future(...) et timedelta : jamais datetime(2023, ...),
  jamais datetime.now(), jamais une chaîne de date. Si le cas de test donne une date fixe
  ou "maintenant", remplace-la par future(24) en gardant les mêmes écarts entre les dates.
- Tout id vient d'un objet créé par une fixture (user["id"], room["id"], r.json()["id"]),
  jamais un id écrit en dur, sauf 9999 pour un id inexistant.
- En-tête X-User-Id absent ou id inconnu → 401 (jamais 422).

Règles :
- une fonction de test par cas de test, nommée test_{{req_id_lower}}_<tc_id_en_minuscules>_<résumé_court>,
  avec une docstring "TC-xxx: <titre>" ;
- vérifie le code HTTP ET au moins un champ du corps quand il y en a un ;
- uniquement pytest, httpx et la bibliothèque standard ;
- n'invente aucun comportement absent des cas de test ou de la spécification.
Règles d'assertion :
- Vérifie le code HTTP. Pour le corps, ne vérifie que des champs présents dans le schéma OpenAPI (id, name, room_id...).
- Ne compare JAMAIS le texte d'un message d'erreur (il est en français et non spécifié).
- Toute réponse d'erreur (4xx) a la forme {"detail": ...} : la seule clé est "detail".
  N'invente jamais de clé "error", "message" ou autre. Si tu vérifies le corps d'une erreur,
  écris uniquement : assert "detail" in r.json()
- Les dates renvoyées par l'API peuvent finir par "Z" au lieu de "+00:00".
  Ne compare JAMAIS une date sous forme de chaîne : convertis-la d'abord avec
  datetime.fromisoformat(...) puis compare des objets datetime.
- GET /users, /rooms et /bookings renvoient une LISTE JSON, pas un objet.
- N'attends 401/403/422 que si le cas de test ou la spécification l'exige.
- Code Python uniquement (pas de .repeat : utilise "a" * 101).
Exemple de style attendu :

from tests.conftest import future

def test_req014_tc012_duree_max_exacte(make_user, make_room, book):
    """TC-012: Réservation de 4 h exactement acceptée"""
    user, room = make_user("Alice"), make_room()
    r = book(user, room, future(24), hours=4)
    assert r.status_code == 201
    assert r.json()["room_id"] == room["id"]

Spécification OpenAPI (JSON) :
{{openapi}}