"""Phase 7 : compare curseur, ensembliste, MongoDB M1 et M2 sur N comptes.
Usage : python tools/benchmark.py 1000      (essai)
        python tools/benchmark.py 100000    (mesure finale)
ATTENTION : supprime et recree UNIQUEMENT les bases de mesure
clotera_bench_cur, clotera_bench_set (MySQL), clotera_bench_m1, clotera_bench_m2 (MongoDB)."""
import sys
import threading
import time
from datetime import datetime
from getpass import getpass
from pathlib import Path

import mysql.connector

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "mongo"), str(ROOT / "tools")]
import charger
import m1_pipeline
import m2_bulk
from build_db import statements
from commun import database, dec

CUR, SET = "clotera_bench_cur", "clotera_bench_set"
M1, M2 = "clotera_bench_m1", "clotera_bench_m2"
PERIOD = "2026-10"


def say(*text):
    print(datetime.now().strftime("%H:%M:%S"), *text, flush=True)


def connect(password, **options):
    return mysql.connector.connect(host="localhost", user="root", password=password,
                                   autocommit=True, **options)


def execute(cursor, sql):
    cursor.execute(sql)
    return cursor.fetchall() if cursor.with_rows else []


def script(cursor, file, base):
    text = (ROOT / "sql" / file).read_text(encoding="utf-8-sig")
    # les bases de mesure n'utilisent pas le compte definer de clotera_db
    text = text.replace("DEFINER = 'clotera_definer'@'localhost' ", "")
    for statement in statements(text.replace("clotera_db", base)):
        execute(cursor, statement)


def generate(cursor, count):
    """Donnees calculees a partir de l'identifiant : identiques a chaque fois."""
    for sql in [
        "INSERT INTO type_compte VALUES "
        "('COURANT','Compte courant',0,0.12,15,10000),"
        "('EPARGNE','Compte epargne',0.025,0.14,0,NULL)",
        "INSERT INTO parametre VALUES ('taille_lot', 1000)",
        "INSERT INTO client VALUES (1,'TEST','Mesure','1990-01-01','Fes')",
        "SET SESSION cte_max_recursion_depth = 1000001",
        f"""INSERT INTO compte (id_compte,id_client,type_compte,solde,date_ouverture)
            WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL
                                 SELECT i + 1 FROM n WHERE i < {count})
            SELECT i, 1, IF(MOD(i,3)=0,'EPARGNE','COURANT'), 0,
                   IF(MOD(i,50)=0, DATE '2026-10-01' + INTERVAL MOD(i DIV 50,28) DAY,
                      DATE '2025-01-01') FROM n""",
        """INSERT INTO operation (id_compte,type_operation,montant,date_operation)
           SELECT id_compte, 'DEPOT', 1000 + MOD(id_compte*37, 2000000)/100,
                  TIMESTAMP(date_ouverture, '09:00:00') FROM compte""",
        """INSERT INTO operation (id_compte,type_operation,montant,date_operation)
           SELECT id_compte, 'RETRAIT', 1 + MOD(id_compte*53, 1500000)/100,
                  GREATEST(TIMESTAMP(date_ouverture, '10:00:00'),
                    TIMESTAMP(DATE '2026-10-03' + INTERVAL MOD(id_compte,12) DAY,
                              '10:00:00')) FROM compte""",
        """INSERT INTO operation (id_compte,type_operation,montant,date_operation)
           SELECT id_compte, 'DEPOT', 1 + MOD(id_compte*29, 500000)/100,
                  GREATEST(TIMESTAMP(date_ouverture, '11:00:00'),
                    TIMESTAMP(DATE '2026-10-18' + INTERVAL MOD(id_compte,12) DAY,
                              '11:00:00')) FROM compte""",
        """UPDATE compte c JOIN (SELECT id_compte,
             SUM(IF(type_operation='DEPOT', montant, -montant)) AS s
             FROM operation GROUP BY id_compte) o USING (id_compte)
           SET c.solde = o.s""",
        # anomalies volontaires : 1 compte sur 10 000 a un solde faux
        "UPDATE compte SET solde = solde + 1 WHERE MOD(id_compte, 10000) = 7",
    ]:
        execute(cursor, sql)


