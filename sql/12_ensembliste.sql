-- Phase 6 : version ENSEMBLISTE (INSERT ... SELECT, UPDATE + JOIN, fenetrage)
-- Une seule transaction : tout est enregistre, ou rien.
SET NAMES utf8mb4;
USE clotera_db;
SET SESSION sql_mode = 'STRICT_TRANS_TABLES,ONLY_FULL_GROUP_BY,NO_ENGINE_SUBSTITUTION,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_DATE,NO_ZERO_IN_DATE';
DROP PROCEDURE IF EXISTS sp_cloture_ensembliste;
DELIMITER $$
CREATE PROCEDURE sp_cloture_ensembliste(IN p_periode DATE)
BEGIN
    DECLARE v_fin DATE;
    DECLARE v_id INT DEFAULT NULL;
    DECLARE v_statut VARCHAR(10) DEFAULT NULL;
    DECLARE v_dernier INT DEFAULT 0;
    DECLARE v_ok, v_ko INT DEFAULT 0;
    DECLARE v_isolation VARCHAR(30) DEFAULT @@SESSION.transaction_isolation;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        SET SESSION transaction_isolation = v_isolation;
        DO RELEASE_LOCK('clotera_cloture');
        RESIGNAL;
    END;

    IF IFNULL(GET_LOCK('clotera_cloture', 0), 0) <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : une autre cloture est en cours';
    END IF;
    SET SESSION transaction_isolation = 'READ-COMMITTED';

    IF p_periode IS NULL OR DAYOFMONTH(p_periode) <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : la periode doit etre le 1er du mois';
    END IF;
    SET v_fin = LAST_DAY(p_periode);
    IF v_fin >= CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : mois non termine';
    END IF;
    SET v_id = (SELECT id_cloture FROM cloture_mensuelle WHERE periode = p_periode);
    SET v_statut = (SELECT statut FROM cloture_mensuelle WHERE periode = p_periode);
    IF v_statut = 'TERMINEE' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : periode deja cloturee';
    END IF;
    IF EXISTS (SELECT 1 FROM cloture_mensuelle WHERE periode > p_periode) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : un mois plus recent a deja une cloture';
    END IF;
    IF EXISTS (SELECT 1 FROM cloture_mensuelle
               WHERE periode <> p_periode AND statut <> 'TERMINEE') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : une autre periode est inachevee';
    END IF;
    -- reprise possible d'une cloture partielle laissee par la version curseur
    SET v_dernier = IFNULL((SELECT dernier_id_compte FROM cloture_mensuelle
                            WHERE id_cloture = v_id), 0);

    DROP TEMPORARY TABLE IF EXISTS tmp_eligibles, tmp_sommes, tmp_jours,
                                   tmp_mouvements, tmp_moyen, tmp_calcul;
    CREATE TEMPORARY TABLE tmp_eligibles (
        id_compte INT PRIMARY KEY, type_compte VARCHAR(20) NOT NULL,
        solde DECIMAL(20,2) NOT NULL, depart DATE NOT NULL);
    CREATE TEMPORARY TABLE tmp_sommes (
        id_compte INT PRIMARY KEY, total DECIMAL(20,2) NOT NULL,
        initial DECIMAL(20,2) NOT NULL);
    CREATE TEMPORARY TABLE tmp_jours (jour DATE PRIMARY KEY);
    CREATE TEMPORARY TABLE tmp_mouvements (
        id_compte INT NOT NULL, jour DATE NOT NULL, total DECIMAL(20,2) NOT NULL,
        PRIMARY KEY (id_compte, jour));
    CREATE TEMPORARY TABLE tmp_moyen (
        id_compte INT PRIMARY KEY, nb_jours INT NOT NULL, moyen DECIMAL(14,2) NOT NULL);
    CREATE TEMPORARY TABLE tmp_calcul (
        id_compte INT PRIMARY KEY, nb_jours INT, moyen DECIMAL(14,2),
        taux DECIMAL(8,6), interets DECIMAL(14,2), agios DECIMAL(14,2),
        frais DECIMAL(14,2), avant DECIMAL(20,2), apres DECIMAL(20,2));

    INSERT INTO tmp_jours
    WITH RECURSIVE j AS (
        SELECT p_periode AS jour
        UNION ALL SELECT jour + INTERVAL 1 DAY FROM j WHERE jour < v_fin)
    SELECT jour FROM j;

    START TRANSACTION;
    IF v_id IS NULL THEN
        INSERT INTO cloture_mensuelle (periode, nb_comptes, lance_par)
        SELECT p_periode, COUNT(*), USER() FROM compte
        WHERE statut = 'ACTIF' AND date_ouverture <= v_fin;
        SET v_id = LAST_INSERT_ID();
    END IF;

    -- comptes a traiter, verrouilles jusqu'au COMMIT
    INSERT INTO tmp_eligibles
    SELECT id_compte, type_compte, solde, GREATEST(date_ouverture, p_periode)
    FROM compte
    WHERE statut = 'ACTIF' AND date_ouverture <= v_fin AND id_compte > v_dernier
    FOR UPDATE;

    INSERT INTO tmp_sommes
    SELECT e.id_compte,
           IFNULL(SUM(IF(o.type_operation='DEPOT', o.montant, -o.montant)), 0),
           IFNULL(SUM(CASE WHEN o.date_operation >= e.depart THEN 0
                           WHEN o.type_operation='DEPOT' THEN o.montant
                           ELSE -o.montant END), 0)
    FROM tmp_eligibles e LEFT JOIN operation o ON o.id_compte = e.id_compte
    GROUP BY e.id_compte;

    -- anomalie 1 : solde incoherent (filtre AVANT les instructions de masse)
    INSERT INTO cloture_erreur (id_cloture,id_compte,code_sql,code_mysql,message)
    SELECT v_id, e.id_compte, '45000', 1644, 'Solde incoherent avec les operations'
    FROM tmp_eligibles e JOIN tmp_sommes s ON s.id_compte = e.id_compte
    WHERE e.solde <> s.total;
    SET v_ko = ROW_COUNT();
    DELETE e FROM tmp_eligibles e JOIN tmp_sommes s ON s.id_compte = e.id_compte
    WHERE e.solde <> s.total;

    INSERT INTO tmp_mouvements
    SELECT o.id_compte, DATE(o.date_operation),
           SUM(IF(o.type_operation='DEPOT', o.montant, -o.montant))
    FROM operation o JOIN tmp_eligibles e ON e.id_compte = o.id_compte
    WHERE o.date_operation >= e.depart
      AND o.date_operation < v_fin + INTERVAL 1 DAY
      AND (o.id_cloture IS NULL OR o.id_cloture <> v_id)
    GROUP BY o.id_compte, DATE(o.date_operation);

    -- solde de chaque jour par fonction de fenetrage, puis moyenne
    INSERT INTO tmp_moyen
    SELECT id_compte, COUNT(*), ROUND(SUM(solde_jour) / COUNT(*), 2)
    FROM (
        SELECT e.id_compte,
               s.initial + SUM(IFNULL(m.total, 0))
                   OVER (PARTITION BY e.id_compte ORDER BY j.jour) AS solde_jour
        FROM tmp_eligibles e
        JOIN tmp_sommes s ON s.id_compte = e.id_compte
        JOIN tmp_jours j ON j.jour >= e.depart
        LEFT JOIN tmp_mouvements m ON m.id_compte = e.id_compte AND m.jour = j.jour
    ) AS jours_comptes
    GROUP BY id_compte;

    INSERT INTO tmp_calcul
    SELECT x.id_compte, x.nb_jours, x.moyen, x.taux, x.interets, x.agios, x.frais,
           x.solde, x.solde + x.interets - x.agios - x.frais
    FROM (
        SELECT e.id_compte, a.nb_jours, a.moyen, e.solde,
               CASE WHEN a.moyen > 0 THEN t.taux_crediteur
                    WHEN a.moyen < 0 THEN t.taux_debiteur ELSE 0 END AS taux,
               IF(a.moyen > 0, fn_interets(a.moyen, t.taux_crediteur, a.nb_jours), 0) AS interets,
               IF(a.moyen < 0, fn_interets(-a.moyen, t.taux_debiteur, a.nb_jours), 0) AS agios,
               IF(t.seuil_exoneration IS NOT NULL AND a.moyen >= t.seuil_exoneration,
                  0, t.frais_fixes) AS frais
        FROM tmp_eligibles e
        JOIN tmp_moyen a ON a.id_compte = e.id_compte
        JOIN type_compte t ON t.code = e.type_compte
    ) AS x;

    -- anomalie 2 : le nouveau solde depasse DECIMAL(12,2)
    INSERT INTO cloture_erreur (id_cloture,id_compte,code_sql,code_mysql,message)
    SELECT v_id, id_compte, '22003', 1264, 'Out of range value for column ''solde'''
    FROM tmp_calcul WHERE ABS(apres) > 9999999999.99;
    SET v_ko = v_ko + ROW_COUNT();
    DELETE FROM tmp_calcul WHERE ABS(apres) > 9999999999.99;

    INSERT INTO cloture_compte
    SELECT v_id, id_compte, nb_jours, moyen, taux, interets, agios, frais, avant, apres
    FROM tmp_calcul;
    SET v_ok = ROW_COUNT();

    INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
    SELECT id_compte, 'DEPOT', 'INTERET', interets, TIMESTAMP(v_fin,'23:59:59'), v_id
    FROM tmp_calcul WHERE interets > 0;
    INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
    SELECT id_compte, 'RETRAIT', 'AGIOS', agios, TIMESTAMP(v_fin,'23:59:59'), v_id
    FROM tmp_calcul WHERE agios > 0;
    INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
    SELECT id_compte, 'RETRAIT', 'FRAIS', frais, TIMESTAMP(v_fin,'23:59:59'), v_id
    FROM tmp_calcul WHERE frais > 0;

    UPDATE compte c JOIN tmp_calcul t ON t.id_compte = c.id_compte
    SET c.solde = t.apres;

    UPDATE cloture_mensuelle
    SET statut = 'TERMINEE', date_fin = NOW(),
        nb_traites = nb_traites + v_ok, nb_erreurs = nb_erreurs + v_ko,
        dernier_id_compte = GREATEST(dernier_id_compte,
            IFNULL((SELECT MAX(id_compte) FROM compte
                    WHERE statut='ACTIF' AND date_ouverture <= v_fin), 0))
    WHERE id_cloture = v_id;
    INSERT INTO journal_audit (utilisateur, action, details)
    VALUES (USER(), 'CLOTURE_ENSEMBLISTE', CONCAT('periode ', p_periode));
    COMMIT;

    SET SESSION transaction_isolation = v_isolation;
    DO RELEASE_LOCK('clotera_cloture');
    SELECT periode, statut, nb_comptes, nb_traites, nb_erreurs
    FROM cloture_mensuelle WHERE id_cloture = v_id;
END$$
DELIMITER ;
