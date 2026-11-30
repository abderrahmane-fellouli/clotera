-- Phase 3 : procedures de cloture et protections
-- Executer 10_securite.sql AVANT (le compte definer doit exister).
-- Apres chaque execution de ce fichier, relancer 11_droits.sql.
-- Les DROP ci-dessous ne suppriment que du code, jamais des donnees.
SET NAMES utf8mb4;
USE clotera_db;
-- le mode strict est memorise avec les procedures (depassement = erreur)
SET SESSION sql_mode = 'STRICT_TRANS_TABLES,ONLY_FULL_GROUP_BY,NO_ENGINE_SUBSTITUTION,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_DATE,NO_ZERO_IN_DATE';

DROP PROCEDURE IF EXISTS sp_cloture_mensuelle;
DROP PROCEDURE IF EXISTS sp_traiter_compte;
DROP TRIGGER IF EXISTS trg_operation_insert;
DROP TRIGGER IF EXISTS trg_operation_update;
DROP TRIGGER IF EXISTS trg_operation_delete;
DROP TRIGGER IF EXISTS trg_type_update;
DROP TRIGGER IF EXISTS trg_type_delete;

DELIMITER $$

-- Traite UN compte. Ne fait ni COMMIT ni ROLLBACK : l'appelant decide.
CREATE DEFINER = 'clotera_definer'@'localhost' PROCEDURE sp_traiter_compte(IN p_cloture INT, IN p_compte INT,
                                   IN p_debut DATE, IN p_fin DATE)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_absent BOOLEAN DEFAULT FALSE;
    DECLARE v_type VARCHAR(20);
    DECLARE v_ouverture DATE;
    DECLARE v_solde, v_recalcule DECIMAL(20,2);
    DECLARE v_moyen, v_interets, v_agios, v_frais, v_net DECIMAL(14,2);
    DECLARE v_taux, v_taux_c, v_taux_d DECIMAL(8,6);
    DECLARE v_frais_fixes, v_seuil DECIMAL(12,2);
    DECLARE v_jours INT;
    DECLARE v_date DATETIME;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_absent = TRUE;

    -- FOR UPDATE : verrouille le compte jusqu'au COMMIT du lot
    SELECT type_compte, solde, date_ouverture INTO v_type, v_solde, v_ouverture
    FROM compte WHERE id_compte = p_compte AND statut = 'ACTIF' FOR UPDATE;
    IF v_absent THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Compte non eligible';
    END IF;

    SELECT IFNULL(SUM(IF(type_operation='DEPOT', montant, -montant)), 0)
    INTO v_recalcule FROM operation WHERE id_compte = p_compte;
    IF v_recalcule <> v_solde THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Solde incoherent avec les operations';
    END IF;

    SELECT taux_crediteur, taux_debiteur, frais_fixes, seuil_exoneration
    INTO v_taux_c, v_taux_d, v_frais_fixes, v_seuil
    FROM type_compte WHERE code = v_type;

    SET v_jours = DATEDIFF(p_fin, GREATEST(v_ouverture, p_debut)) + 1;
    SET v_moyen = fn_solde_moyen(p_compte, p_debut, p_fin);
    SET v_taux = CASE WHEN v_moyen > 0 THEN v_taux_c
                      WHEN v_moyen < 0 THEN v_taux_d ELSE 0 END;
    SET v_interets = IF(v_moyen > 0, fn_interets(v_moyen, v_taux, v_jours), 0);
    SET v_agios = IF(v_moyen < 0, fn_interets(-v_moyen, v_taux, v_jours), 0);
    SET v_frais = IF(v_seuil IS NOT NULL AND v_moyen >= v_seuil, 0, v_frais_fixes);
    SET v_net = v_interets - v_agios - v_frais;
    SET v_date = TIMESTAMP(p_fin, '23:59:59');

    UPDATE compte SET solde = solde + v_net WHERE id_compte = p_compte;

    INSERT INTO cloture_compte
    VALUES (p_cloture, p_compte, v_jours, v_moyen, v_taux, v_interets,
            v_agios, v_frais, v_solde, v_solde + v_net);

    IF v_interets > 0 THEN
        INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
        VALUES (p_compte,'DEPOT','INTERET',v_interets,v_date,p_cloture);
    END IF;
    IF v_agios > 0 THEN
        INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
        VALUES (p_compte,'RETRAIT','AGIOS',v_agios,v_date,p_cloture);
    END IF;
    IF v_frais > 0 THEN
        INSERT INTO operation (id_compte,type_operation,motif,montant,date_operation,id_cloture)
        VALUES (p_compte,'RETRAIT','FRAIS',v_frais,v_date,p_cloture);
    END IF;