def prepare(cursor, base, count):
    execute(cursor, f"DROP DATABASE IF EXISTS {base}")
    script(cursor, "01_schema.sql", base)
    script(cursor, "03_fonctions.sql", base)
    generate(cursor, count)
    script(cursor, "05_procedure.sql", base)
    script(cursor, "12_ensembliste.sql", base)
    execute(cursor, "ANALYZE TABLE compte, operation")


def log_sizes(cursor):
    redo = int(execute(cursor, "SHOW GLOBAL STATUS LIKE 'Innodb_os_log_written'")[0][1])
    binlog = None
    if execute(cursor, "SELECT @@log_bin")[0][0]:
        binlog = sum(int(row[1]) for row in execute(cursor, "SHOW BINARY LOGS"))
    return redo, binlog


class Monitor(threading.Thread):
    """Observe depuis une 2e connexion : le compte temoin est-il bloque ?"""

    def __init__(self, password, base, witness, thread_id):
        super().__init__(daemon=True)
        self.cnx = connect(password, database=base)
        self.cnx.autocommit = False
        self.witness, self.thread_id = witness, thread_id
        self.stop = threading.Event()
        self.rows = self.samples = self.blocked = 0
        self.longest = 0.0
        self.failure = None

    def run(self):
        cursor = self.cnx.cursor()
        since = None
        try:
            while not self.stop.is_set():
                now = time.perf_counter()
                try:
                    execute(cursor, "SELECT id_compte FROM compte WHERE id_compte = "
                                    f"{self.witness} FOR UPDATE NOWAIT")
                    since = None
                except mysql.connector.Error as error:
                    if error.errno != 3572:  # 3572 = ligne deja verrouillee
                        raise
                    self.blocked += 1
                    since = since or now
                    self.longest = max(self.longest, time.perf_counter() - since)
                self.cnx.rollback()
                found = execute(cursor, "SELECT trx_rows_locked FROM "
                                "information_schema.innodb_trx "
                                f"WHERE trx_mysql_thread_id = {self.thread_id}")
                self.cnx.rollback()
                self.rows = max([self.rows] + [r[0] for r in found])
                self.samples += 1
                self.stop.wait(0.1)
        except Exception as error:
            self.failure = error


def measure_mysql(password, base, procedure, witness):
    cnx = connect(password, database=base)
    cursor = cnx.cursor()
    redo, binlog = log_sizes(cursor)
    monitor = Monitor(password, base, witness, cnx.connection_id)
    monitor.start()
    started = time.perf_counter()
    cursor.callproc(procedure, ("2026-10-01",))
    for result in cursor.stored_results():
        result.fetchall()
    elapsed = time.perf_counter() - started
    monitor.stop.set()
    monitor.join()
    redo2, binlog2 = log_sizes(cursor)
    cnx.close()
    if monitor.failure:
        print("Attention, mesure des verrous incomplete :", monitor.failure)
    mo = lambda value: f"{value / 1048576:.1f} Mo"
    return dict(
        temps=f"{elapsed:.1f} s",
        bloque="non mesure" if monitor.failure else f"{monitor.longest:.1f} s",
        lignes="non mesure" if monitor.failure else str(monitor.rows),
        redo=mo(redo2 - redo),
        binlog="desactive" if binlog is None else mo(binlog2 - binlog))


def measure_mongo(name, run):
    db = database(name)
    started = time.perf_counter()
    run(db, PERIOD)
    return dict(temps=f"{time.perf_counter() - started:.1f} s", bloque="non mesure",
                lignes="non mesure", redo="non mesure", binlog="non mesure")


