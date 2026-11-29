-- Test 2 : reprise, controles, puis second lancement (refus ATTENDU)
USE clotera_db;
SELECT '1) reprise : TERMINEE, 13 comptes, 11 traites, 2 erreurs' AS etape;
CALL sp_cloture_mensuelle('2026-10-01');

SELECT '2) soldes : 13 lignes OK' AS etape;
WITH attendu AS (
    SELECT 101 AS id, 12500.00 AS solde UNION ALL SELECT 102,-303.57
    UNION ALL SELECT 103,64000.00 UNION ALL SELECT 104,3185.00
    UNION ALL SELECT 105,55116.78 UNION ALL SELECT 106,4785.00
    UNION ALL SELECT 107,-15.00 UNION ALL SELECT 108,-1214.27
    UNION ALL SELECT 201,3985.00 UNION ALL SELECT 202,-615.00
    UNION ALL SELECT 203,6006.16 UNION ALL SELECT 901,999.00
    UNION ALL SELECT 902,9999999999.00)
SELECT a.id, c.solde, IF(c.solde <=> a.solde, 'OK', 'ECHEC') AS resultat
FROM attendu a LEFT JOIN compte c ON c.id_compte = a.id ORDER BY a.id;

SELECT '3) rapport : COURANT frais 75 ; EPARGNE 122.94 et 17.84 ; ecart 0' AS etape;
SELECT * FROM v_rapport_cloture ORDER BY type_compte;

SELECT '4) erreurs : 901 et 902' AS etape;
SELECT id_compte, code_mysql, message FROM v_comptes_erreur ORDER BY id_compte;

SELECT '5) erreur attendue : periode deja cloturee' AS etape;
CALL sp_cloture_mensuelle('2026-10-01');

SELECT '6) attendu : 9 ecritures, 11 resultats, 2 erreurs, 0 orpheline' AS etape;
SELECT
 (SELECT COUNT(*) FROM operation WHERE id_cloture IS NOT NULL) AS ecritures,
 (SELECT COUNT(*) FROM cloture_compte) AS resultats,
 (SELECT COUNT(*) FROM cloture_erreur) AS erreurs,
 (SELECT COUNT(*) FROM operation o LEFT JOIN cloture_compte cc
    ON cc.id_cloture = o.id_cloture AND cc.id_compte = o.id_compte
  WHERE o.id_cloture IS NOT NULL AND cc.id_compte IS NULL) AS orphelines;
