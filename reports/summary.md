# Rapport du pipeline QA — 2026-12-13T16:43:34

## 1. Cas de test (étape 1)

- **62 cas** pour **23 exigences** (nominal 27, limite 6, négatif 29)
- Critères d'acceptation entièrement couverts : **22/23** exigences (chaque valeur et code cités dans l'acceptation est testé)
  - ⚠️ REQ-008 : non testé(s) 501
- Modèle(s) : groq:qwen/qwen3.8-27b

## 2. Scripts et agent de correction (étape 2)

- Modèle(s) : groq:openai/gpt-oss-120b, groq:openai/gpt-oss-20b, groq:qwen/qwen3.8-27b ; correction : groq:openai/gpt-oss-120b
- Scripts exécutables du premier coup : 23/23 ; au final : 23/23
- Tests réussis avant correction : 59/62 → après : **62/62**
- Tours de correction : 1 (refusés par les garde-fous : 0)

## 3. Exécution sur l'application saine

- **62/62** réussis (100 %), 0 en échec, 0 ignoré(s)
- Couverture du code de l'application : **95.7 %**

## 4. Bugs injectés

**6/6 détectés** (100 %)

| Bug | Exigence | Détecté | Tests en échec | dont tests de l'exigence |
|---|---|---|---|---|
| email_validation | REQ-002 | ✅ | 2 | 2 |
| max_duration | REQ-014 | ✅ | 1 | 1 |
| overlap_boundary | REQ-017 | ✅ | 3 | 2 |
| capacity | REQ-019 | ✅ | 1 | 1 |
| quota | REQ-020 | ✅ | 1 | 1 |
| delete_authz | REQ-022 | ✅ | 2 | 1 |

## 5. Mutation testing

- Score : **86.7 %** (72 tués, 11 survivants)

## 7. Tests d'interface (Playwright)

- **2/2** réussis (tests écrits à la main)
