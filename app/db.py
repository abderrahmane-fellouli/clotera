"""Acces a MySQL. Les droits sont controles par MySQL (roles), pas par l'interface."""
import mysql.connector

CONFIG = {"host": "localhost", "database": "clotera_db",
          "connection_timeout": 5, "autocommit": True}
ROLES = {"clotera_admin": "admin", "clotera_operateur": "operateur",
         "clotera_auditeur": "auditeur"}


class Session:
    def __init__(self, user, password):
        # le mot de passe reste en memoire seulement (2e connexion pour la cloture)
        self._args = dict(CONFIG, user=user, password=password)
        self.user = user
        self.cnx = mysql.connector.connect(**self._args)
        current = str(self.query("SELECT CURRENT_ROLE() AS r")[0]["r"])
        self.role = next((v for k, v in ROLES.items() if k in current), None)
        if self.role is None:
            self.close()
            raise PermissionError("Ce compte n'a aucun role Clotera.")

    def query(self, sql, params=()):
        """Requete parametree : les valeurs ne sont jamais collees dans le SQL."""
        self.cnx.ping(reconnect=True, attempts=2)
        cursor = self.cnx.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def _call(cnx, name, args):
        cursor = cnx.cursor()
        try:
            cursor.callproc(name, args)
            for result in cursor.stored_results():
                result.fetchall()
        finally:
            cursor.close()

    def run_closing(self, period):
        """Appelee dans un thread : utilise sa propre connexion."""
        cnx = mysql.connector.connect(**self._args)
        try:
            self._call(cnx, "sp_cloture_mensuelle", [period])
        finally:
            cnx.close()

    def change_rates(self, code, credit, debit, fee, limit):
        self.cnx.ping(reconnect=True, attempts=2)
        self._call(self.cnx, "sp_modifier_taux", [code, credit, debit, fee, limit])

    def close(self):
        self.cnx.close()


def message(error):
    """Message lisible pour l'utilisateur."""
    code = getattr(error, "errno", None)
    if code == 1045:
        return "Utilisateur ou mot de passe incorrect."
    if code == 3955:
        return "Compte verrouille apres plusieurs essais. Contactez l'administrateur."
    if code in (1142, 1143, 1370):
        return "Acces refuse : votre role n'autorise pas cette action."
    if code == 1644:
        return error.msg
    if code in (2003, 2013, 2055):
        return "Impossible de joindre MySQL. Verifiez que le service est lance."
    return f"Erreur : {error}"