END$$

-- Cloture d'un mois. A appeler en dehors de toute transaction.
CREATE DEFINER = 'clotera_definer'@'localhost' PROCEDURE sp_cloture_mensuelle(IN p_periode DATE)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_fin DATE;
    DECLARE v_id INT DEFAULT NULL;
    DECLARE v_statut VARCHAR(10) DEFAULT NULL;
    DECLARE v_taille, v_dernier INT;
    DECLARE v_demarre BOOLEAN DEFAULT FALSE;
    DECLARE v_isolation VARCHAR(30) DEFAULT @@SESSION.transaction_isolation;

    -- erreur globale : annuler le lot en cours, marquer PARTIELLE, liberer le verrou
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        IF v_demarre THEN
            UPDATE cloture_mensuelle SET statut = 'PARTIELLE' WHERE id_cloture = v_id;
            COMMIT;
        END IF;
        SET SESSION transaction_isolation = v_isolation;
        DO RELEASE_LOCK('clotera_cloture');
        RESIGNAL;
    END;

    -- un seul traitement a la fois. Si le verrou est pris,
    -- le refus est leve, et RELEASE_LOCK ne libere jamais le verrou d'un autre.
    IF IFNULL(GET_LOCK('clotera_cloture', 0), 0) <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : une autre cloture est en cours';
    END IF;

    -- chaque instruction lit les dernieres donnees validees
    SET SESSION transaction_isolation = 'READ-COMMITTED';

    IF p_periode IS NULL OR DAYOFMONTH(p_periode) <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : la periode doit etre le 1er du mois';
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
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : un mois plus recent a deja une cloture';
    END IF;
    IF EXISTS (SELECT 1 FROM cloture_mensuelle
               WHERE periode <> p_periode AND statut <> 'TERMINEE') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : une autre periode est inachevee';
    END IF;

    SET v_taille = IFNULL((SELECT valeur FROM parametre WHERE nom = 'taille_lot'), 1000);

    START TRANSACTION;
    IF v_id IS NULL THEN
        INSERT INTO cloture_mensuelle (periode, nb_comptes, lance_par)
        SELECT p_periode, COUNT(*), USER() FROM compte
        WHERE statut = 'ACTIF' AND date_ouverture <= v_fin;
        SET v_id = LAST_INSERT_ID();
    ELSE
        UPDATE cloture_mensuelle SET statut = 'EN_COURS' WHERE id_cloture = v_id;
    END IF;
    INSERT INTO journal_audit (utilisateur, action, details)
    VALUES (USER(), IF(v_statut IS NULL, 'CLOTURE_LANCEE', 'CLOTURE_REPRISE'),
            CONCAT('periode ', p_periode));
    COMMIT;
    SET v_demarre = TRUE;

    SET v_dernier = (SELECT dernier_id_compte FROM cloture_mensuelle
                     WHERE id_cloture = v_id);

    traitement: BEGIN
        DECLARE v_fini BOOLEAN DEFAULT FALSE;
        DECLARE v_dans_compte BOOLEAN DEFAULT FALSE;
        DECLARE v_echec BOOLEAN DEFAULT FALSE;
        DECLARE v_compte INT;
        DECLARE v_lot, v_ok, v_ko INT DEFAULT 0;
        DECLARE v_etat CHAR(5);
        DECLARE v_code INT;
        DECLARE v_message TEXT;

        DECLARE cur CURSOR FOR
            SELECT id_compte FROM compte
            WHERE statut = 'ACTIF' AND date_ouverture <= v_fin
              AND id_compte > v_dernier
            ORDER BY id_compte;
        DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_fini = TRUE;
        -- anomalie d'un compte : annuler ce compte, la consigner, continuer
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1
                v_etat = RETURNED_SQLSTATE, v_code = MYSQL_ERRNO,
                v_message = MESSAGE_TEXT;
            -- interblocage / attente de verrou / erreur hors compte : arreter
            IF NOT v_dans_compte OR v_code IN (1205, 1213) THEN
                RESIGNAL;
            END IF;
            ROLLBACK TO SAVEPOINT sp_compte;
            INSERT INTO cloture_erreur (id_cloture,id_compte,code_sql,code_mysql,message)
            VALUES (v_id, v_compte, v_etat, v_code, v_message);
            SET v_echec = TRUE;
        END;

        OPEN cur;
        START TRANSACTION;
        boucle: LOOP
            SET v_fini = FALSE;
            FETCH cur INTO v_compte;
            IF v_fini THEN LEAVE boucle; END IF;

            SAVEPOINT sp_compte;
            SET v_echec = FALSE;
            SET v_dans_compte = TRUE;
            CALL sp_traiter_compte(v_id, v_compte, p_periode, v_fin);
            SET v_dans_compte = FALSE;
            RELEASE SAVEPOINT sp_compte;

            IF v_echec THEN SET v_ko = v_ko + 1;
            ELSE SET v_ok = v_ok + 1; END IF;
            SET v_lot = v_lot + 1;
            SET v_dernier = v_compte;

            IF v_lot >= v_taille THEN
                -- point de reprise dans la MEME transaction que le lot
                UPDATE cloture_mensuelle
                SET dernier_id_compte = v_dernier,
                    nb_traites = nb_traites + v_ok, nb_erreurs = nb_erreurs + v_ko
                WHERE id_cloture = v_id;
                COMMIT;
                SET v_lot = 0, v_ok = 0, v_ko = 0;
                START TRANSACTION;
            END IF;
        END LOOP;
        CLOSE cur;

        UPDATE cloture_mensuelle
        SET dernier_id_compte = v_dernier,
            nb_traites = nb_traites + v_ok, nb_erreurs = nb_erreurs + v_ko,
            statut = 'TERMINEE', date_fin = NOW()
        WHERE id_cloture = v_id;
        COMMIT;
    END traitement;

    SET SESSION transaction_isolation = v_isolation;
    DO RELEASE_LOCK('clotera_cloture');

    SELECT periode, statut, nb_comptes, nb_traites, nb_erreurs
    FROM cloture_mensuelle WHERE id_cloture = v_id;
