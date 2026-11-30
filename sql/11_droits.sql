-- Phase 5 (2/2) : droits des roles. A executer en root, APRES 05 et 06.
USE clotera_db;

DROP PROCEDURE IF EXISTS sp_modifier_taux;
DELIMITER $$
-- Seule facon pour l'admin de changer les taux : controlee et tracee
CREATE DEFINER = 'clotera_definer'@'localhost' PROCEDURE sp_modifier_taux(
    IN p_code VARCHAR(20), IN p_taux_c DECIMAL(8,6), IN p_taux_d DECIMAL(8,6),
    IN p_frais DECIMAL(12,2), IN p_seuil DECIMAL(12,2))
SQL SECURITY DEFINER
BEGIN
    DECLARE v_avant TEXT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    SET v_avant = (SELECT CONCAT_WS(' / ', taux_crediteur, taux_debiteur,
                          frais_fixes, IFNULL(seuil_exoneration, 'aucun'))
                   FROM type_compte WHERE code = p_code FOR UPDATE);
    IF v_avant IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : type de compte inconnu';
    END IF;

    UPDATE type_compte
    SET taux_crediteur = p_taux_c, taux_debiteur = p_taux_d,
        frais_fixes = p_frais, seuil_exoneration = p_seuil
    WHERE code = p_code;

    INSERT INTO journal_audit (utilisateur, action, details)
    VALUES (USER(), 'TAUX_MODIFIES', CONCAT(p_code, ' | avant: ', v_avant,
            ' | apres: ', CONCAT_WS(' / ', p_taux_c, p_taux_d, p_frais,
                                    IFNULL(p_seuil, 'aucun'))));
    COMMIT;
END$$
DELIMITER ;

GRANT EXECUTE ON PROCEDURE clotera_db.sp_traiter_compte TO 'clotera_definer'@'localhost';
GRANT EXECUTE ON PROCEDURE clotera_db.sp_cloture_mensuelle TO 'clotera_definer'@'localhost';
GRANT EXECUTE ON PROCEDURE clotera_db.sp_modifier_taux TO 'clotera_definer'@'localhost';

-- Lecture commune aux trois roles
GRANT SELECT ON clotera_db.client TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.compte TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.type_compte TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.operation TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.cloture_mensuelle TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.cloture_compte TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.cloture_erreur TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.v_ecart_comptes TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.v_rapport_cloture TO 'clotera_admin','clotera_operateur','clotera_auditeur';
GRANT SELECT ON clotera_db.v_comptes_erreur TO 'clotera_admin','clotera_operateur','clotera_auditeur';

-- Droits particuliers
GRANT EXECUTE ON PROCEDURE clotera_db.sp_cloture_mensuelle TO 'clotera_admin','clotera_operateur';
GRANT EXECUTE ON PROCEDURE clotera_db.sp_modifier_taux TO 'clotera_admin';
GRANT SELECT ON clotera_db.journal_audit TO 'clotera_admin','clotera_auditeur';
GRANT SELECT ON clotera_db.parametre TO 'clotera_admin';
