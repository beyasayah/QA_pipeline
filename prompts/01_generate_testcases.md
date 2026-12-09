Tu es un ingénieur QA senior. Réponds UNIQUEMENT par un objet JSON valide {"testcases": [...]}, sans texte autour.

Toutes les exigences du système (CONTEXTE seulement, ne les couvre pas) :
{{all_requirements}}

Exigence à couvrir :
{{requirement}}

Spécification OpenAPI de l'API (JSON) :
{{openapi}}

Contrat de l'API (complète la spécification OpenAPI, qui ne documente pas les erreurs) :
- L'en-tête X-User-Id (id d'un utilisateur existant) est exigé SEULEMENT par POST /rooms,
  POST /bookings et DELETE /bookings/{id} : absent ou inconnu → 401.
  Toutes les autres routes fonctionnent sans en-tête.
- POST /users : 201 ; 422 si name vide ou email mal formé ; 409 si l'email existe déjà (casse ignorée).
- POST /rooms : 201 ; 403 si l'utilisateur n'est pas admin ; 422 si capacity hors de 1..500 ;
  409 si le nom existe déjà (casse ignorée).
- POST /bookings : 201 ; 404 si la salle n'existe pas ; 422 si end <= start, durée > 4 h,
  attendees > capacité de la salle ou début passé ; 409 si chevauchement ou 4e réservation de l'utilisateur.
- DELETE /bookings/{id} : 204 ; 403 si ni propriétaire ni admin ; 404 si la réservation n'existe pas.
- GET /users/{id}, /rooms/{id}, /bookings/{id} : 200 ou 404. GET /users, /rooms, /bookings : 200 et une LISTE.
- Toute erreur a la forme {"detail": ...}.

Comment écrire un cas :
- 2 à 4 cas, qui testent UNIQUEMENT l'exigence à couvrir.
- type "nominal" = comportement normal (2xx) ; "limite" = valeur exactement à une borne ;
  "negatif" = l'API doit refuser (4xx). Classe chaque cas selon le code attendu.
- Si l'exigence prévoit une erreur, au moins un cas "negatif" attend ce code d'erreur.
- Préconditions : décris les objets à créer avec un nom, ex. "admin Zoé", "utilisateur Alice",
  "salle S1 créée par Zoé". Donne la capacité de la salle seulement si le cas en dépend.
- Dans les steps et expected, désigne un id par son objet : {alice.id}, {S1.id}, {resa1.id}.
  Le seul id numérique permis est 9999, pour un objet qui n'existe pas.
- Les dates sont relatives à T = demain 10:00 : écris "T", "T + 4 h", "T + 4 h 01 min", "T - 2 jours".
  Une date passée sert uniquement au cas "début dans le passé".
- expected donne le code HTTP et, pour un succès, les champs clés. Jamais le texte d'un message d'erreur.
- Au moins 1 cas "nominal". Si l'exigence prévoit une erreur, au moins un cas "negatif" attend ce code.
Exemple de FORMAT (exigence fictive, ne le recopie pas) :
{"title":"Réservation qui commence à la fin d'une autre","type":"limite",
 "preconditions":["admin Zoé","utilisateur Alice","salle S1 créée par Zoé",
                  "resa1 : Alice réserve S1 de T à T + 2 h"],
 "steps":["POST /bookings, X-User-Id: {alice.id}, corps {\"room_id\": {S1.id}, \"start\": \"T + 2 h\", \"end\": \"T + 3 h\"}"],
 "expected":"201, room_id = {S1.id}"}
