# Pipeline QA piloté par IA

Chaîne de test complète pour une API de réservation de salles (FastAPI) :

exigences → cas de test (LLM) → export Kiwi TCMS → scripts pytest (LLM) → agent de correction → exécution en CI → rapport

## Installation

Python 3.13.

```
git clone https://github.com/beyasayah/QA_pipeline.git
cd QA_pipeline
pip install -r requirements.txt
```

Les tests générés sont dans le dépôt : **aucune clé n'est nécessaire pour reproduire les résultats.**

## Reproduire la démonstration

### Avec le dashboard

```
python dashboard/app.py
```

Ouvrir http://127.0.0.1:8050, garder le mode « Vérification » et cliquer sur **Lancer le pipeline** (1 à 3 minutes).
La page montre la console en direct, les résultats, l'état de la CI, le rapport et la traçabilité des exigences.

### En ligne de commande

```
python pipeline/run_all.py --skip-generation     tests API et interface, bugs injectés, mutation, rapport (comme la CI)
python pipeline/run_all.py                       pipeline complet, avec génération par LLM
python pipeline/run_all.py --no-mutation         sans mutation testing
python pipeline/run_all.py --no-ui               sans les tests d'interface
python pipeline/run_all.py --kiwi                avec export vers Kiwi TCMS
python -m pytest tests/generated -v              les tests API seuls
python -m uvicorn sut.app.main:app               l'application testée, sur http://127.0.0.1:8000
```

Le rapport est écrit dans `reports/summary.md`.

## Configuration facultative

Fichier `.env` à la racine (ignoré par Git) :

```
GROQ_API_KEY=...                  génération par LLM avec Groq
GROQ_MODEL=openai/gpt-oss-120b
LLM_PROVIDER=groq                 ou ollama, pour un modèle local
GITHUB_TOKEN=...                  pour lancer la CI depuis le dashboard
```

Le jeton GitHub doit être limité à ce dépôt, avec la permission *Actions : write*. Sans lui, le dashboard affiche quand même l'état de la CI.

L'export Kiwi demande une instance Kiwi TCMS démarrée, le paquet `tcms-api` (`pip install tcms-api`) et sa configuration dans `~/.tcms.conf`.

## Métriques

Dernier passage de référence :

| Métrique | Valeur |
|---|---|
| Tests générés réussis sur l'application saine | 62/62 |
| Tests valides avant → après l'agent de correction | 59/62 → 62/62 |
| Scripts exécutables dès le premier essai | 23/23 |
| Tests d'interface réussis | 2/2 |
| Couverture du code | 95,7 % |
| Bugs injectés détectés | 6/6 |
| Score de mutation | 86,7 % (72/83) |
| Exigences dont l'acceptation est entièrement couverte | 22/23 |

## Intégration continue

| Workflow | Déclenchement | Rôle |
|---|---|---|
| `ci.yaml` | chaque push et pull request, ou à la main | rejoue les vérifications **sans LLM** et publie le rapport |
| `generate.yaml` | exigences ou prompts modifiés sur `main`, ou à la main | régénère les tests avec le LLM et ouvre une pull request à relire (secret `GROQ_API_KEY`) |

## Tests d'interface

Deux tests Playwright, écrits à la main, dans `tests/ui`. Le pipeline et la CI les lancent : `run_all.py` démarre
l'application sur un port libre, puis l'arrête. Sous Windows, le navigateur est Edge. Sous Linux ou macOS, installer
d'abord Chromium : `python -m playwright install --with-deps chromium`.

Pour voir le navigateur agir, démarrer l'application, puis dans un autre terminal (PowerShell) :

```
$env:BASE_URL = "http://127.0.0.1:8000"
python -m pytest tests/ui -v --base-url http://127.0.0.1:8000 --browser-channel msedge --headed --slowmo 800
Remove-Item Env:BASE_URL
```

Ces tests remettent à zéro les données de l'application visée.

## Organisation

| Dossier | Contenu |
|---|---|
| `sut/` | application testée ; six bugs activables avec la variable `SUT_BUGS` |
| `requirements/` | les 23 exigences |
| `prompts/` | les prompts, et le **journal de prompts** (`*.jsonl` : prompt, réponse, modèle, date) |
| `pipeline/` | génération, agent de correction, export Kiwi, orchestration |
| `tests/` | cas de test, scripts générés, tests d'interface |
| `scripts/` | mutation testing |
| `dashboard/` | interface web locale |
| `reports/` | rapports et métriques |
