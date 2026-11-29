USE clotera_db;
DELIMITER $$

-- Solde journalier moyen (solde en fin de journee), arrondi a 2 decimales.
-- NOT DETERMINISTIC : le resultat depend des donnees des tables.
-- READS SQL DATA : la fonction lit sans modifier.
CREATE FUNCTION fn_solde_moyen(p_compte INT, p_debut DATE, p_fin DATE)
RETURNS DECIMAL(14,2)
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_depart DATE;
    DECLARE v_mois DATE;
    DECLARE v_initial DECIMAL(20,2);
    DECLARE v_moyen DECIMAL(14,2);

    -- sous-requete scalaire : donne NULL si le compte n'existe pas
    SET v_depart = (SELECT GREATEST(date_ouverture, p_debut)
                    FROM compte WHERE id_compte = p_compte);
    IF v_depart IS NULL OR v_depart > p_fin THEN
        RETURN NULL;
    END IF;
    SET v_mois = p_debut - INTERVAL (DAYOFMONTH(p_debut) - 1) DAY;

    -- solde avant le premier jour compte
    SET v_initial = (
        SELECT IFNULL(SUM(IF(type_operation = 'DEPOT', montant, -montant)), 0)
        FROM operation
        WHERE id_compte = p_compte AND date_operation < v_depart);

    WITH RECURSIVE jours AS (
        SELECT v_depart AS jour
        UNION ALL
        SELECT jour + INTERVAL 1 DAY FROM jours WHERE jour < p_fin
    ),
    mouvements AS (
        SELECT DATE(o.date_operation) AS jour,
               SUM(IF(o.type_operation = 'DEPOT', o.montant, -o.montant)) AS total
        FROM operation o
        WHERE o.id_compte = p_compte
          AND o.date_operation >= v_depart
          AND o.date_operation < p_fin + INTERVAL 1 DAY
          -- exclure les ecritures de la cloture du mois calcule
          AND (o.id_cloture IS NULL OR o.id_cloture NOT IN
               (SELECT id_cloture FROM cloture_mensuelle WHERE periode = v_mois))
        GROUP BY DATE(o.date_operation)
    ),
    soldes AS (
        SELECT v_initial + SUM(IFNULL(m.total, 0)) OVER (ORDER BY j.jour) AS solde_jour
        FROM jours j LEFT JOIN mouvements m ON m.jour = j.jour
    )
    SELECT ROUND(SUM(solde_jour) / COUNT(*), 2) INTO v_moyen FROM soldes;

    RETURN v_moyen;
END$$

-- Interets (ou agios avec la valeur positive du solde et le taux debiteur).
-- DETERMINISTIC NO SQL : memes entrees, meme resultat, aucune table lue.
CREATE FUNCTION fn_interets(p_solde_moyen DECIMAL(14,2), p_taux DECIMAL(8,6),
                            p_nb_jours INT)
RETURNS DECIMAL(14,2)
DETERMINISTIC
NO SQL
BEGIN
    RETURN ROUND(p_solde_moyen * p_taux * p_nb_jours / 365, 2);
END$$

DELIMITER ;
