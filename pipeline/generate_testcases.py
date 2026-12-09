import json, re, sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # le dossier qui CONTIENT sut/, pas sut/ lui-même

from sut.app.main import app
import llm                    # fournisseur et modèle : voir .env (LLM_PROVIDER, GROQ_MODEL...)

MODEL = f"{llm.PROVIDER}:{llm.MODEL}"
LOG = ROOT / "prompts" / "prompt_log.jsonl"
OUT = ROOT / "tests" / "testcases.json"
PARTIAL = ROOT / "tests" / "testcases.partial.json"  # progression, supprimé à la fin
MAX_REPAIRS = 2

CASE = {
    "type": "object",
    "required": ["title", "type", "preconditions", "steps", "expected"],
    "properties": {
        "title": {"type": "string", "minLength": 5},
        "type": {"enum": ["nominal", "limite", "negatif"]},
        "preconditions": {"type": "array", "items": {"type": "string"}},
        "steps": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "expected": {"type": "string", "minLength": 3},
    },

}
"""
{
  "title": "Réservation de 4 h exactement acceptée",
  "type": "limite",
  "preconditions": ["Un utilisateur et une salle existent"],
  "steps": ["POST /bookings avec end = start + 4 h"],
  "expected": "201 et la réservation est créée"
}
"""
SCHEMA = {  # objet englobant : plus fiable qu'un tableau à la racine
    "type": "object", "required": ["testcases"],
    "properties": {"testcases": {"type": "array", "minItems": 2, "maxItems": 4, "items": CASE}},
}

# Vérifications du CONTENU (le schéma ne vérifie que la forme) : renvoyées au LLM pour réparation.
ABSOLUTE_DATE = re.compile(r"\b20\d\d-\d\d-\d\d")
NUMERIC_ID = re.compile(
    r"X-User-Id\W{0,4}(\d+)"                         # X-User-Id: 1, "X-User-Id": 1
    r"|\b(?:room_id|user_id|booking_id|id)\W{1,4}(\d+)"  # "room_id": 1, room_id=1
    r"|/(?:users|rooms|bookings)/(\d+)", re.I)       # GET /users/1
NOW = re.compile(r"\b(maintenant|aujourd'hui|now|today)\b", re.I)
HTTP_CODE = re.compile(r"\b([1-5]\d\d)\b")


def content_errors(cases: list[dict]) -> list[str]:
    errors = []
    for i, c in enumerate(cases, 1):
        text = json.dumps(c, ensure_ascii=False).replace('\\"', '"')
        if ABSOLUTE_DATE.search(text):
            errors.append(f"cas {i} : date absolue interdite, utilise T, T + 4 h…")
        if NOW.search(text):
            errors.append(f"cas {i} : pas de date « maintenant » ou « aujourd'hui », utilise T")
        ids = {n for m in NUMERIC_ID.finditer(text) for n in m.groups() if n and n != "9999"}
        if ids:
            errors.append(f"cas {i} : id numérique {sorted(ids)} interdit, écris {{alice.id}}, {{S1.id}}… "
                          "(seul 9999 est permis, pour un objet inexistant)")
        codes = HTTP_CODE.findall(c["expected"])
        if not codes:
            errors.append(f"cas {i} : expected doit donner le code HTTP")
        elif c["type"] == "negatif" and not codes[0].startswith("4"):
            errors.append(f"cas {i} : un cas negatif attend un code 4xx")
        elif c["type"] == "nominal" and not codes[0].startswith("2"):
            errors.append(f"cas {i} : un cas nominal attend un code 2xx (sinon type negatif)")
    return errors
SYSTEM = "Tu réponds uniquement par du JSON conforme au schéma demandé."


