"""M1 : pipeline d'agregation ($group, $project, $merge).
Usage : python mongo/m1_pipeline.py clotera_m1 2026-10"""
import sys
import time

from bson.decimal128 import Decimal128

from commun import apply_balances, bounds, database, summary

D = Decimal128
ZERO = D("0")


def round2(expression):
    """Arrondi au centime, moities loin de zero ($round arrondit au pair)."""
    return {"$let": {"vars": {"x": expression}, "in": {"$multiply": [
        {"$cond": [{"$lt": ["$$x", 0]}, -1, 1]},
        {"$divide": [{"$trunc": [{"$add": [
            {"$multiply": [{"$abs": "$$x"}, D("100")]}, D("0.5")]}, 0]}, D("100")]}]}}}


def interest(base, rate):
    return round2({"$divide": [{"$multiply": [base, rate, "$nbJours"]}, D("365")]})


def build(period, first, last):
    return [
        {"$match": {"statut": "ACTIF", "dateOuverture": {"$lte": last},
                    "periodesAppliquees": {"$ne": period}}},
        {"$lookup": {"from": "operations", "localField": "_id",
                     "foreignField": "compteId", "as": "ops"}},
        # resultats des mois precedents : ils font partie du solde
        {"$lookup": {"from": "ecritures", "localField": "_id",
                     "foreignField": "compteId", "as": "hist",
                     "pipeline": [{"$match": {"periode": {"$lt": period}}}]}},
        {"$set": {"depart": {"$max": ["$dateOuverture", first]}}},
        {"$set": {"nbJours": {"$add": [{"$dateDiff": {
            "startDate": "$depart", "endDate": last, "unit": "day"}}, 1]}}},
        {"$set": {"mouvements": {"$concatArrays": [
            [{"d": "$depart", "v": ZERO}],  # garde les comptes sans operation
            {"$map": {"input": "$ops", "as": "o", "in": {
                "d": "$$o.date", "v": {"$cond": [
                    {"$eq": ["$$o.type", "DEPOT"]}, "$$o.montant",
                    {"$multiply": ["$$o.montant", -1]}]}}}},
            {"$map": {"input": "$hist", "as": "h",
                      "in": {"d": "$$h.dateEcriture", "v": "$$h.net"}}}]}}},
        {"$unset": ["ops", "hist"]},
        {"$unwind": "$mouvements"},
        # poids = nombre de jours du mois ou le mouvement est present
        {"$set": {"poids": {"$max": [0, {"$add": [{"$dateDiff": {
            "startDate": {"$max": ["$mouvements.d", "$depart"]},
            "endDate": last, "unit": "day"}}, 1]}]}}},
        {"$group": {
            "_id": "$_id", "type": {"$first": "$type"}, "solde": {"$first": "$solde"},
            "nbJours": {"$first": "$nbJours"},
            "total": {"$sum": "$mouvements.v"},
            "pondere": {"$sum": {"$multiply": ["$mouvements.v", "$poids"]}}}},
        {"$lookup": {"from": "types_compte", "localField": "type",
                     "foreignField": "_id", "as": "t"}},
        {"$set": {"t": {"$first": "$t"}}},
        {"$set": {"soldeMoyen": round2({"$divide": ["$pondere", "$nbJours"]})}},
        {"$set": {
            "tauxApplique": {"$switch": {"branches": [
                {"case": {"$gt": ["$soldeMoyen", 0]}, "then": "$t.tauxCrediteur"},
                {"case": {"$lt": ["$soldeMoyen", 0]}, "then": "$t.tauxDebiteur"}],
                "default": ZERO}},
            "interets": {"$cond": [{"$gt": ["$soldeMoyen", 0]},
                                   interest("$soldeMoyen", "$t.tauxCrediteur"), ZERO]},
            "agios": {"$cond": [{"$lt": ["$soldeMoyen", 0]},
                                interest({"$abs": "$soldeMoyen"}, "$t.tauxDebiteur"), ZERO]},
            "frais": {"$cond": [{"$and": [
                {"$ne": ["$t.seuilExoneration", None]},
                {"$gte": ["$soldeMoyen", "$t.seuilExoneration"]}]}, ZERO, "$t.fraisFixes"]}}},
        {"$set": {"net": {"$subtract": [{"$subtract": ["$interets", "$agios"]}, "$frais"]}}},
        {"$set": {"incoherent": {"$ne": ["$total", "$solde"]},
                  "horsLimite": {"$gt": [{"$abs": {"$add": ["$solde", "$net"]}},
                                         D("9999999999.99")]}}},
    ]


def merge(collection):
    return {"$merge": {"into": collection, "on": ["compteId", "periode"],
                       "whenMatched": "keepExisting", "whenNotMatched": "insert"}}


def run(db, period):
    first, last = bounds(period)
    base = build(period, first, last)
    options = {"allowDiskUse": True}
    apply_balances(db, period)  # reprise : resultats enregistres mais pas appliques
    db.comptes.aggregate(base + [
        {"$match": {"$or": [{"incoherent": True}, {"horsLimite": True}]}},
        {"$project": {"_id": 0, "compteId": "$_id", "periode": {"$literal": period},
                      "code": {"$cond": ["$incoherent", 1644, 1264]},
                      "message": {"$cond": ["$incoherent",
                                            "Solde incoherent avec les operations",
                                            "Nouveau solde hors limite DECIMAL(12,2)"]},
                      "date": "$$NOW"}},
        merge("cloture_erreur")], **options)
    db.comptes.aggregate(base + [
        {"$match": {"incoherent": False, "horsLimite": False}},
        {"$project": {"_id": 0, "compteId": "$_id", "periode": {"$literal": period},
                      "dateEcriture": {"$literal": last.replace(hour=23, minute=59, second=59)},
                      "nbJours": 1, "soldeMoyen": 1, "tauxApplique": 1, "interets": 1,
                      "agios": 1, "frais": 1, "net": 1}},
        merge("ecritures")], **options)
    return apply_balances(db, period)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    db, period = database(sys.argv[1]), sys.argv[2]
    started = time.perf_counter()
    applied = run(db, period)
    print(f"M1 termine en {time.perf_counter() - started:.3f} s | soldes appliques : {applied}")
    summary(db, period)
