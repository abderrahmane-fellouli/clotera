"""Cree une base MySQL de TEST (donnees initiales, octobre non cloture).
Usage : python tools/build_db.py clotera_set
Ne touche jamais clotera_db ; refuse une base qui existe deja."""
import re
import sys
from getpass import getpass
from pathlib import Path

SQL = Path(__file__).resolve().parent.parent / "sql"
FILES = ["01_schema.sql", "02_donnees_test.sql", "03_fonctions.sql",
         "12_ensembliste.sql"]


def statements(text):
    """Decoupe un fichier SQL en tenant compte de DELIMITER."""
    delimiter, buffer = ";", []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split()[1]
            continue
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        buffer.append(line)
        if not stripped.startswith("--") and stripped.endswith(delimiter):
            yield "\n".join(buffer).rstrip()[:-len(delimiter)]
            buffer = []


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"clotera_[a-z0-9_]+", sys.argv[1]) \
            or sys.argv[1] == "clotera_db":
        sys.exit("Usage : python tools/build_db.py clotera_set   (jamais clotera_db)")
    name = sys.argv[1]
    import mysql.connector
    cnx = mysql.connector.connect(host="localhost", user="root",
                                  password=getpass("Mot de passe root : "))
    cursor = cnx.cursor()
    cursor.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name=%s",
                   (name,))
    if cursor.fetchall():
        sys.exit(f"La base {name} existe deja : choisissez un autre nom.")
    for file in FILES:
        text = (SQL / file).read_text(encoding="utf-8-sig").replace("clotera_db", name)
        for statement in statements(text):
            cursor.execute(statement)
            if cursor.with_rows:
                cursor.fetchall()
        print("OK", file)
    cnx.commit()
    cnx.close()
    print(f"Base {name} prete.")


if __name__ == "__main__":
    main()
