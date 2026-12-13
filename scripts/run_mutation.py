"""Mutation testing de l'application (sut/app/main.py), portable Windows / Linux.

mutmut 3 ignore les fonctions décorées (donc toutes les routes FastAPI) et ne tourne pas
sous Windows : ce script crée lui-même les mutants à partir de l'AST.

Pour chaque mutant : copie de sut/ et tests/ dans un dossier temporaire, remplacement de
main.py par la version mutée, exécution de tests/generated. Un mutant est « tué » si au
moins un test échoue, « survivant » sinon.

Opérateurs :
  ROR  opérateur de comparaison  (<  <=,  >  >=,  ==  !=,  in  not in,  is  is not)
  LCR  connecteur logique        (and  or)
  UOI  suppression d'un `not`
  CRP  constante entière         (n -> n+1 ; codes HTTP, limites, quotas)
  SDL  suppression d'un `raise`  (remplacé par `pass`)

Code exclu (non métier) : bug() et reset(), les branches actives seulement quand un bug
est injecté (`if bug(...)`, `x if bug(...) else y`, `not bug(...)`), les chaînes.

    python scripts/run_mutation.py [--workers N]
Résultat : reports/mutation.json
"""
import argparse
import ast
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "sut" / "app" / "main.py"
SKIP_FUNCS = {"bug", "reset", "index"}
TIMEOUT = 60      # secondes ; la suite complète en prend 2 à 5

SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
        ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
        ast.Is: ast.IsNot, ast.IsNot: ast.Is}
SYMBOL = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=",
          ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}


def is_bug_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "bug"


def is_not_bug(node: ast.AST) -> bool:
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and is_bug_call(node.operand)


def excluded_nodes(tree: ast.AST) -> set[int]:
    """id() des nœuds à ne jamais muter : code de test/injection, branches « bug actif »."""
    roots = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in SKIP_FUNCS:
            roots.append(node)
        elif isinstance(node, ast.If) and is_bug_call(node.test):
            roots += [node.test, *node.body]
        elif isinstance(node, ast.IfExp) and is_bug_call(node.test):
            roots += [node.test, node.body]
        elif is_bug_call(node) or is_not_bug(node):
            roots.append(node)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            roots.append(node)  # docstrings
    return {id(n) for r in roots for n in ast.walk(r)}


def mutation_points(tree: ast.AST) -> list[tuple]:
    """Liste ordonnée de (index_nœud, opérateur, détail) ; l'ordre de ast.walk est déterministe."""
    skip = excluded_nodes(tree)
    points = []
    for i, node in enumerate(ast.walk(tree)):
        if id(node) in skip:
            continue
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Compare):
            for k, op in enumerate(node.ops):
                if type(op) in SWAP:
                    points.append((i, "ROR", k, line,
                                   f"{SYMBOL[type(op)]} -> {SYMBOL[SWAP[type(op)]]}"))
        elif isinstance(node, ast.BoolOp):
            new = "or" if isinstance(node.op, ast.And) else "and"
            points.append((i, "LCR", 0, line, f"{'and' if new == 'or' else 'or'} -> {new}"))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            points.append((i, "UOI", 0, line, "suppression de not"))
        elif (isinstance(node, ast.Constant) and type(node.value) is int):
            points.append((i, "CRP", 0, line, f"{node.value} -> {node.value + 1}"))
        elif isinstance(node, ast.Raise):
            points.append((i, "SDL", 0, line, "raise -> pass"))
    return points


def mutate(source: str, point: tuple) -> str:
    tree = ast.parse(source)
    idx, op, k, _, _ = point
    node = list(ast.walk(tree))[idx]
    if op == "ROR":
        node.ops[k] = SWAP[type(node.ops[k])]()
    elif op == "LCR":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif op == "CRP":
        node.value += 1
    elif op in ("UOI", "SDL"):
        replacement = node.operand if op == "UOI" else ast.Pass()
        for parent in ast.walk(tree):
            for field, value in ast.iter_fields(parent):
                if value is node:
                    setattr(parent, field, replacement)
                elif isinstance(value, list) and any(v is node for v in value):
                    value[[v is node for v in value].index(True)] = copy.copy(replacement)
    return ast.unparse(ast.fix_missing_locations(tree))


def run_tests(workdir: Path) -> tuple[str, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("BASE_URL", None)
    env.pop("SUT_BUGS", None)
    cmd = [sys.executable, "-m", "pytest", "tests/generated", "-x", "-q",
           "-p", "no:cacheprovider", "-p", "no:randomly"]
    for _ in range(2):      # un délai dépassé peut venir du PC et non du mutant : on rejoue une fois
        try:
            p = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=TIMEOUT)
            break
        except subprocess.TimeoutExpired:
            pass
    else:
        return "killed", "timeout"
    if p.returncode == 0:
        return "survived", ""
    failed = [l.split(" ")[1] for l in p.stdout.splitlines() if l.startswith("FAILED ")]
    if p.returncode == 1:
        return "killed", failed[0] if failed else "échec"
    return "other", f"pytest code {p.returncode}"


def worker_dir(base: Path, n: int) -> Path:
    d = base / f"w{n}"
    shutil.copytree(ROOT / "sut", d / "sut", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "tests", d / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    return d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = ap.parse_args()

    source = TARGET.read_text(encoding="utf-8")
    points = mutation_points(ast.parse(source))
    print(f"{len(points)} mutants à évaluer ({args.workers} processus en parallèle)", flush=True)

    with tempfile.TemporaryDirectory(prefix="mutation_") as tmp:
        dirs = [worker_dir(Path(tmp), n) for n in range(args.workers)]
        status, detail = run_tests(dirs[0])
        if status != "survived":
            raise SystemExit(f"Les tests échouent sur le code non muté ({detail}) : mutation annulée")

        def evaluate(job):
            n, point = job
            d = dirs[n % args.workers]
            # un dossier par processus : le mutant n % workers ne tourne jamais en même temps
            # qu'un autre sur le même dossier, car chaque processus traite sa propre liste
            (d / "sut" / "app" / "main.py").write_text(mutate(source, point), encoding="utf-8")
            st, why = run_tests(d)
            return {"id": n + 1, "operator": point[1], "line": point[3], "change": point[4],
                    "status": st, "killed_by": why}

        def run_slice(w):
            out = []
            for n in range(w, len(points), args.workers):
                r = evaluate((n, points[n]))
                mark = {"killed": "tué", "survived": "SURVIVANT", "other": "autre"}[r["status"]]
                print(f"  #{r['id']:3d} l.{r['line']:<4d} {r['operator']} {r['change']:<22s} {mark}",
                      flush=True)
                out.append(r)
            return out

        with ThreadPoolExecutor(args.workers) as ex:
            results = sorted((r for chunk in ex.map(run_slice, range(args.workers)) for r in chunk),
                             key=lambda r: r["id"])

    c = Counter(r["status"] for r in results)
    killed, survived, other = c["killed"], c["survived"], c["other"]
    by_op = {}
    for r in results:
        o = by_op.setdefault(r["operator"], {"killed": 0, "total": 0})
        o["total"] += 1
        o["killed"] += r["status"] == "killed"

    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "mutation.json").write_text(json.dumps({
        "tool": "scripts/run_mutation.py (AST)", "target": "sut/app/main.py",
        "killed": killed, "survived": survived, "other": other,
        "by_operator": by_op,
        "survivors": [r for r in results if r["status"] == "survived"],
        "mutants": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    score = 100 * killed / max(killed + survived, 1)
    print(f"\nMutation score : {killed}/{killed + survived} = {score:.1f} %")


if __name__ == "__main__":
    main()