def log(**fields):
    LOG.parent.mkdir(exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ask(prompt: str, attempt: int = 0) -> str:
    # 1er essai déterministe ; en cas d'échec, seed et température changent (voir llm.py)
    return llm.ask([{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": prompt}], schema=SCHEMA, attempt=attempt)


'''
génère des cas de test pour chaque exigence avec le LLM (Groq ou Ollama).
'''
def cases_for(req: dict, template: str, openapi: str, context: str) -> list[dict]:
    base = (template
            .replace("{{all_requirements}}", context)
            .replace("{{requirement}}", yaml.safe_dump(req, allow_unicode=True, sort_keys=False))
            .replace("{{openapi}}", openapi))
    prompt = base
    best = None  # dernière réponse de forme valide, gardée si le fond reste imparfait
    for attempt in range(MAX_REPAIRS + 1):
        try:
            answer = ask(prompt, attempt)
        except llm.RateLimited:    # quota épuisé : réessayer ne sert à rien
            raise
        except llm.LLMError as e:  # erreur serveur : on réessaie avec le même prompt
            log(step="generate_testcases", model=MODEL, req_id=req["id"], attempt=attempt,
                prompt=prompt, response=None, errors=[str(e)])
            print(f"{req['id']} : essai {attempt} échoué ({e}), nouvel essai")
            continue
        try:
            data = json.loads(answer)
            errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)][:5]
            if not errors:
                best = data["testcases"]
                errors = content_errors(best)[:8]
        except json.JSONDecodeError as e:
            data, errors = None, [f"JSON invalide : {e}"]
        log(step="generate_testcases", model=MODEL, req_id=req["id"], attempt=attempt,
            prompt=prompt, response=answer, errors=errors)
        if not errors:
            return best
        print(f"{req['id']} : essai {attempt}, {len(errors)} problème(s), réparation")
        prompt = base + "\n\nTa réponse précédente est invalide :\n- " + "\n- ".join(errors)
    if best is not None:  # forme valide mais fond imparfait : on garde, à relire
        print(f"{req['id']} : ATTENTION, problèmes restants (voir prompt_log.jsonl), cas gardés")
        return best
    sys.exit(f"{req['id']} : échec après {MAX_REPAIRS} réparations")


def main():
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    #list of dict
    template = (ROOT / "prompts" / "01_generate_testcases.md").read_text(encoding="utf-8")
    openapi = llm.compact_openapi(app.openapi())

    # toutes les exigences en contexte (id, titre, acceptation), sans les bugs
    context = "\n".join(f"- {r['id']} {r['title']} : {r['acceptance']}" for r in reqs)

    # reprise : les exigences déjà générées lors d'un essai interrompu sont conservées
    done = json.loads(PARTIAL.read_text(encoding="utf-8")) if PARTIAL.exists() else {}
    if done:
        print(f"Reprise : {len(done)} exigence(s) déjà générée(s) ({PARTIAL.name})")

    for req in reqs:
        if req["id"] in done:
            continue
        shown = {k: v for k, v in req.items() if k != "bug"}   # ne pas révéler les bugs à l'IA
        try:
            done[req["id"]] = {"model": MODEL, "cases": cases_for(shown, template, openapi, context)}
        except llm.RateLimited as e:
            sys.exit(f"{req['id']} : {e}")
        PARTIAL.write_text(json.dumps(done, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{req['id']} : OK")

    # numérotation globale par le script : l'id et le req_id du LLM sont ignorés
    all_cases, n = [], 0
    for req in reqs:
        for case in done[req["id"]]["cases"]:
            n += 1
            case = {k: v for k, v in case.items() if k not in ("id", "req_id")}
            all_cases.append({"id": f"TC-{n:03d}", "req_id": req["id"], **case})

    OUT.write_text(json.dumps(all_cases, indent=2, ensure_ascii=False), encoding="utf-8")
    PARTIAL.unlink()
    models = sorted({d["model"] for d in done.values()})
    print(f"{len(all_cases)} cas de test écrits dans {OUT} (modèle(s) : {', '.join(models)})")


if __name__ == "__main__":
    main()