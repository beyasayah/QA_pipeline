# Rapport du pipeline QA — 2026-12-09T21:21:43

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

- Score : **86.7 %** (72 tués, 11 survivants, sur sut/app/main.py)
- Par opérateur : CRP 26/34, LCR 6/6, SDL 16/17, ROR 22/24, UOI 2/2
- Survivants :
  - l.160 ROR `< -> <=`
  - l.207 SDL `raise -> pass`
  - l.31 CRP `1 -> 2`
  - l.39 ROR `is -> is not`
  - l.203 CRP `204 -> 205`
  - l.57 CRP `1 -> 2`
  - l.57 CRP `100 -> 101`
  - l.58 CRP `500 -> 501`
  - l.65 CRP `1 -> 2`
  - l.154 CRP `3600 -> 3601`
  - l.207 CRP `404 -> 405`