END$$

-- Pas de nouvelle operation datee dans un mois cloture (ou avant)
CREATE TRIGGER trg_operation_insert BEFORE INSERT ON operation FOR EACH ROW
BEGIN
    DECLARE v_verrou INT;
    IF NEW.motif = 'NORMALE' THEN
        -- attendre si la cloture tient ce compte, puis verifier
        SET v_verrou = (SELECT id_compte FROM compte
                        WHERE id_compte = NEW.id_compte FOR SHARE);
        IF EXISTS (SELECT 1 FROM cloture_mensuelle WHERE periode >=
              DATE(NEW.date_operation) - INTERVAL (DAYOFMONTH(NEW.date_operation)-1) DAY)
        THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Refus : date dans un mois cloture';
        END IF;
    END IF;
END$$

CREATE TRIGGER trg_operation_update BEFORE UPDATE ON operation FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : operation non modifiable'$$

CREATE TRIGGER trg_operation_delete BEFORE DELETE ON operation FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Refus : operation non supprimable'$$

CREATE TRIGGER trg_type_update BEFORE UPDATE ON type_compte FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM cloture_mensuelle WHERE statut <> 'TERMINEE') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : cloture inachevee, taux non modifiables';
    END IF;
END$$

CREATE TRIGGER trg_type_delete BEFORE DELETE ON type_compte FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM cloture_mensuelle WHERE statut <> 'TERMINEE') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Refus : cloture inachevee, taux non modifiables';
    END IF;
END$$

DELIMITER ;
