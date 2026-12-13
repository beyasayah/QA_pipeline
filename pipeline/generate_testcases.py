import hashlib, json, re, sys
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
STATE = ROOT / "tests" / "testcases_state.json"  # cas par exigence + empreinte : reprise et incrémental
QUOTA_EXIT = 75   # code de sortie « quota épuisé, relancer plus tard » (lu par run_all.py)
MAX_REPAIRS = 2

CASE = {
    "type": "object",
    "required": ["title", "covers", "type", "preconditions", "steps", "expected"],
    "properties": {
        "title": {"type": "string", "minLength": 5},
        "covers": {"type": "string", "minLength": 3},   # fragment de l'acceptation vérifié par le cas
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
    "properties": {"testcases": {"type": "array", "minItems": 2, "maxItems": 6, "items": CASE}},
}

# Vérifications du CONTENU (le schéma ne vérifie que la forme) : renvoyées au LLM pour réparation.
ABSOLUTE_DATE = re.compile(r"\b20\d\d-\d\d-\d\d")
NUMERIC_ID = re.compile(
    r"X-User-Id\W{0,4}(\d+)"                         # X-User-Id: 1, "X-User-Id": 1
    r"|\b(?:room_id|user_id|booking_id|id)\W{1,4}(\d+)"  # "room_id": 1, room_id=1
    r"|/(?:users|rooms|bookings)/(\d+)", re.I)       # GET /users/1
NOW = re.compile(r"\b(maintenant|aujourd'hui|now|today)\b", re.I)
HTTP_CODE = re.compile(r"\b([1-5]\d\d)\b")
LITERAL = re.compile(r'"([^"]+)"|(?<![\w.])(-?\d+)(?!\d)')   # "abc", 501, -1, 4 (de « 4 h 01 »)


def acceptance_gaps(acceptance: str, cases: list[dict]) -> list[str]:
    """Valeurs et codes cités dans le critère d'acceptation qu'aucun cas ne teste.

    Ex. « capacity 0, -1 ou 501 renvoie 422 » : 0, -1, 501 et 422 doivent apparaître dans les cas.
    Le champ "covers" est ignoré : il recopie l'acceptation, ce qui ne prouve pas que la valeur est testée.
    """
    tested = [{k: v for k, v in c.items() if k != "covers"} for c in cases]
    text = json.dumps(tested, ensure_ascii=False).replace('\\"', '"')
    gaps = []
    for quoted, number in LITERAL.findall(acceptance):
        if number:
            # (?<!(?<!\w)-) : le 1 de « -1 » ne compte pas pour 1, mais le 500 de « 1-500 » compte pour 500
            found = re.search(rf"(?<![\w.])(?<!(?<!\w)-){re.escape(number)}(?!\d)", text)
        else:
            found = quoted in text
        if not found and (quoted or number) not in gaps:
            gaps.append(quoted or number)
    return gaps


def content_errors(cases: list[dict], acceptance: str = "") -> list[str]:
    errors = [f"l'acceptation cite {g!r} mais aucun cas ne le teste : ajoute un cas pour cette valeur"
              for g in acceptance_gaps(acceptance, cases)]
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
                errors = content_errors(best, req.get("acceptance", ""))[:8]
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


def req_hash(req: dict, template: str) -> str:
    """Empreinte d'une exigence (sans le champ bug) et du prompt : si l'une change, ses cas sont régénérés."""
    data = json.dumps(req, sort_keys=True, ensure_ascii=False) + template
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def load_state(reqs: list[dict], template: str) -> dict:
    """État par exigence : {req_id: {"hash", "model", "cases" (avec leurs ids TC-xxx)}}.

    Premier lancement avec un testcases.json existant : on l'adopte tel quel (considéré à jour).
    """
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    if not OUT.exists():
        return {}
    cases = json.loads(OUT.read_text(encoding="utf-8"))
    state = {}
    for req in reqs:
        mine = [c for c in cases if c["req_id"] == req["id"]]
        if mine:
            state[req["id"]] = {"hash": req_hash(shown(req), template), "model": "existant (avant suivi)",
                                "cases": mine}
    print(f"Adoption de {OUT.name} existant : {len(state)} exigence(s) considérée(s) à jour")
    return state


def shown(req: dict) -> dict:
    return {k: v for k, v in req.items() if k != "bug"}   # ne pas révéler les bugs à l'IA


def assign_ids(req_id: str, cases: list[dict], old: list[dict], state: dict) -> list[dict]:
    """Ids stables : l'exigence réutilise ses anciens ids, les cas en plus prennent des ids neufs.

    Les ids des autres exigences ne bougent donc jamais, et leurs scripts (étape 2) non plus.
    """
    free = sorted(c["id"] for c in old)
    used = {c["id"] for e in state.values() for c in e["cases"]}
    nxt = max((int(i.split("-")[1]) for i in used), default=0) + 1
    out = []
    for case in cases:
        case = {k: v for k, v in case.items() if k not in ("id", "req_id")}  # ceux du LLM sont ignorés
        if free:
            tc_id = free.pop(0)
        else:
            tc_id, nxt = f"TC-{nxt:03d}", nxt + 1
        out.append({"id": tc_id, "req_id": req_id, **case})
    return out


def main():
    """Génère les cas de test des exigences nouvelles ou modifiées (les autres sont gardées).

    python pipeline/generate_testcases.py              exigences nouvelles ou modifiées
    python pipeline/generate_testcases.py REQ-003      force cette exigence
    python pipeline/generate_testcases.py --all        tout régénérer
    """
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    template = (ROOT / "prompts" / "01_generate_testcases.md").read_text(encoding="utf-8")
    openapi = llm.compact_openapi(app.openapi())

    args = sys.argv[1:]
    force_all = "--all" in args
    forced = {a for a in args if a != "--all"}
    unknown = forced - {r["id"] for r in reqs}
    if unknown:
        sys.exit(f"Exigence(s) inconnue(s) : {sorted(unknown)}")

    # toutes les exigences en contexte (id, titre, acceptation), sans les bugs
    context = "\n".join(f"- {r['id']} {r['title']} : {r['acceptance']}" for r in reqs)

    state = load_state(reqs, template)
    state = {k: v for k, v in state.items() if k in {r["id"] for r in reqs}}  # exigences supprimées

    def save():
        STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    redone = []
    for req in reqs:
        entry = state.get(req["id"])
        if entry and entry["hash"] == req_hash(shown(req), template) and not force_all and req["id"] not in forced:
            continue                                     # inchangée : cas gardés, ids gardés
        try:
            cases = cases_for(shown(req), template, openapi, context)
        except llm.RateLimited as e:
            save()
            print(f"{req['id']} : {e}")
            sys.exit(QUOTA_EXIT)
        old = entry["cases"] if entry else []
        state[req["id"]] = {"hash": req_hash(shown(req), template), "model": MODEL,
                            "gaps": acceptance_gaps(req["acceptance"], cases),   # pour le rapport
                            "cases": assign_ids(req["id"], cases, old, state)}
        save()
        redone.append(req["id"])
        print(f"{req['id']} : OK")

    save()
    all_cases = [c for req in reqs for c in state.get(req["id"], {}).get("cases", [])]
    OUT.write_text(json.dumps(all_cases, indent=2, ensure_ascii=False), encoding="utf-8")
    models = sorted({state[r]["model"] for r in state})
    print(f"{len(all_cases)} cas de test dans {OUT.name} : {len(redone)} exigence(s) (re)générée(s)"
          f"{' ' + ', '.join(redone) if redone else ''}, {len(reqs) - len(redone)} inchangée(s) "
          f"(modèle(s) : {', '.join(models)})")


if __name__ == "__main__":
    main()