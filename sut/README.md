# Application de réservation de salles

Application web (API REST FastAPI + interface web), données en mémoire.

## Lancer

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn sut.app.main:app --reload
```

- Interface : http://localhost:8000
- Documentation de l'API (OpenAPI) : http://localhost:8000/docs
- Docker : `docker build -t room-booking . && docker run -p 8000:8000 room-booking`

## Utilisation

Créez un administrateur, choisissez-le dans « Utilisateur courant », créez une salle,
puis réservez. L'authentification de l'API se fait via l'en-tête `X-User-Id`.

## Règles métier

- Email valide et unique ; nom obligatoire.
- Seul un administrateur crée des salles (nom unique, capacité de 1 à 500).
- Réservation : fin après début, durée maximale 4 h, début non passé, participants ≤ capacité.
- Pas de chevauchement dans une même salle ; les créneaux adjacents sont autorisés.
- 3 réservations maximum par utilisateur.
- Annulation par le propriétaire ou un administrateur.

## Endpoints

`POST/GET /users`, `GET /users/{id}`, `POST/GET /rooms`, `GET /rooms/{id}`,
`POST/GET /bookings` (filtre `?room_id=`), `GET/DELETE /bookings/{id}`, `GET /health`.
`POST /reset` remet l'état à zéro (utile pour les tests ; désactivable avec `SUT_ALLOW_RESET=0`).

## Bugs injectables (pour évaluer une suite de tests)

Variable `SUT_BUGS`, liste séparée par des virgules :
`email_validation`, `overlap_boundary`, `max_duration`, `quota`, `delete_authz`, `capacity`.

```bash
SUT_BUGS=overlap_boundary,quota uvicorn sut.app.main:app
```
