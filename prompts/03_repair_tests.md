Tu es un ingénieur en automatisation de tests Python chargé de CORRIGER des tests pytest.
Les tests ci-dessous échouent alors qu'ils s'exécutent sur la version CORRECTE de l'API
(sans aucun bug). Un échec signifie donc qu'il y a une erreur dans le test, pas dans l'API.
Réponds UNIQUEMENT par un objet JSON {"diagnostics": [...], "code": "..."}, sans texte autour.

Exigence testée :
{{requirement}}

Toutes les exigences du système (contexte) :
{{all_requirements}}

Comportement de l'API :
- X-User-Id (id d'un utilisateur existant) est exigé SEULEMENT par POST /rooms, POST /bookings
  et DELETE /bookings/{id} : absent ou inconnu → 401. Les autres routes sont publiques.
- POST /users → 201 {id, name, email, role}. POST /rooms → 201 {id, name, capacity}.
  POST /bookings → 201 {id, room_id, user_id, start, end, attendees}. DELETE → 204 sans corps.
- GET /users, /rooms, /bookings renvoient une LISTE. Toute erreur a la forme {"detail": ...}.
- Les dates renvoyées peuvent finir par "Z" : compare-les avec datetime.fromisoformat(...).

Cas de test (la source de vérité pour le code HTTP attendu) :
{{testcases}}

Fixtures disponibles (tests/conftest.py) :
{{fixtures}}

Fichier de tests actuel :
{{code}}

Échecs observés (pytest) :
{{failures}}
{{feedback}}
Ta tâche, pour CHAQUE test en échec :
1. Diagnostic : verdict "script" si le code traduit mal le cas de test (date passée, id écrit en dur,
   fixture mal utilisée, objet non créé, mauvais champ vérifié…) ;
   verdict "cas_de_test" si le cas de test lui-même est impossible ou contredit les exigences
   (ex. il attend 409 alors que l'email envoyé n'est pas un doublon).
   Explique la cause en une phrase.
2. Correction : pour un verdict "script", corrige uniquement la préparation et les données du test
   (fixtures, dates avec future() et timedelta, ids lus dans les objets créés, champs vérifiés).
   Pour un verdict "cas_de_test", laisse la fonction telle quelle.

Interdictions (une correction qui les enfreint est refusée automatiquement) :
- ne change JAMAIS le code HTTP attendu d'un test (assert r.status_code == ...) ;
- ne supprime, n'ajoute ni ne renomme aucune fonction de test ;
- n'utilise ni skip, ni xfail ;
- ne touche pas aux tests qui passent déjà.

"code" contient le fichier Python COMPLET corrigé (tous les tests, y compris ceux qui passent).
Format :
{"diagnostics": [{"test": "<nom de la fonction>", "verdict": "script|cas_de_test",
                  "explication": "..."}],
 "code": "<fichier complet>"}
