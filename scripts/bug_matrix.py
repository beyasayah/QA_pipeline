import json, os, subprocess, sys
from pathlib import Path

BUGS = ["email_validation", "overlap_boundary", "max_duration",
        "quota", "delete_authz", "capacity"]
res = {}
for b in BUGS:
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/generated", "-q",
                        "-p", "no:cacheprovider"],
                       env={**os.environ, "SUT_BUGS": b},
                       capture_output=True, text=True)
    res[b] = r.returncode != 0          # True = bug détecté
    print(f"{b}: {'détecté' if res[b] else 'NON détecté'}")
Path("reports").mkdir(exist_ok=True)
Path("reports/bugs.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
print(f"bug detection rate: {sum(res.values())}/{len(res)}")