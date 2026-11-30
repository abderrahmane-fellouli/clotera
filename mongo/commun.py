"""Outils communs MongoDB : connexion, arrondi, calcul, application des soldes."""
import os
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from bson.decimal128 import Decimal128
from pymongo import MongoClient, UpdateOne

LIMIT = Decimal("9999999999.99")
CENT = Decimal("0.01")


def database(name):
    if not re.fullmatch(r"clotera_[a-z0-9_]+", name):
        sys.exit("Le nom de la base doit commencer par clotera_")
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)[name]


def bounds(period):
    """'2026-10' -> (1er jour, dernier jour)."""
    first = datetime.strptime(period, "%Y-%m")
    following = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, following - timedelta(days=1)


def dec(value):
    return value.to_decimal() if isinstance(value, Decimal128) else Decimal(value)


def d128(value):
    return Decimal128(Decimal(value))


def round2(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def compute(account, rates, movements, first, last):
    """movements : liste de (date, montant signe). Retourne (resultat, erreur)."""
    total = sum((v for _d, v in movements), Decimal(0))
    balance = dec(account["solde"])
    if total != balance:
        return None, (1644, "Solde incoherent avec les operations")
    start = max(account["dateOuverture"], first)
    days = (last - start).days + 1
    weighted = Decimal(0)
    for when, value in movements:
        counted = (last.date() - max(when, start).date()).days + 1
        weighted += value * max(counted, 0)  # jours ou ce mouvement est present
    average = round2(weighted / days)
    credit, debit = dec(rates["tauxCrediteur"]), dec(rates["tauxDebiteur"])
    rate = credit if average > 0 else debit if average < 0 else Decimal(0)
    interest = round2(average * credit * days / 365) if average > 0 else Decimal(0)
    charges = round2(-average * debit * days / 365) if average < 0 else Decimal(0)
    threshold = rates["seuilExoneration"]
    fee = (Decimal(0) if threshold is not None and average >= dec(threshold)
           else dec(rates["fraisFixes"]))
    net = interest - charges - fee
    if abs(balance + net) > LIMIT:
        return None, (1264, "Nouveau solde hors limite DECIMAL(12,2)")
    return dict(nbJours=days, soldeMoyen=d128(average), tauxApplique=d128(rate),
                interets=d128(interest), agios=d128(charges), frais=d128(fee),
                net=d128(net)), None


def apply_balances(db, period, size=1000):
    """Ajoute 'net' UNE seule fois par compte et par mois (mise a jour atomique)."""
    batch, applied = [], 0
    for entry in db.ecritures.find({"periode": period}, {"compteId": 1, "net": 1}):
        batch.append(UpdateOne(
            {"_id": entry["compteId"], "periodesAppliquees": {"$ne": period}},
            {"$inc": {"solde": entry["net"]},
             "$addToSet": {"periodesAppliquees": period}}))
        if len(batch) == size:
            applied += db.comptes.bulk_write(batch, ordered=False).modified_count
            batch = []
    if batch:
        applied += db.comptes.bulk_write(batch, ordered=False).modified_count
    return applied


def summary(db, period):
    print("ecritures :", db.ecritures.count_documents({"periode": period}),
          "| erreurs :", db.cloture_erreur.count_documents({"periode": period}))
