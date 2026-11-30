"""Copie les donnees INITIALES de MySQL vers MongoDB (Decimal128).
Usage : python mongo/charger.py clotera_m1 [base_mysql_source]
ATTENTION : remplace la base MongoDB nommee (base de test uniquement)."""
import sys
from datetime import datetime
from getpass import getpass

import mysql.connector

from commun import d128, database


def load(cnx, source, target):
    """Remplace la base MongoDB 'target' par les donnees initiales de MySQL."""
    db = database(target)
    cnx.database = source
    db.client.drop_database(target)

    def copy(sql, collection, convert, size=5000):
        cursor = cnx.cursor(dictionary=True)
        cursor.execute(sql)
        count = 0
        while rows := cursor.fetchmany(size):
            db[collection].insert_many([convert(r) for r in rows], ordered=False)
            count += len(rows)
        cursor.close()
        print(collection, ":", count)

    copy("SELECT * FROM type_compte", "types_compte", lambda r: {
        "_id": r["code"], "tauxCrediteur": d128(r["taux_crediteur"]),
        "tauxDebiteur": d128(r["taux_debiteur"]), "fraisFixes": d128(r["frais_fixes"]),
        "seuilExoneration": None if r["seuil_exoneration"] is None
        else d128(r["seuil_exoneration"])})

    # solde initial = solde actuel moins les ecritures de cloture deja passees dans MySQL
    copy("""SELECT c.id_compte, c.type_compte, c.statut, c.date_ouverture,
            c.solde - IFNULL(x.net, 0) AS solde
            FROM compte c LEFT JOIN (
              SELECT id_compte, SUM(IF(type_operation='DEPOT', montant, -montant)) AS net
              FROM operation WHERE id_cloture IS NOT NULL GROUP BY id_compte) x
            ON x.id_compte = c.id_compte""", "comptes", lambda r: {
        "_id": r["id_compte"], "type": r["type_compte"], "statut": r["statut"],
        "dateOuverture": datetime.combine(r["date_ouverture"], datetime.min.time()),
        "solde": d128(r["solde"]), "periodesAppliquees": []})

    copy("""SELECT id_compte, type_operation, montant, date_operation FROM operation
            WHERE motif = 'NORMALE'""", "operations", lambda r: {
        "compteId": r["id_compte"], "type": r["type_operation"],
        "montant": d128(r["montant"]), "date": r["date_operation"]})

    db.operations.create_index("compteId")
    # M3 : un seul resultat par compte et par periode
    db.ecritures.create_index([("compteId", 1), ("periode", 1)], unique=True)
    db.cloture_erreur.create_index([("compteId", 1), ("periode", 1)], unique=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    connection = mysql.connector.connect(
        host="localhost", user="root", password=getpass("Mot de passe root MySQL : "))
    load(connection, sys.argv[2] if len(sys.argv) > 2 else "clotera_db", sys.argv[1])
    connection.close()
    print("MongoDB pret :", sys.argv[1])
