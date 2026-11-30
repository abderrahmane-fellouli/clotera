"""Compare une version a la reference (curseur, base clotera_db), octobre 2026.
Usage : python tools/verifier.py mysql clotera_set
        python tools/verifier.py mongo clotera_m1"""
import sys
from decimal import Decimal
from getpass import getpass
from pathlib import Path

import mysql.connector

if len(sys.argv) != 3 or sys.argv[1] not in ("mysql", "mongo"):
    sys.exit(__doc__)
kind, name = sys.argv[1], sys.argv[2]
cnx = mysql.connector.connect(host="localhost", user="root",
                              password=getpass("Mot de passe root MySQL : "))
cursor = cnx.cursor()


def rows(sql):
    cursor.execute(sql)
    return cursor.fetchall()


def mysql_state(base):
    if not base.replace("_", "").isalnum():
        sys.exit("Nom de base invalide")
    results = {r[0]: tuple(r[1:]) for r in rows(
        f"SELECT cc.id_compte, cc.solde_moyen, cc.interets, cc.agios, cc.frais "
        f"FROM {base}.cloture_compte cc JOIN {base}.cloture_mensuelle m "
        f"USING (id_cloture) WHERE m.periode = '2026-10-01'")}
    balances = dict(rows(f"SELECT id_compte, solde FROM {base}.compte"))
    errors = {r[0] for r in rows(
        f"SELECT e.id_compte FROM {base}.cloture_erreur e JOIN {base}.cloture_mensuelle m "
        f"USING (id_cloture) WHERE m.periode = '2026-10-01'")}
    return results, balances, errors


reference = mysql_state("clotera_db")
if kind == "mysql":
    other = mysql_state(name)
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mongo"))
    from commun import database, dec
    db = database(name)
    keys = ("soldeMoyen", "interets", "agios", "frais")
    other = ({e["compteId"]: tuple(dec(e[k]) for k in keys)
              for e in db.ecritures.find({"periode": "2026-10"})},
             {a["_id"]: dec(a["solde"]) for a in db.comptes.find()},
             {e["compteId"] for e in db.cloture_erreur.find({"periode": "2026-10"})})

differences = 0
for title, left, right in zip(("resultats", "soldes", "erreurs"), reference, other):
    if isinstance(left, set):
        wrong = sorted(left ^ right)
    else:
        wrong = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
    differences += len(wrong)
    print(f"{title:10} reference={len(left):3}  {name}={len(right):3}  differences={len(wrong)}")
    for key in wrong[:5]:
        print("   ", key, "" if isinstance(left, set) else f"{left.get(key)} / {right.get(key)}")
print("IDENTIQUE" if not differences else "DIFFERENT")
