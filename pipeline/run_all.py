"""Pipeline QA complet en une commande.

    python pipeline/run_all.py                    tout : génération, tests, bugs, mutation, rapport
    python pipeline/run_all.py --skip-generation  sans LLM : vérifie les tests déjà générés
    python pipeline/run_all.py --no-mutation      sans mutation testing (le plus long)
    python pipeline/run_all.py --no-ui            sans les tests d'interface (Playwright)
    python pipeline/run_all.py --kiwi             exporte aussi les cas de test vers Kiwi TCMS

Étapes :
  1. exigences -> cas de test        (generate_testcases.py, seulement les exigences modifiées)
  2. cas de test -> scripts + correction (generate_scripts.py, seulement les cas modifiés)
  3. tests sur l'application saine, avec couverture
  4. détection de chaque bug injecté (champ `bug` de requirements.yaml)
  5. mutation testing
  6. export Kiwi (option)
  7. tests d'interface : démarre l'application et lance tests/ui (Playwright)
  8. rapport : reports/summary.md (+ reports/summary.json)

Quota LLM épuisé : arrêt avec le code 75 ; relancer la même commande reprend où on en était.
"""
import argparse
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
PY = sys.executable
QUOTA_EXIT = 75
TESTS = "tests/generated"
UI_TESTS = "tests/ui"


def banner(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}", flush=True)


def env_for(bug: str | None = None) -> dict:
    """Environnement des tests : SUT en mémoire (pas de BASE_URL), avec au plus un bug actif."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.pop("BASE_URL", None)
    env.pop("SUT_BUGS", None)
    if bug:
        env["SUT_BUGS"] = bug
    return env


def run(cmd: list[str], env: dict | None = None, quiet: bool = False) -> int:
    out = subprocess.DEVNULL if quiet else None
    return subprocess.run(cmd, cwd=ROOT, env=env or env_for(), stdout=out, stderr=out).returncode


def junit(path: Path) -> dict:
    """Résultats d'un rapport JUnit : totaux et noms des tests en échec."""
    root = ET.parse(path).getroot()
    failed, total, skipped = [], 0, 0
    for case in root.iter("testcase"):
        total += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(f"{case.get('classname', '').split('.')[-1]}::{case.get('name')}")
        elif case.find("skipped") is not None:
            skipped += 1
    return {"total": total, "passed": total - len(failed) - skipped, "failed": failed, "skipped": skipped}


def generation_step(script: str, label: str) -> None:
    banner(label)
    rc = run([PY, f"pipeline/{script}"])
    if rc == QUOTA_EXIT:
        print("\nQuota LLM épuisé. Le travail fait est conservé : relancez la même commande plus tard,")
        print("ou changez de modèle dans .env (GROQ_MODEL / LLM_PROVIDER) puis relancez.")
        sys.exit(QUOTA_EXIT)
    if rc:
        sys.exit(f"Échec de {script} (code {rc})")


def tests_step() -> dict:
    banner("3. Tests sur l'application saine")
    xml, cov = REPORTS / "junit.xml", REPORTS / "coverage.json"
    run([PY, "-m", "pytest", TESTS, "-q", f"--junitxml={xml}", "--cov=sut",
         "--cov-report=term", f"--cov-report=json:{cov}"])
    result = junit(xml)
    result["coverage"] = round(json.loads(cov.read_text())["totals"]["percent_covered"], 1)
    return result


def bugs_step() -> list[dict]:
    banner("4. Détection des bugs injectés")
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for req in (r for r in reqs if r.get("bug")):
            xml = Path(tmp) / f"{req['bug']}.xml"
            run([PY, "-m", "pytest", TESTS, "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"],
                env=env_for(req["bug"]), quiet=True)
            failed = junit(xml)["failed"]
            mark = req["id"].lower().replace("-", "_")
            by_target = [t for t in failed if mark in t]   # échecs dans les tests de l'exigence visée
            results.append({"bug": req["bug"], "req_id": req["id"], "detected": bool(failed),
                            "failed_tests": len(failed), "failed_in_target_req": len(by_target)})
            print(f"{req['bug']:<18} ({req['id']}) : "
                  + (f"détecté ({len(failed)} test(s) en échec, dont {len(by_target)} de {req['id']})"
                     if failed else "NON détecté"))
    return results