def mysql_state(cursor, base):
    where = (f"FROM {base}.{{}} x JOIN {base}.cloture_mensuelle m USING (id_cloture) "
             "WHERE m.periode = '2026-10-01'")
    results = {r[0]: tuple(r[1:]) for r in execute(
        cursor, "SELECT x.id_compte, x.solde_moyen, x.interets, x.agios, x.frais "
        + where.format("cloture_compte"))}
    balances = dict(execute(cursor, f"SELECT id_compte, solde FROM {base}.compte"))
    errors = {r[0] for r in execute(
        cursor, "SELECT x.id_compte " + where.format("cloture_erreur"))}
    return results, balances, errors


def mongo_state(name):
    db = database(name)
    keys = ("soldeMoyen", "interets", "agios", "frais")
    return ({e["compteId"]: tuple(dec(e[k]) for k in keys)
             for e in db.ecritures.find({"periode": PERIOD})},
            {a["_id"]: dec(a["solde"]) for a in db.comptes.find()},
            {e["compteId"] for e in db.cloture_erreur.find({"periode": PERIOD})})


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() \
            or not 100 <= int(sys.argv[1]) <= 200000:
        sys.exit(__doc__)
    count = int(sys.argv[1])
    password = getpass("Mot de passe root MySQL : ")
    cnx = connect(password)
    cursor = cnx.cursor()
    for base in (CUR, SET):
        say("Preparation de", base, f"({count} comptes)")
        prepare(cursor, base, count)
    for name in (M1, M2):
        say("Chargement MongoDB", name)
        loader = connect(password)
        charger.load(loader, CUR, name)  # avant toute cloture
        loader.close()

    witness = count // 2
    table = {}
    say("Mesure 1/4 : curseur (le plus long)")
    table["MySQL curseur"] = measure_mysql(password, CUR, "sp_cloture_mensuelle", witness)
    say("  ", table["MySQL curseur"]["temps"])
    say("Mesure 2/4 : ensembliste")
    table["MySQL ensembliste"] = measure_mysql(password, SET, "sp_cloture_ensembliste",
                                               witness)
    say("  ", table["MySQL ensembliste"]["temps"])
    say("Mesure 3/4 : MongoDB agregation")
    table["MongoDB M1 agregation"] = measure_mongo(M1, m1_pipeline.run)
    say("  ", table["MongoDB M1 agregation"]["temps"])
    say("Mesure 4/4 : MongoDB bulkWrite")
    table["MongoDB M2 bulkWrite"] = measure_mongo(M2, m2_bulk.run)
    say("  ", table["MongoDB M2 bulkWrite"]["temps"])

    say("Verification : chaque version contre le curseur")
    reference = mysql_state(cursor, CUR)
    checks = {"MySQL curseur": "reference",
              "MySQL ensembliste": mysql_state(cursor, SET),
              "MongoDB M1 agregation": mongo_state(M1),
              "MongoDB M2 bulkWrite": mongo_state(M2)}
    for label, state in checks.items():
        table[label]["resultat"] = (state if state == "reference"
                                    else "IDENTIQUE" if state == reference else "DIFFERENT")
    version = execute(cursor, "SELECT VERSION()")[0][0]
    cnx.close()

    lines = [f"# Mesures sur {count} comptes ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"MySQL {version}. Resultats : {len(reference[0])} comptes calcules, "
             f"{len(reference[2])} erreurs. Une seule execution par version.", "",
             "| Version | Temps | Compte temoin bloque (plus longue duree) "
             "| Lignes verrouillees (max observe) | Redo log | Binlog | Resultat |",
             "|---|---|---|---|---|---|---|"]
    for label, row in table.items():
        lines.append("| " + " | ".join([label] + [row[k] for k in (
            "temps", "bloque", "lignes", "redo", "binlog", "resultat")]) + " |")
    report = "\n".join(lines) + "\n"
    folder = ROOT / "docs"
    folder.mkdir(exist_ok=True)
    path = folder / f"resultats_benchmark_{count}.md"
    path.write_text(report, encoding="utf-8")
    print("\n" + report)
    print("Enregistre dans", path)


if __name__ == "__main__":
    main()
