"""Dashboard local du pipeline QA : lancer le pipeline, suivre la CI, lire le rapport.

    python dashboard/app.py            puis ouvrir http://127.0.0.1:8050
    python dashboard/app.py --port 9000

Le serveur lance le vrai pipeline (pipeline/run_all.py) sur ce PC : il n'écoute donc que sur
127.0.0.1 et n'accepte que des options prévues, jamais une commande libre.

GITHUB_TOKEN dans .env (facultatif) permet de déclencher la CI. L'état de la CI se lit sans jeton
si le dépôt est public.
"""
import argparse
import atexit
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
MAX_LINES = 5000
CI_WORKFLOW = "ci.yaml"

app = FastAPI(title="Dashboard QA", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Refuse les requêtes envoyées par un autre site ouvert dans le navigateur."""
    if urlsplit(f"//{request.headers.get('host', '')}").hostname not in LOCAL_HOSTS:
        return JSONResponse({"detail": "Hôte refusé"}, 403)
    if request.method != "GET":
        origin = request.headers.get("origin")
        same_site = origin is None or origin == f"http://{request.headers['host']}"
        if not same_site or request.headers.get("x-dashboard") != "1":
            return JSONResponse({"detail": "Origine refusée"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


# ------------------------------------------------------------------ exécution du pipeline
class RunOptions(BaseModel):
    generate: bool = False       # étapes LLM
    mutation: bool = True
    ui: bool = True              # tests Playwright
    kiwi: bool = False


class Runner:
    """Un seul run_all.py à la fois ; sa sortie est gardée en mémoire pour la console."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.run_id = 0
        self.lines: list[str] = []
        self.dropped = 0             # lignes anciennes retirées de la mémoire
        self.stage: str | None = None
        self.seen: list[str] = []    # étapes déjà commencées
        self.options: dict = {}
        self.command = ""
        self.started = self.ended = None
        self.code: int | None = None
        self.stopped = False

    @property
    def running(self) -> bool:
        return self.proc is not None and self.ended is None

    def start(self, opt: RunOptions) -> None:
        args = ["pipeline/run_all.py"]
        if not opt.generate:
            args.append("--skip-generation")
        if not opt.mutation:
            args.append("--no-mutation")
        if not opt.ui:
            args.append("--no-ui")
        if opt.kiwi:
            args.append("--kiwi")
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        env.pop("GITHUB_TOKEN", None)          # le pipeline n'en a pas besoin
        group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                 else {"start_new_session": True})
        with self.lock:
            if self.running:
                raise HTTPException(409, "Le pipeline est déjà en cours")
            self.proc = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, encoding="utf-8",
                                         errors="replace", **group)
            self.run_id += 1
            self.lines, self.dropped, self.stage, self.seen = [], 0, None, []
            self.options, self.command = opt.model_dump(), "python " + " ".join(args)
            self.started, self.ended, self.code, self.stopped = time.time(), None, None, False
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc: subprocess.Popen) -> None:
        previous = ""
        for raw in proc.stdout:
            line = raw.rstrip("\r\n")
            with self.lock:
                self.lines.append(line)
                if len(self.lines) > MAX_LINES:
                    self.dropped += len(self.lines) - MAX_LINES
                    del self.lines[:-MAX_LINES]
                if previous.startswith("=" * 20):          # titre affiché par banner() de run_all.py
                    m = re.match(r"(\d)\. ", line)
                    key = m.group(1) if m else "rapport" if line.startswith("Rapport") else None
                    if key:
                        self.stage = key
                        self.seen.append(key)
            previous = line
        code = proc.wait()
        with self.lock:
            self.code, self.ended = code, time.time()

    def stop(self) -> None:
        with self.lock:
            if not self.running:
                return
            self.stopped, pid = True, self.proc.pid
        if os.name == "nt":                                # /T : aussi pytest et les mutants
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def state(self) -> dict:
        if self.run_id == 0:
            status = "idle"
        elif self.running:
            status = "running"
        elif self.stopped:
            status = "stopped"
        else:
            status = {0: "success", 75: "quota"}.get(self.code, "failed")
        return {"run_id": self.run_id, "status": status, "code": self.code, "stage": self.stage,
                "seen": self.seen, "options": self.options, "command": self.command,
                "elapsed": round((self.ended or time.time()) - self.started, 1) if self.started else 0}


