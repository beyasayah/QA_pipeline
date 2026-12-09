import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

shutil.rmtree(ROOT / "mutants", ignore_errors=True)
subprocess.run([sys.executable, "-m", "mutmut", "run"], cwd=ROOT, check=False)

killed = survived = other = 0
for meta in (ROOT / "mutants").rglob("*.meta"):
    for code in json.loads(meta.read_text())["exit_code_by_key"].values():
        if code == 0:
            survived += 1
        elif code == 1:
            killed += 1
        else:
            other += 1

if killed + survived == 0:
    raise SystemExit("Aucun mutant évalué : vérifiez setup.cfg")

(ROOT / "reports").mkdir(exist_ok=True)
(ROOT / "reports" / "mutation.json").write_text(
    json.dumps({"killed": killed, "survived": survived, "other": other}, indent=2))
print(f"Mutation score : {killed}/{killed + survived} = {100 * killed / (killed + survived):.1f} %")