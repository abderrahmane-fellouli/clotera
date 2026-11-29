-- Test 1 : interruption au compte 105 (interblocage SIMULE), a lancer UNE fois,
-- avant toute cloture d'octobre. Deux erreurs sont ATTENDUES.
USE clotera_db;
DROP TRIGGER IF EXISTS trg_test_panne;
DELIMITER $$
CREATE TRIGGER trg_test_panne BEFORE INSERT ON cloture_compte FOR EACH ROW
BEGIN
    IF NEW.id_compte = 105 THEN
        SIGNAL SQLSTATE '40001'
            SET MYSQL_ERRNO = 1213, MESSAGE_TEXT = 'TEST : interblocage simule';
    END IF;
END$$
DELIMITER ;

SELECT '1) erreur attendue : interblocage simule' AS etape;
CALL sp_cloture_mensuelle('2026-10-01');
DROP TRIGGER trg_test_panne;

SELECT '2) attendu : PARTIELLE, 103, 3 traites, 0 erreur' AS etape;
SELECT statut, dernier_id_compte, nb_comptes, nb_traites, nb_erreurs
FROM cloture_mensuelle WHERE periode = '2026-10-01';

SELECT '3) attendu : 102 = -303.57, 104 = 3200.00 (annule)' AS etape;
SELECT id_compte, solde FROM compte WHERE id_compte IN (102,104,105);

SELECT '4) erreur attendue : taux non modifiables' AS etape;
UPDATE type_compte SET frais_fixes = frais_fixes WHERE code = 'COURANT';