runner = Runner()
atexit.register(runner.stop)


@app.get("/")
def index():
    return FileResponse(Path(__file__).with_name("index.html"), media_type="text/html; charset=utf-8")


@app.get("/api/state")
def get_state():
    with runner.lock:
        return runner.state()


@app.get("/api/logs")
def get_logs(after: int = 0, run_id: int = 0):
    """Lignes à partir de `after` ; tout est renvoyé si un nouveau run a commencé."""
    with runner.lock:
        if run_id != runner.run_id:
            after = 0
        first = max(after - runner.dropped, 0)
        return {"lines": runner.lines[first:], "next": runner.dropped + len(runner.lines),
                "state": runner.state()}


@app.post("/api/run")
def post_run(options: RunOptions):
    runner.start(options)
    return get_state()


@app.post("/api/stop")
def post_stop():
    runner.stop()
    return get_state()


# ------------------------------------------------------------------ résultats
def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def read_json(path: Path, default):
    try:
        return json.loads(read_text(path) or "null") or default
    except json.JSONDecodeError:         # fichier en cours d'écriture par le pipeline
        return default


def test_results() -> dict[str, str]:
    """{"TC-053": "passed" | "failed" | "skipped"} d'après reports/junit.xml."""
    out = {}
    try:
        cases = ET.parse(REPORTS / "junit.xml").getroot().iter("testcase")
    except (OSError, ET.ParseError):
        return out
    for case in cases:
        m = re.search(r"_tc(\d+)", case.get("name", ""))
        if not m:
            continue
        bad = case.find("failure") is not None or case.find("error") is not None
        status = "failed" if bad else "skipped" if case.find("skipped") is not None else "passed"
        tc = f"TC-{m.group(1)}"
        out[tc] = "failed" if "failed" in (status, out.get(tc)) else status
    return out


@app.get("/api/results")
def get_results():
    summary = read_json(REPORTS / "summary.json", {})
    if summary.get("mutation"):
        summary["mutation"] = {k: summary["mutation"].get(k) for k in ("killed", "survived", "other", "score")}
    mutation = read_json(REPORTS / "mutation.json", {}) if summary.get("mutation") else {}
    status, by_req = test_results(), defaultdict(list)
    for case in read_json(ROOT / "tests" / "testcases.json", []):
        by_req[case["req_id"]].append({**case, "status": status.get(case["id"], "unknown")})
    requirements = yaml.safe_load(read_text(ROOT / "requirements" / "requirements.yaml"))["requirements"]
    folder = ROOT / "tests" / "generated" / "api"
    return {
        "summary": summary,
        "report": read_text(REPORTS / "summary.md"),
        "survivors": mutation.get("survivors", []),
        "repairs": [r for r in read_json(REPORTS / "repair_report.json", []) if r.get("rounds")],
        "requirements": [{**r, "cases": by_req[r["id"]],
                          "script": read_text(folder / f"test_{r['id'].lower().replace('-', '_')}.py")}
                         for r in requirements],
    }


# ------------------------------------------------------------------ CI (GitHub Actions)
def git(*args: str) -> str:
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def github_repo() -> str:
    """« propriétaire/dépôt » d'après le remote origin, ou "" s'il n'est pas sur GitHub."""
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", git("remote", "get-url", "origin"))
    return m.group(1) if m else ""


def github_token() -> str:
    """GITHUB_TOKEN de l'environnement ou de .env. Il reste côté serveur."""
    if os.getenv("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    m = re.search(r"^\s*GITHUB_TOKEN\s*=\s*(\S+)", read_text(ROOT / ".env"), re.M)
    return m.group(1).strip("'\"") if m else ""


def github(method: str, path: str, **kwargs) -> httpx.Response:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "qa-dashboard"}
    if token := github_token():
        headers["Authorization"] = f"Bearer {token}"
    return httpx.request(method, f"https://api.github.com{path}", headers=headers, timeout=15, **kwargs)


