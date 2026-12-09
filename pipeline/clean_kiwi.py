"""Supprime de Kiwi les cas de test exportés par export_to_kiwi.py.

Par défaut : affiche seulement ce qui serait supprimé.
    python clean_kiwi.py          # aperçu
    python clean_kiwi.py --yes    # suppression réelle
"""
import ssl
ssl._create_default_https_context = ssl._create_unverified_context   # Kiwi local : certificat auto-signé

import sys

from tcms_api import TCMS

PRODUCT = "Room Booking"

rpc = TCMS().exec
products = rpc.Product.filter({"name": PRODUCT})
if not products:
    sys.exit(f"Produit '{PRODUCT}' introuvable dans Kiwi.")

# uniquement les cas du produit dont le titre commence par "[TC-" (format de l'export)
query = {"category__product": products[0]["id"], "summary__startswith": "[TC-"}
cases = rpc.TestCase.filter(query)

for tc in cases:
    print(f"  #{tc['id']}  {tc['summary']}")
print(f"{len(cases)} cas de test trouvés.")

if "--yes" not in sys.argv:
    print("Aperçu seulement. Relancez avec --yes pour supprimer.")
elif cases:
    rpc.TestCase.remove({"pk__in": [tc["id"] for tc in cases]})
    print(f"{len(cases)} cas supprimés.")
