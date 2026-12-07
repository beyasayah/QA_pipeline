Tu es un ingénieur QA senior. Réponds UNIQUEMENT par un tableau JSON valide, sans texte autour.

Exigences du système (YAML) :
{{requirements}}

Spécification OpenAPI de l'API (JSON) :
{{openapi}}

L'authentification se fait via l'en-tête X-User-Id (id d'un utilisateur existant).

Règles :
- Chaque exigence a au moins 1 cas "nominal", plus des cas "limite" (valeurs aux bornes
  exactes, par ex. 4 h pile et 4 h 01) et "negatif" (entrées invalides, droits insuffisants).
  Entre 2 et 4 cas par exigence.
- req_id doit référencer une exigence existante, jamais une exigence inventée.
- Les steps sont concrets : méthode, chemin, corps et en-têtes, avec des valeurs réelles.
- expected précise le code HTTP et les champs clés de la réponse.
- id au format TC-001, TC-002… sans trou ni doublon.

Format de chaque élément :
{"id":"TC-001","req_id":"REQ-001","title":"...","type":"nominal|limite|negatif",
 "preconditions":["..."],"steps":["..."],"expected":"..."}