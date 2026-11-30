-- Phase 5 (1/2) : compte "definer" restreint et roles. A executer en root.
-- Aucun mot de passe dans ce fichier.
USE clotera_db;

-- Compte technique : verrouille, personne ne peut s'y connecter.
-- Les procedures de cloture s'executent avec SES droits.
CREATE USER IF NOT EXISTS 'clotera_definer'@'localhost'
    IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;

GRANT SELECT ON clotera_db.* TO 'clotera_definer'@'localhost';
GRANT UPDATE (solde) ON clotera_db.compte TO 'clotera_definer'@'localhost';
GRANT INSERT ON clotera_db.operation TO 'clotera_definer'@'localhost';
GRANT INSERT ON clotera_db.cloture_compte TO 'clotera_definer'@'localhost';
GRANT INSERT ON clotera_db.cloture_erreur TO 'clotera_definer'@'localhost';
GRANT INSERT ON clotera_db.journal_audit TO 'clotera_definer'@'localhost';
GRANT INSERT, UPDATE ON clotera_db.cloture_mensuelle TO 'clotera_definer'@'localhost';
GRANT UPDATE (taux_crediteur, taux_debiteur, frais_fixes, seuil_exoneration)
    ON clotera_db.type_compte TO 'clotera_definer'@'localhost';
GRANT EXECUTE ON FUNCTION clotera_db.fn_solde_moyen TO 'clotera_definer'@'localhost';
GRANT EXECUTE ON FUNCTION clotera_db.fn_interets TO 'clotera_definer'@'localhost';

CREATE ROLE IF NOT EXISTS 'clotera_admin', 'clotera_operateur', 'clotera_auditeur';
