import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
fixtures = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")

from sut.app.main import app
import llm               # fournisseur et modèle : voir .env (LLM_PROVIDER, GROQ_MODEL...)
import repair_tests      # agent de correction (exécution sur le SUT sans bug)
from repair_tests import collect_ok, extract_code

MODEL = f"{llm.PROVIDER}:{llm.MODEL}"
LOG = ROOT / "prompts" / "prompt2_log.jsonl"
OUT_DIR = ROOT / "tests" / "generated" / "api"
PROGRESS = ROOT / "reports" / "scripts_progress.json"   # reprise après un arrêt (quota…)
MAX_REPAIRS = 2


def log(**fields):
    LOG.parent.mkdir(exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ask(prompt: str) -> str:
    return llm.ask([{"role": "user", "content": prompt}])


TEMPLATE = (ROOT / "prompts" / "02_generate_api_tests.md").read_text(encoding="utf-8")


def fingerprint(tcs: list[dict]) -> str:
    """Empreinte des cas de test d'une exigence et du prompt 2 : si l'un change, le script est régénéré."""
    data = json.dumps(tcs, sort_keys=True, ensure_ascii=False) + TEMPLATE
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def generate(req_id: str, tcs: list[dict], template: str, openapi: str, path: Path) -> dict:
    """Étape 2 : le LLM écrit le fichier, réparé jusqu'à ce que pytest arrive à le charger."""
    base = (template.replace("{{req_id}}", req_id)
            .replace("{{req_id_lower}}", req_id.lower().replace("-", ""))
            .replace("{{testcases}}", json.dumps(tcs, ensure_ascii=False, indent=1))
            .replace("{{fixtures}}", fixtures)
            .replace("{{openapi}}", openapi))
    prompt, ok = base, False
    for attempt in range(MAX_REPAIRS + 1):
        try:
            answer = ask(prompt)
        except llm.RateLimited:
            raise
        except llm.LLMError as e:              # erreur serveur : on réessaie
            print(f"{req_id} : essai {attempt + 1} échoué ({e})")
            continue
        code = extract_code(answer)
        path.write_text(code, encoding="utf-8")
        ok, output = collect_ok(path)
        log(step="generate_script", model=MODEL, req_id=req_id, attempt=attempt,
            prompt=prompt, response=answer, collect_ok=ok)
        if ok:
            break
        prompt = (base + f"\n\nTon fichier précédent :\n{code}\n\nIl échoue à la collecte pytest :\n"
                  f"{output}\nCorrige et renvoie le fichier complet.")
    broken = path.with_suffix(".py.broken")
    broken.unlink(missing_ok=True)
    if not ok and path.exists():
        path.rename(broken)                     # ne bloque pas pytest
    print(f"{req_id} : {'OK' if ok else 'ÉCHEC'} (essai {attempt + 1})")
    return {"model": MODEL, "collect_ok": ok, "attempts": attempt + 1}


def main():
    """Pour chaque exigence : génération du script (étape 2), puis agent de correction.

    La progression est enregistrée après chaque étape dans reports/scripts_progress.json :
    une relance reprend où elle s'est arrêtée. Une exigence est refaite si ses cas de test
    ont changé, ou si elle est nommée : python pipeline/generate_scripts.py REQ-003 REQ-015
    """
    reqs, by_req, context = repair_tests.load_inputs()   # exigences, cas par exigence, contexte
    template = TEMPLATE
    openapi = llm.compact_openapi(app.openapi())
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    forced = set(sys.argv[1:])
    unknown = forced - set(by_req)
    if unknown:
        sys.exit(f"Exigence(s) inconnue(s) : {sorted(unknown)}")
    progress = json.loads(PROGRESS.read_text(encoding="utf-8")) if PROGRESS.exists() else {}
    progress = {k: v for k, v in progress.items() if k in by_req}   # exigences supprimées

    def save():
        PROGRESS.parent.mkdir(exist_ok=True)
        PROGRESS.write_text(json.dumps(progress, indent=2, ensure_ascii=False), encoding="utf-8")

    stopped = False
    try:
        for req_id, tcs in sorted(by_req.items()):
            path = OUT_DIR / f"test_{req_id.lower().replace('-', '_')}.py"
            entry = progress.get(req_id)
            if (forced and req_id not in forced) or (
                    not forced and entry and entry["hash"] == fingerprint(tcs) and "repair" in entry):
                continue                                         # déjà fait, ou non demandé
            if not entry or entry["hash"] != fingerprint(tcs) or req_id in forced or not path.exists():
                entry = progress[req_id] = {"hash": fingerprint(tcs),
                                            **generate(req_id, tcs, template, openapi, path)}
                save()
            else:
                print(f"{req_id} : script déjà généré, reprise à la correction")
            # agent de correction : exécution sur le SUT sans bug, correction des tests en échec
            entry["repair"] = (repair_tests.repair(reqs[req_id], tcs, path, context)
                               if entry["collect_ok"] else None)
            save()
            if entry["repair"]:
                repair_tests.print_report(entry["repair"])
    except llm.RateLimited as e:
        print(f"\nArrêt : {e}")
        print("Relancez la même commande pour reprendre (progression dans reports/scripts_progress.json).")
        stopped = True

    # métriques sur l'ensemble des exigences traitées jusqu'ici
    done = [progress[r] for r in sorted(progress) if "repair" in progress[r]]
    total = len(done)
    first_try = sum(e["collect_ok"] and e["attempts"] == 1 for e in done)
    final = sum(e["collect_ok"] for e in done)
    rates = {"model": sorted({e["model"] for e in done}),
             "scripts": total, "scripts_expected": len(by_req),
             "executable_first_try": first_try, "executable_final": final,
             "rate_first_try": round(first_try / max(total, 1), 3),
             "rate_final": round(final / max(total, 1), 3)}
    repairs = [e["repair"] for e in done if e["repair"]]
    print(json.dumps(repair_tests.write_reports(repairs, rates), indent=2, ensure_ascii=False))
    if stopped:
        sys.exit(75)   # quota épuisé : run_all.py s'arrête et propose de relancer


if __name__ == "__main__":
    main()