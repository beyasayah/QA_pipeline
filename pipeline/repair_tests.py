"""Agent de correction : exécute les tests générés sur le SUT SANS bug et fait corriger
par le LLM ceux qui échouent.

Le SUT sans bug sert de référence : un test qui y échoue contient une erreur. Pour chaque
test en échec, le LLM rend un verdict :
  - "script"      : le code traduit mal le cas de test → il le corrige ;
  - "cas_de_test" : le cas de test (étape 1) est faux → il est seulement signalé.

Garde-fous vérifiés par le code (pas par le LLM) : mêmes fonctions de test, codes HTTP
attendus conservés, pas de skip/xfail, fichier toujours collectable, pas plus d'échecs qu'avant.

Utilisation seule, sur les tests déjà générés :
    python pipeline/repair_tests.py            # toutes les exigences
    python pipeline/repair_tests.py REQ-015    # une seule
Elle est aussi appelée par generate_scripts.py après chaque fichier généré.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llm

MODEL = f"{llm.PROVIDER}:{llm.MODEL}"
LOG = ROOT / "prompts" / "repair_log.jsonl"
TEMPLATE = ROOT / "prompts" / "03_repair_tests.md"
OUT_DIR = ROOT / "tests" / "generated" / "api"
REPORTS = ROOT / "reports"
MAX_FIX = 2                 # tours de correction par fichier
MAX_TRACE = 1200            # caractères de trace gardés par test en échec

SCHEMA = {
    "type": "object", "required": ["diagnostics", "code"],
    "properties": {
        "diagnostics": {"type": "array", "items": {
            "type": "object", "required": ["test", "verdict", "explication"],
            "properties": {"test": {"type": "string"},
                           "verdict": {"enum": ["script", "cas_de_test"]},
                           "explication": {"type": "string"}}}},
        "code": {"type": "string", "minLength": 20},
    },
}
SYSTEM = "Tu réponds uniquement par du JSON conforme au schéma demandé."
"""
{
  "diagnostics": [
    {"test": "test_req020_tc053_refus_de_la_4e_reservation",
     "verdict": "script",
     "explication": "création d'un admin via make_user provoque un conflit d'email."}
  ],
  "code": "from tests.conftest import future\n..."
}
"""


# ----------------------------------------------------------------- outils pytest
def extract_code(text: str) -> str:
    """Retire les balises ``` éventuelles autour du code renvoyé par le LLM."""
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def _env() -> dict:
    """Environnement de référence : SUT en mémoire, sans bug injecté."""
    env = os.environ.copy() #copie les variables d'environnement existantes
    env.pop("SUT_BUGS", None) #retire la variable d'environnement SUT_BUGS si elle existe
    env.pop("BASE_URL", None) #retire la variable d'environnement BASE_URL si elle existe
    return env


def collect_ok(path: Path) -> tuple[bool, str]:
    """pytest arrive-t-il à charger le fichier et à y trouver au moins un test ?"""
    p = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", str(path)],
                       capture_output=True, text=True, cwd=ROOT, env=_env())
    return p.returncode == 0, (p.stdout + p.stderr)[-2000:]

#lance pytest
#test reussi,test en echec.
def run_tests(path: Path) -> tuple[list[str], dict[str, str]]:
    """Exécute le fichier sur le SUT sans bug. Renvoie (tests réussis, {test en échec: trace})."""
    fd, xml_path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        subprocess.run([sys.executable, "-m", "pytest", str(path), "-q", "-p", "no:cacheprovider",
                        "--tb=short", f"--junitxml={xml_path}"],
                       capture_output=True, text=True, cwd=ROOT, env=_env(), timeout=300)
        passed, failed = [], {}
        for case in ET.parse(xml_path).getroot().iter("testcase"):
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            if problem is None:
                if case.find("skipped") is None:
                    passed.append(case.get("name"))
                continue
            trace = (problem.get("message", "") + "\n" + (problem.text or "")).strip()
            failed[case.get("name")] = trace[-MAX_TRACE:]
        return passed, failed
    except (ET.ParseError, subprocess.TimeoutExpired) as e:
        return [], {"<pytest>": f"exécution impossible : {e}"}
    finally:
        os.unlink(xml_path)


# ------------------------------------------------------------------ garde-fous
#enregistre le statuts http attendu pour chaque test (llm ne doit pas les modifier)
def expected_codes(code: str) -> dict[str, list[int]] | None:
    """Pour chaque fonction test_*, les codes HTTP comparés à status_code (None si syntaxe invalide)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            codes = []
            for cmp in ast.walk(node):
                if isinstance(cmp, ast.Compare) and "status_code" in ast.unparse(cmp):
                    codes += [c.value for c in [cmp.left, *cmp.comparators]
                              if isinstance(c, ast.Constant) and isinstance(c.value, int)
                              and 100 <= c.value <= 599]
            out[node.name] = codes
    return out


def guard_errors(old: str, new: str) -> list[str]:
    #compare ancien fichier par nouveau fichier du llm
    #decide de refuser ou accepter la correction selon les critères de garde-fous
    #python valide, fonctions de test conservées, codes HTTP attendus conservés, pas de skip/xfail
    """Raisons de refuser la correction (liste vide = correction acceptable)."""
    before, after = expected_codes(old), expected_codes(new)
    if after is None:
        return ["le fichier corrigé n'est pas du Python valide"]
    errors = []
    if before is not None:
        if set(before) != set(after):
            errors.append("fonctions de test supprimées, ajoutées ou renommées : "
                          f"{sorted(set(before) ^ set(after))}")
        for name in set(before) & set(after):
            lost = Counter(before[name]) - Counter(after[name])
            if lost:
                errors.append(f"{name} : code HTTP attendu modifié ou supprimé ({sorted(lost.elements())})")
    pattern = re.compile(r"\b(skip|skipif|xfail)\b")
    if len(pattern.findall(new)) > len(pattern.findall(old)):
        errors.append("skip/xfail interdit")
    return errors


# ------------------------------------------------------------------ l'agent
def log(**fields):
    LOG.parent.mkdir(exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _format_failures(failed: dict[str, str]) -> str: #met les erreurs de pytest dans un text pour llm
    return "\n\n".join(f"--- {name}\n{trace}" for name, trace in failed.items())[:6000]


def repair(req: dict, tcs: list[dict], path: Path, context: str) -> dict:
    """Exécute le fichier, puis le fait corriger tant qu'il reste des échecs (MAX_FIX tours)."""
    template = TEMPLATE.read_text(encoding="utf-8")
    fixtures = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    code = path.read_text(encoding="utf-8")
    passed, failed = run_tests(path)
    report = {"req_id": req["id"], "tests": len(passed) + len(failed),
              "pass_before": len(passed), "rounds": []}
    diagnostics, feedback = {}, ""

    for rnd in range(1, MAX_FIX + 1):
        if not failed:
            break
        prompt = (template
                  .replace("{{requirement}}", yaml.safe_dump(req, allow_unicode=True, sort_keys=False))
                  .replace("{{all_requirements}}", context)
                  .replace("{{testcases}}", json.dumps(tcs, ensure_ascii=False, indent=1))
                  .replace("{{fixtures}}", fixtures)
                  .replace("{{code}}", code)
                  .replace("{{failures}}", _format_failures(failed))
                  .replace("{{feedback}}", feedback))
        entry = {"round": rnd, "failing": sorted(failed)}
        try:
            answer = llm.ask([{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": prompt}], schema=SCHEMA, attempt=rnd - 1)
        except llm.RateLimited:
            raise
        except llm.LLMError as e:
            entry["rejected"] = [f"erreur du fournisseur : {e}"]
            report["rounds"].append(entry)
            log(req_id=req["id"], model=MODEL, round=rnd, prompt=prompt, response=None, errors=entry["rejected"])
            continue

        try:
            data = json.loads(answer)
            problems = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)][:3]
        except json.JSONDecodeError as e:
            data, problems = None, [f"JSON invalide : {e}"]
        if not problems:
            for d in data["diagnostics"]:
                diagnostics[d["test"]] = {"verdict": d["verdict"], "explication": d["explication"]}
            entry["diagnostics"] = data["diagnostics"]
            new = extract_code(data["code"])
            problems = guard_errors(code, new)
            if not problems:
                path.write_text(new, encoding="utf-8")
                ok, out = collect_ok(path)
                if not ok:
                    problems = ["le fichier corrigé ne se charge plus dans pytest :\n" + out[-800:]]
            if not problems:
                new_passed, new_failed = run_tests(path)
                if len(new_failed) > len(failed):
                    problems = [f"la correction augmente les échecs ({len(failed)} → {len(new_failed)})"]
                else:
                    code, passed, failed = new, new_passed, new_failed
                    entry["failing_after"] = sorted(failed)
        if problems:
            path.write_text(code, encoding="utf-8")       # on garde la dernière bonne version
            entry["rejected"] = problems
            feedback = ("\nTa correction précédente a été REFUSÉE :\n- " + "\n- ".join(problems)
                        + "\nRespecte les interdictions.\n")
        else:
            feedback = ""
        report["rounds"].append(entry)
        log(req_id=req["id"], model=MODEL, round=rnd, prompt=prompt, response=answer,
            errors=entry.get("rejected", []))

    report["pass_after"] = len(passed)
    report["still_failing"] = [
        {"test": name, **diagnostics.get(name, {"verdict": "inconnu", "explication": ""}),
         "trace": trace[-300:]}
        for name, trace in failed.items()]
    return report


# ------------------------------------------------------------------ rapports
def summarize(reports: list[dict]) -> dict:
    failing = [f for r in reports for f in r["still_failing"]]
    verdicts = Counter(f["verdict"] for f in failing)
    return {"repair_model": MODEL,
            "tests_total": sum(r["tests"] for r in reports),
            "tests_pass_before_repair": sum(r["pass_before"] for r in reports),
            "tests_pass_after_repair": sum(r["pass_after"] for r in reports),
            "tests_still_failing": len(failing),
            "failures_script": verdicts["script"],
            "failures_testcase": verdicts["cas_de_test"],
            "failures_unknown": verdicts["inconnu"],
            "repair_rounds": sum(len(r["rounds"]) for r in reports),
            "repairs_rejected": sum("rejected" in x for r in reports for x in r["rounds"])}


def write_reports(reports: list[dict], extra: dict | None = None) -> dict:
    """Écrit reports/repair_report.json et complète reports/scripts_metrics.json."""
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "repair_report.json").write_text(
        json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
    metrics_path = REPORTS / "scripts_metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    metrics.update(extra or {})
    metrics.update(summarize(reports))
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    return metrics


def load_inputs() -> tuple[dict, dict, str]:
    """(exigences par id, cas de test par exigence, résumé de toutes les exigences)."""
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    context = "\n".join(f"- {r['id']} {r['title']} : {r['acceptance']}" for r in reqs)
    by_req = defaultdict(list)
    for tc in json.loads((ROOT / "tests" / "testcases.json").read_text(encoding="utf-8")):
        by_req[tc["req_id"]].append(tc)
    shown = {r["id"]: {k: v for k, v in r.items() if k != "bug"} for r in reqs}   # bugs cachés
    return shown, by_req, context


def print_report(r: dict) -> None:
    rejected = sum("rejected" in x for x in r["rounds"])
    print(f"{r['req_id']} : {r['pass_before']}/{r['tests']} → {r['pass_after']}/{r['tests']} réussis"
          + (f" ({len(r['rounds'])} correction(s), {rejected} refusée(s))" if r["rounds"] else ""))
    for f in r["still_failing"]:
        print(f"    reste en échec : {f['test']} [{f['verdict']}] {f['explication']}")


def main():
    reqs, by_req, context = load_inputs()
    wanted = set(sys.argv[1:]) or set(by_req)
    reports = []
    for req_id in sorted(wanted):
        path = OUT_DIR / f"test_{req_id.lower().replace('-', '_')}.py"
        if not path.exists():
            print(f"{req_id} : pas de fichier {path.name}, ignoré")
            continue
        try:
            reports.append(repair(reqs[req_id], by_req[req_id], path, context))
        except llm.RateLimited as e:
            print(f"{req_id} : {e}")
            break
        print_report(reports[-1])
    print(json.dumps(write_reports(reports), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
