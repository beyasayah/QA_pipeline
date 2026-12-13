# Rapport de synthèse du pipeline QA

## Métriques

| Métrique | Valeur |
|---|---|
| Exigences | 23 |
| Cas de test générés | 62 |
| Tests exécutés / réussis (appli saine) | 62/62 |
| Couverture de code | 96 % |
| Bugs injectés détectés | 6/6 |
| Scripts : model | ['groq:openai/gpt-oss-120b', 'groq:openai/gpt-oss-20b', 'groq:qwen/qwen3.8-27b'] |
| Scripts : scripts | 23 |
| Scripts : executable_first_try | 23 |
| Scripts : executable_final | 23 |
| Scripts : rate_first_try | 1.0 |
| Scripts : rate_final | 1.0 |
| Scripts : scripts_expected | 23 |
| Scripts : repair_model | groq:openai/gpt-oss-120b |
| Scripts : tests_total | 62 |
| Scripts : tests_pass_before_repair | 59 |
| Scripts : tests_pass_after_repair | 62 |
| Scripts : tests_still_failing | 0 |
| Scripts : failures_script | 0 |
| Scripts : failures_testcase | 0 |
| Scripts : failures_unknown | 0 |
| Scripts : repair_rounds | 1 |
| Scripts : repairs_rejected | 0 |

## Bugs injectés

| Bug | Résultat |
|---|---|
| email_validation | détecté |
| overlap_boundary | détecté |
| max_duration | détecté |
| quota | détecté |
| delete_authz | détecté |
| capacity | détecté |

## Traçabilité exigence → cas de test → tests → résultat

| Exigence | Intitulé | Cas de test | Tests réussis | Tests échoués |
|---|---|---|---|---|
| REQ-001 | Création d'un utilisateur | 2 | 2 | 0 |
| REQ-002 | Validation de l'email | 3 | 3 | 0 |
| REQ-003 | Unicité de l'email | 3 | 3 | 0 |
| REQ-004 | Nom d'utilisateur obligatoire | 4 | 4 | 0 |
| REQ-005 | Consultation d'un utilisateur | 2 | 2 | 0 |
| REQ-006 | Authentification requise | 3 | 3 | 0 |
| REQ-007 | Création de salle réservée aux admins | 2 | 2 | 0 |
| REQ-008 | Validation de la capacité d'une salle | 4 | 4 | 0 |
| REQ-009 | Unicité du nom de salle | 3 | 3 | 0 |
| REQ-010 | Liste et consultation des salles | 3 | 3 | 0 |
| REQ-011 | Création d'une réservation | 3 | 3 | 0 |
| REQ-012 | Salle inexistante | 2 | 2 | 0 |
| REQ-013 | Cohérence des dates | 3 | 3 | 0 |
| REQ-014 | Durée maximale | 2 | 2 | 0 |
| REQ-015 | Pas de réservation dans le passé | 2 | 2 | 0 |
| REQ-016 | Pas de chevauchement | 3 | 3 | 0 |
| REQ-017 | Créneaux adjacents autorisés | 3 | 3 | 0 |
| REQ-018 | Salles indépendantes | 2 | 2 | 0 |
| REQ-019 | Respect de la capacité | 2 | 2 | 0 |
| REQ-020 | Quota par utilisateur | 3 | 3 | 0 |
| REQ-021 | Annulation par le propriétaire ou un admin | 3 | 3 | 0 |
| REQ-022 | Annulation interdite aux autres utilisateurs | 3 | 3 | 0 |
| REQ-023 | Filtrage des réservations par salle | 2 | 2 | 0 |
