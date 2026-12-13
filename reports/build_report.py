import json, re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
import yaml

def load(path, default):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

# exigences
reqs = yaml.safe_load(Path("requirements/requirements.yaml").read_text(encoding="utf-8"))
if isinstance(reqs, dict):
    reqs = next(iter(reqs.values()))
req_title = {r["id"]: r.get("title") or r.get("text", "") for r in reqs}

# cas de test
cases = load("tests/testcases.json", [])
if isinstance(cases, dict):
    cases = cases.get("testcases", [])
cases_by_req = defaultdict(int)
for c in cases:
    cases_by_req[c["req_id"]] += 1

# résultats pytest (junit)
run = defaultdict(lambda: [0, 0])          # req -> [passés, échoués]
for tc in ET.parse("reports/junit.xml").getroot().iter("testcase"):
    m = re.search(r"test_req_(\d+)", tc.get("classname", ""))
    if not m:
        continue
    req = f"REQ-{m.group(1)}"
    failed = any(ch.tag in ("failure", "error") for ch in tc)
    run[req][1 if failed else 0] += 1

cov = load("reports/coverage.json", {}).get("totals", {}).get("percent_covered")
bugs = load("reports/bugs.json", {})
mut = load("reports/mutation.json", {})
scr = load("reports/scripts_metrics.json", {})

passed = sum(v[0] for v in run.values())
total = passed + sum(v[1] for v in run.values())

L = ["# Rapport de synthèse du pipeline QA", "", "## Métriques", "",
     "| Métrique | Valeur |", "|---|---|",
     f"| Exigences | {len(req_title)} |",
     f"| Cas de test générés | {len(cases)} |",
     f"| Tests exécutés / réussis (appli saine) | {passed}/{total} |",
     f"| Couverture de code | {cov:.0f} % |" if cov is not None else "| Couverture de code | n/d |",
     f"| Bugs injectés détectés | {sum(bugs.values())}/{len(bugs)} |" if bugs else "| Bugs injectés détectés | n/d |"]
for k, v in mut.items():
    L.append(f"| Mutation : {k} | {v} |")
for k, v in scr.items():
    L.append(f"| Scripts : {k} | {v} |")

L += ["", "## Bugs injectés", "", "| Bug | Résultat |", "|---|---|"]
L += [f"| {b} | {'détecté' if d else 'NON détecté'} |" for b, d in bugs.items()]

L += ["", "## Traçabilité exigence → cas de test → tests → résultat", "",
      "| Exigence | Intitulé | Cas de test | Tests réussis | Tests échoués |",
      "|---|---|---|---|---|"]
for rid in sorted(req_title):
    p, f = run.get(rid, [0, 0])
    L.append(f"| {rid} | {req_title[rid]} | {cases_by_req.get(rid, 0)} | {p} | {f} |")

Path("reports/REPORT_auto.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("écrit : reports/REPORT_auto.md")