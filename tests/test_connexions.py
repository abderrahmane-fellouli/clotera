"""Phase 0 final check: Python can reach MySQL and MongoDB. Read-only."""
from getpass import getpass

import mysql.connector
from pymongo import MongoClient

user = input("MySQL user [root]: ").strip() or "root"
password = getpass("MySQL password (nothing appears while typing): ")

try:
    connection = mysql.connector.connect(
        host="127.0.0.1", port=3306, user=user, password=password,
        connection_timeout=5)
    cursor = connection.cursor()
    cursor.execute("SELECT VERSION()")
    print("MySQL OK - version", cursor.fetchone()[0])
    connection.close()
except Exception as error:
    print("MySQL FAILED:", error)

try:
    with MongoClient("mongodb://localhost:27017",
                     serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        print("MongoDB OK - version", client.server_info()["version"])
except Exception as error:
    print("MongoDB FAILED:", error)