def mutation_step() -> dict | None:
    banner("5. Mutation testing")
    if run([PY, "scripts/run_mutation.py"]):
        print("Mutation testing en échec : étape ignorée dans le rapport")
        return None
    m = json.loads((REPORTS / "mutation.json").read_text(encoding="utf-8"))
    m["score"] = round(100 * m["killed"] / max(m["killed"] + m["survived"], 1), 1)
    return m


def kiwi_step() -> bool:
    banner("6. Export vers Kiwi TCMS")
    return run([PY, "pipeline/export_to_kiwi.py"]) == 0


def ui_step() -> dict | None:
    """Tests Playwright sur une application démarrée pour l'occasion, sur un port libre."""
    banner("7. Tests d'interface (Playwright)")
    if importlib.util.find_spec("pytest_playwright") is None:
        print("pytest-playwright absent (pip install -r requirements.txt) : étape ignorée")
        return None
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{s.getsockname()[1]}"
    server = subprocess.Popen([PY, "-m", "uvicorn", "sut.app.main:app", "--port", url.rsplit(":", 1)[1],
                               "--log-level", "warning"], cwd=ROOT, env=env_for())
    try:
        for _ in range(60):
            try:
                httpx.get(f"{url}/health", timeout=1).raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.5)
        else:
            print("L'application n'a pas démarré")
            return {"total": 0, "passed": 0, "failed": ["démarrage de l'application"], "skipped": 0}
        # Windows : Edge, déjà installé ; ailleurs : le Chromium de « playwright install »
        channel = ["--browser-channel", "msedge"] if os.name == "nt" else []
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "ui.xml"
            run([PY, "-m", "pytest", UI_TESTS, "-v", "-p", "no:cacheprovider", "--base-url", url, *channel,
                 f"--junitxml={xml}"], env={**env_for(), "BASE_URL": url})
            result = junit(xml) if xml.exists() else {"total": 0, "passed": 0, "failed": [], "skipped": 0}
        if not result["total"]:
            result["failed"] = ["aucun test d'interface exécuté"]
        return result
    finally:
        server.terminate()
        server.wait()


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_summary(tests: dict, bugs: list[dict], mutation: dict | None, kiwi: bool | None,
                  ui: dict | None) -> None:
    cases = read_json(ROOT / "tests" / "testcases.json", [])
    state = read_json(ROOT / "tests" / "testcases_state.json", {})
    scripts = read_json(REPORTS / "scripts_metrics.json", {})
    repairs = read_json(REPORTS / "repair_report.json", [])
    types = Counter(c["type"] for c in cases)
    sys.path.insert(0, str(ROOT / "pipeline"))
    from generate_testcases import acceptance_gaps
    reqs = yaml.safe_load((ROOT / "requirements" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    gaps = {r["id"]: acceptance_gaps(r["acceptance"], [c for c in cases if c["req_id"] == r["id"]])
            for r in reqs}
    covered = sum(not g for g in gaps.values())
    detected = sum(b["detected"] for b in bugs)

    summary = {"date": datetime.now().isoformat(timespec="seconds"),
               "testcases": {"total": len(cases), "requirements": len({c["req_id"] for c in cases}),
                             "by_type": dict(types),
                             "acceptance_covered": covered, "acceptance_total": len(reqs),
                             "acceptance_gaps": {k: v for k, v in gaps.items() if v},
                             "models": sorted({e["model"] for e in state.values()})},
               "scripts": scripts, "tests": tests, "bugs": bugs, "mutation": mutation, "kiwi": kiwi, "ui": ui}
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    pct = lambda a, b: f"{100 * a / b:.0f} %" if b else "—"
    md = [f"# Rapport du pipeline QA — {summary['date']}", "",
          "## 1. Cas de test (étape 1)", "",
          f"- **{len(cases)} cas** pour **{summary['testcases']['requirements']} exigences** "
          f"(nominal {types['nominal']}, limite {types['limite']}, négatif {types['negatif']})",
          f"- Critères d'acceptation entièrement couverts : **{covered}/{len(reqs)}** exigences "
          f"(chaque valeur et code cités dans l'acceptation est testé)",
          *[f"  - ⚠️ {k} : non testé(s) {', '.join(v)}" for k, v in gaps.items() if v],
          f"- Modèle(s) : {', '.join(summary['testcases']['models']) or '—'}", "",
          "## 2. Scripts et agent de correction (étape 2)", ""]
    if scripts:
        md += [f"- Modèle(s) : {', '.join(scripts.get('model', []))} ; correction : {scripts.get('repair_model', '—')}",
               f"- Scripts exécutables du premier coup : {scripts.get('executable_first_try')}/{scripts.get('scripts')} "
               f"; au final : {scripts.get('executable_final')}/{scripts.get('scripts')}",
               f"- Tests réussis avant correction : {scripts.get('tests_pass_before_repair')}/{scripts.get('tests_total')} "
               f"→ après : **{scripts.get('tests_pass_after_repair')}/{scripts.get('tests_total')}**",
               f"- Tours de correction : {scripts.get('repair_rounds')} (refusés par les garde-fous : "
               f"{scripts.get('repairs_rejected')})"]
        still = [f for r in repairs for f in r["still_failing"]]
        if still:
            md += ["", "| Test encore en échec | Verdict | Explication |", "|---|---|---|"]
            md += [f"| `{f['test']}` | {f['verdict']} | {f['explication']} |" for f in still]
    else:
        md.append("- (pas de métriques : étape 2 non lancée)")
    md += ["", "## 3. Exécution sur l'application saine", "",
           f"- **{tests['passed']}/{tests['total']}** réussis ({pct(tests['passed'], tests['total'])}), "
           f"{len(tests['failed'])} en échec, {tests['skipped']} ignoré(s)",
           f"- Couverture du code de l'application : **{tests['coverage']} %**"]
    md += [f"  - ❌ `{t}`" for t in tests["failed"]]
    md += ["", "## 4. Bugs injectés", "",
           f"**{detected}/{len(bugs)} détectés** ({pct(detected, len(bugs))})", "",
           "| Bug | Exigence | Détecté | Tests en échec | dont tests de l'exigence |", "|---|---|---|---|---|"]
    md += [f"| {b['bug']} | {b['req_id']} | {'✅' if b['detected'] else '❌'} | {b['failed_tests']} "
           f"| {b['failed_in_target_req']} |" for b in bugs]
    md += ["", "## 5. Mutation testing", ""]
    md.append(f"- Score : **{mutation['score']} %** ({mutation['killed']} tués, {mutation['survived']} survivants)"
              if mutation else "- Non lancé")
    if kiwi is not None:
        md += ["", "## 6. Kiwi TCMS", "", "- Export " + ("réussi" if kiwi else "en échec")]
    md += ["", "## 7. Tests d'interface (Playwright)", ""]
    md.append(f"- **{ui['passed']}/{ui['total']}** réussis (tests écrits à la main)" if ui else "- Non lancés")
    md += [f"  - ❌ `{t}`" for t in (ui or {}).get("failed", [])]
    (REPORTS / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Pipeline QA complet")
    p.add_argument("--skip-generation", action="store_true", help="ne pas appeler le LLM (étapes 1-2)")
    p.add_argument("--no-mutation", action="store_true", help="sans mutation testing")
    p.add_argument("--no-ui", action="store_true", help="sans les tests d'interface")
    p.add_argument("--kiwi", action="store_true", help="exporter les cas de test vers Kiwi TCMS")
    args = p.parse_args()
    REPORTS.mkdir(exist_ok=True)

    if not args.skip_generation:
        generation_step("generate_testcases.py", "1. Exigences → cas de test")
        generation_step("generate_scripts.py", "2. Cas de test → scripts pytest + correction")
    tests = tests_step()
    bugs = bugs_step()
    mutation = None if args.no_mutation else mutation_step()
    kiwi = kiwi_step() if args.kiwi else None
    ui = None if args.no_ui else ui_step()
    write_summary(tests, bugs, mutation, kiwi, ui)

    banner("Rapport : reports/summary.md")
    print((REPORTS / "summary.md").read_text(encoding="utf-8"))
    # la CI échoue si l'application saine fait échouer un test (API ou interface)
    sys.exit(1 if tests["failed"] or (ui and ui["failed"]) else 0)


if __name__ == "__main__":
    main()
