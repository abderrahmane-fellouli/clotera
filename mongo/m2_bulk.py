"""M2 : traitement par lots, bulk_write(ordered=False), BulkWriteError.
Usage : python mongo/m2_bulk.py clotera_m2 2026-10 [--sans-appliquer]
--sans-appliquer simule un arret apres l'ecriture des resultats."""
import sys
import time
from datetime import datetime, timezone

from pymongo import InsertOne, UpdateOne
from pymongo.errors import BulkWriteError

from commun import apply_balances, bounds, compute, database, dec, summary

SIZE = 1000


def log_errors(db, period, errors):
    if errors:
        db.cloture_erreur.bulk_write([UpdateOne(
            {"compteId": account, "periode": period},
            {"$setOnInsert": {"code": code, "message": text,
                              "date": datetime.now(timezone.utc)}},
            upsert=True) for account, code, text in errors], ordered=False)


def process(db, period, accounts, rates, first, last):
    ids = [a["_id"] for a in accounts]
    movements = {i: [(max(a["dateOuverture"], first), dec(0))]
                 for i, a in zip(ids, accounts)}
    for op in db.operations.find({"compteId": {"$in": ids}}):
        sign = 1 if op["type"] == "DEPOT" else -1
        movements[op["compteId"]].append((op["date"], sign * dec(op["montant"])))
    for old in db.ecritures.find({"compteId": {"$in": ids}, "periode": {"$lt": period}}):
        movements[old["compteId"]].append((old["dateEcriture"], dec(old["net"])))

    inserts, errors = [], []
    for account in accounts:
        result, error = compute(account, rates[account["type"]],
                                movements[account["_id"]], first, last)
        if error:
            errors.append((account["_id"], *error))
        else:
            inserts.append(InsertOne(dict(
                result, compteId=account["_id"], periode=period,
                dateEcriture=last.replace(hour=23, minute=59, second=59))))
    duplicates = 0
    if inserts:
        try:
            db.ecritures.bulk_write(inserts, ordered=False)
        except BulkWriteError as failure:  # les autres ecritures ont continue
            for item in failure.details["writeErrors"]:
                if item["code"] == 11000:  # deja enregistre (index unique)
                    duplicates += 1
                else:
                    errors.append((item["op"]["compteId"], item["code"], item["errmsg"]))
            if failure.details.get("writeConcernErrors"):
                raise
    log_errors(db, period, errors)
    return duplicates


def run(db, period, apply=True):
    first, last = bounds(period)
    rates = {t["_id"]: t for t in db.types_compte.find()}
    query = {"statut": "ACTIF", "dateOuverture": {"$lte": last},
             "periodesAppliquees": {"$ne": period}}
    after, duplicates = 0, 0
    while True:
        batch = list(db.comptes.find({**query, "_id": {"$gt": after}})
                     .sort("_id", 1).limit(SIZE))
        if not batch:
            break
        duplicates += process(db, period, batch, rates, first, last)
        if apply:
            apply_balances_for(db, period, [a["_id"] for a in batch])
        after = batch[-1]["_id"]
    return duplicates


def apply_balances_for(db, period, ids):
    updates = [UpdateOne(
        {"_id": e["compteId"], "periodesAppliquees": {"$ne": period}},
        {"$inc": {"solde": e["net"]}, "$addToSet": {"periodesAppliquees": period}})
        for e in db.ecritures.find({"periode": period, "compteId": {"$in": ids}})]
    if updates:
        db.comptes.bulk_write(updates, ordered=False)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    db, period = database(sys.argv[1]), sys.argv[2]
    apply = "--sans-appliquer" not in sys.argv
    started = time.perf_counter()
    duplicates = run(db, period, apply)
    print(f"M2 termine en {time.perf_counter() - started:.3f} s | "
          f"doublons refuses (BulkWriteError) : {duplicates}"
          + ("" if apply else " | soldes NON appliques (arret simule)"))
    summary(db, period)
