import ssl
ssl._create_default_https_context = ssl._create_unverified_context   # Kiwi local : certificat auto-signé

import json
import sys
from pathlib import Path

from tcms_api import TCMS #configuration faite kiwi

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = "Room Booking"

cases = json.loads((ROOT / "tests" / "testcases.json").read_text(encoding="utf-8"))
rpc = TCMS().exec #connects to kiwi api


def first(items, what):
    if not items:
        sys.exit(f"Introuvable dans Kiwi : {what}. Créez-le dans https://localhost/admin/ puis relancez.")
    return items[0]


product = first(rpc.Product.filter({"name": PRODUCT}), f"produit '{PRODUCT}'")
category = first(rpc.Category.filter({"product": product["id"]}), "catégorie du produit")
priority = first(rpc.Priority.filter({}), "priorité")
status = first(rpc.TestCaseStatus.filter({}), "statut de cas de test")


def body(tc: dict) -> str:
    pre = "\n".join(f"- {p}" for p in tc["preconditions"]) or "- aucune"
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(tc["steps"], 1))
    covers = f"  \n**Critère couvert** : {tc['covers']}" if tc.get("covers") else ""
    return (f"**Exigence** : {tc['req_id']}  \n**Type** : {tc['type']}{covers}\n\n"
            f"**Préconditions**\n{pre}\n\n**Étapes**\n{steps}\n\n"
            f"**Résultat attendu**\n{tc['expected']}")


created = skipped = 0
for tc in cases:
    prefix = f"[{tc['id']}]"
    if rpc.TestCase.filter({"summary__startswith": prefix}):   # pas de doublon si on relance
        skipped += 1
        continue
    rpc.TestCase.create({
        # Kiwi échappe ' et " (&#x27; / &quot;) et le récapitulatif les affiche tels quels
        "summary": f"{prefix}[{tc['req_id']}] {tc['title']}"
                   .replace("'", "’").replace('"', "")[:255],
        "product": product["id"],
        "category": category["id"],
        "priority": priority["id"],
        "case_status": status["id"],
        "text": body(tc),
    })
    created += 1

print(f"{created} créés, {skipped} déjà présents")