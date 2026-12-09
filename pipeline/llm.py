"""Accès au LLM, commun aux étapes du pipeline : Groq (API en ligne) ou Ollama (local).

Choix du fournisseur dans .env (à la racine du projet) :
    GROQ_API_KEY=gsk_...
    LLM_PROVIDER=groq            # ou ollama  (défaut : groq)
    GROQ_MODEL=openai/gpt-oss-120b
    OLLAMA_MODEL=qwen2.5:7b
"""
import json
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent


def _load_env(path: Path = ROOT / ".env") -> None:
    """Lit KEY=VALUE dans .env sans écraser les variables déjà définies."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_env()

PROVIDER = os.getenv("LLM_PROVIDER", "groq").lower()
MODEL = (os.getenv("GROQ_MODEL", "openai/gpt-oss-120b") if PROVIDER == "groq"
         else os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434/api/chat"


class LLMError(RuntimeError):
    """Le fournisseur a répondu par une erreur (le pipeline peut réessayer)."""


class RateLimited(LLMError):
    """Quota épuisé pour longtemps : inutile de réessayer, il faut attendre ou changer de modèle."""


MAX_WAIT = 120  # au-delà (en s), on n'attend pas : on s'arrête avec un message clair


def compact_openapi(spec: dict) -> str:
    """Spécification OpenAPI allégée pour le prompt (~3 fois plus courte).

    On retire les titres, descriptions et le 422 générique de FastAPI : les codes
    d'erreur réels sont décrits dans le « Contrat de l'API » du prompt.
    """
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items()
                    if k not in ("title", "description", "summary", "operationId", "info")}
        if isinstance(o, list):
            return [strip(x) for x in o]
        return o
    spec = strip(json.loads(json.dumps(spec)))
    for ops in spec.get("paths", {}).values():
        for op in ops.values():
            op.get("responses", {}).pop("422", None)
            for resp in op.get("responses", {}).values():
                resp.pop("content", None)
    for name in ("HTTPValidationError", "ValidationError"):
        spec.get("components", {}).get("schemas", {}).pop(name, None)
    return json.dumps(spec, ensure_ascii=False, separators=(",", ":"))


def ask(messages: list[dict], *, schema: dict | None = None, attempt: int = 0) -> str:
    """Envoie la conversation et renvoie le texte de la réponse.

    schema : si donné, la réponse doit être un objet JSON (validé ensuite par l'appelant).
    attempt : 0 = essai déterministe ; ensuite seed et température changent.
    """
    if PROVIDER == "groq":
        return _ask_groq(messages, schema, attempt)
    if PROVIDER == "ollama":
        return _ask_ollama(messages, schema, attempt)
    raise SystemExit(f"LLM_PROVIDER inconnu : {PROVIDER!r} (groq ou ollama)")


def _ask_groq(messages, schema, attempt) -> str:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise SystemExit("GROQ_API_KEY absent : ajoutez la ligne GROQ_API_KEY=gsk_... dans .env")
    body = {"model": MODEL, "messages": messages,
            "temperature": 0.3 * attempt, "seed": 42 + attempt}
    if MODEL.startswith("openai/gpt-oss"):
        # raisonnement caché plus court : il compte dans le quota de tokens
        body["reasoning_effort"] = os.getenv("GROQ_REASONING", "low")
    if schema is not None:
        # mode JSON : la réponse est un objet JSON ; le schéma est rappelé dans le prompt
        body["response_format"] = {"type": "json_object"}
        body["messages"] = messages + [{"role": "system", "content":
                                        "Schéma JSON attendu :\n" + json.dumps(schema, ensure_ascii=False)}]

    for wait in (0, 5, 15, 30, 60):              # quota gratuit : on patiente sur les 429
        time.sleep(wait)
        r = httpx.post(GROQ_URL, json=body, timeout=300,
                       headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 429:
            retry = float(r.headers.get("retry-after", 0) or 0)
            if retry > MAX_WAIT:  # quota de la journée : attendre ne sert à rien
                raise RateLimited(
                    f"Groq : quota de {MODEL} épuisé (réessai possible dans {retry / 60:.0f} min). "
                    "Changez GROQ_MODEL dans .env, puis relancez : le travail fait est conservé.")
            print(f"  Groq : limite de débit atteinte, nouvel essai dans {max(retry, wait)} s")
            time.sleep(retry)
            continue
        if r.status_code >= 400:
            raise LLMError(f"Groq {r.status_code} : {r.text[:300]}")
        return r.json()["choices"][0]["message"]["content"]
    raise LLMError("Groq : limite de débit toujours atteinte après plusieurs essais")


def _ask_ollama(messages, schema, attempt) -> str:
    body = {"model": MODEL, "stream": False, "messages": messages,
            # pas de repeat_penalty : il gêne les chaînes répétées ("a" * 100) et le JSON répétitif
            "options": {"temperature": 0.3 * attempt, "seed": 42 + attempt, "num_ctx": 16384}}
    if schema is not None:
        body["format"] = schema
    r = httpx.post(OLLAMA_URL, json=body, timeout=900)
    if r.status_code >= 400:  # 500 quand le modèle part en boucle
        raise LLMError(f"Ollama {r.status_code} : {r.text[:300]}")
    return r.json()["message"]["content"]