def seconds(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    parse = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    return max(int((parse(end) - parse(start)).total_seconds()), 0)


ci_lock = threading.Lock()
ci_cache = {"at": 0.0, "runs": [], "jobs": [], "jobs_key": None, "error": None}


def refresh_ci(repo: str) -> None:
    """Met à jour ci_cache ; en cas d'erreur, les dernières données connues sont gardées."""
    ci_cache["at"] = time.time()
    try:
        r = github("GET", f"/repos/{repo}/actions/runs", params={"per_page": 8})
        if r.status_code in (403, 429):
            raise ValueError("Limite de requêtes GitHub atteinte, réessayez plus tard")
        if r.status_code in (401, 404):
            raise ValueError("Dépôt inaccessible : dépôt privé sans jeton, ou jeton invalide")
        r.raise_for_status()
        runs = r.json()["workflow_runs"]
        ci_cache["runs"] = [{
            "id": x["id"], "workflow": x["name"], "title": x["display_title"], "branch": x["head_branch"],
            "commit": x["head_sha"][:7], "event": x["event"], "status": x["status"],
            "conclusion": x["conclusion"], "created": x["created_at"], "url": x["html_url"],
            "duration": seconds(x["run_started_at"], x["updated_at"]) if x["status"] == "completed" else None,
        } for x in runs]
        last = next((x for x in runs if x["path"].split("@")[0].endswith("/" + CI_WORKFLOW)), None)
        key = last and (last["id"], last["updated_at"])
        if last is None:
            ci_cache.update(jobs=[], jobs_key=None)
        elif key != ci_cache["jobs_key"]:
            j = github("GET", f"/repos/{repo}/actions/runs/{last['id']}/jobs")
            j.raise_for_status()
            steps = [{"name": s["name"], "status": s["status"], "conclusion": s["conclusion"],
                      "duration": seconds(s.get("started_at"), s.get("completed_at"))}
                     for job in j.json()["jobs"] for s in job["steps"]]
            ci_cache.update(jobs=steps, jobs_key=key)
        ci_cache["error"] = None
    except ValueError as e:
        ci_cache["error"] = str(e)
    except httpx.HTTPError:
        ci_cache["error"] = "GitHub ne répond pas (vérifiez la connexion)"


@app.get("/api/ci")
def get_ci(refresh: bool = False):
    repo, token = github_repo(), bool(github_token())
    if not repo:
        return {"repo": "", "runs": [], "steps": [], "error": "Aucun dépôt GitHub (remote origin)"}
    with ci_lock:
        # sans jeton : 60 requêtes par heure au maximum
        ttl = 30 if token else 60 if refresh else 150
        if time.time() - ci_cache["at"] > ttl:
            refresh_ci(repo)
        data = {"runs": ci_cache["runs"], "steps": ci_cache["jobs"], "error": ci_cache["error"],
                "checked": ci_cache["at"]}
    changed = [l for l in git("status", "--porcelain").splitlines() if l]
    return {**data, "repo": repo, "can_trigger": token, "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "unpushed": int(git("rev-list", "--count", "@{u}..HEAD") or 0), "uncommitted": len(changed),
            "actions_url": f"https://github.com/{repo}/actions/workflows/{CI_WORKFLOW}"}


@app.post("/api/ci/run")
def run_ci():
    repo, branch = github_repo(), git("rev-parse", "--abbrev-ref", "HEAD")
    if not repo or not github_token():
        raise HTTPException(400, "Ajoutez GITHUB_TOKEN dans .env pour déclencher la CI d'ici")
    try:
        r = github("POST", f"/repos/{repo}/actions/workflows/{CI_WORKFLOW}/dispatches", json={"ref": branch})
    except httpx.HTTPError:
        raise HTTPException(502, "GitHub ne répond pas")
    if not r.is_success:
        hint = {401: "jeton invalide ou expiré", 403: "le jeton n'a pas la permission Actions : write",
                404: "workflow introuvable ou jeton sans accès au dépôt",
                422: f"la branche {branch} n'est pas sur GitHub"}.get(r.status_code, "erreur inattendue")
        raise HTTPException(502, f"GitHub a refusé ({r.status_code}) : {hint}")
    with ci_lock:
        ci_cache["at"] = 0.0
    return {"branch": branch}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Dashboard local du pipeline QA")
    ap.add_argument("--port", type=int, default=8050)
    port = ap.parse_args().port
    print(f"Dashboard : http://127.0.0.1:{port}   (Ctrl+C pour arrêter)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
