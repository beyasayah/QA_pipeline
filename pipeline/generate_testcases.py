import json, sys
from datetime import datetime, timezone
from pathlib import Path

import httpx, yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
SUT_PATH = ROOT / "room-booking-app" / "apptest"

sys.path.insert(0, str(SUT_PATH))

from sut.app.main import app

OLLAMA = "http://localhost:11434"
MODEL = "qwen2.5:7b"          # changez ici
LOG = ROOT / "prompts" / "prompt_log.jsonl"
OUT = ROOT / "tests" / "testcases.json"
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
    "properties": {"testcases": {"type": "array", "minItems": 1, "maxItems": 6, "items": CASE}},
}
SYSTEM = "Tu réponds uniquement par du JSON conforme au schéma demandé."


def log(**fields):
    LOG.parent.mkdir(exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ask(prompt: str) -> str:
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=900, json={
        "model": MODEL, "stream": False, "format": SCHEMA,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "options": {"temperature": 0, "seed": 42, "num_ctx": 16384},
    })
    r.raise_for_status()
    return r.json()["message"]["content"]


'''
génère des cas de test pour chaque exigence en utilisant l'IA Ollama.
'''
def cases_for(req: dict, template: str, openapi: str) -> list[dict]:
    base = (template
            .replace("{{requirement}}", yaml.safe_dump(req, allow_unicode=True, sort_keys=False))
            .replace("{{openapi}}", openapi))
    prompt = base
    for attempt in range(MAX_REPAIRS + 1):
        answer = ask(prompt)
        try:
            data = json.loads(answer)
            errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)][:5]
        except json.JSONDecodeError as e:
            data, errors = None, [f"JSON invalide : {e}"]
        log(step="generate_testcases", model=MODEL, req_id=req["id"], attempt=attempt,
            prompt=prompt, response=answer, errors=errors)
        if not errors:
            return data["testcases"]
        prompt = base + "\n\nTa réponse précédente est invalide :\n- " + "\n- ".join(errors)
    sys.exit(f"{req['id']} : échec après {MAX_REPAIRS} réparations")


def main():
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    template = (ROOT / "prompts" / "01_generate_testcases.md").read_text(encoding="utf-8")
    openapi = json.dumps(app.openapi(), ensure_ascii=False, separators=(",", ":"))

    all_cases, n = [], 0
    for req in reqs:
        shown = {k: v for k, v in req.items() if k != "bug"}   # ne pas révéler les bugs à l'IA
        for case in cases_for(shown, template, openapi):
            n += 1
            all_cases.append({"id": f"TC-{n:03d}", "req_id": req["id"], **case})
        print(f"{req['id']} : OK")

    OUT.write_text(json.dumps(all_cases, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(all_cases)} cas de test écrits dans {OUT}")


if __name__ == "__main__":
    main()