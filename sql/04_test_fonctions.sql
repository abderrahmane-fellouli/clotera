-- Compare les fonctions avec les resultats calcules a la main (octobre 2026)
USE clotera_db;

CREATE TEMPORARY TABLE attendu (
    id_compte INT PRIMARY KEY, moyen DECIMAL(14,2),
    interets DECIMAL(14,2), agios DECIMAL(14,2));
INSERT INTO attendu VALUES
(101,12500.00,0,0),(102,-300.00,0,3.57),(103,64000.00,0,0),(104,3200.00,0,0),
(105,55000.00,116.78,0),(106,4800.00,0,0),(107,0,0,0),(108,-1200.00,0,14.27),
(201,3677.42,0,0),(202,174.19,0,0),(203,6000.00,6.16,0);

WITH moyennes AS (
    SELECT c.id_compte, c.type_compte,
           DATEDIFF('2026-10-31', GREATEST(c.date_ouverture,'2026-10-01')) + 1 AS n,
           fn_solde_moyen(c.id_compte,'2026-10-01','2026-10-31') AS moyen
    FROM compte c
),
calcul AS (
    SELECT m.id_compte, m.n, m.moyen,
           IF(m.moyen > 0, fn_interets(m.moyen, t.taux_crediteur, m.n), 0) AS interets,
           IF(m.moyen < 0, fn_interets(-m.moyen, t.taux_debiteur, m.n), 0) AS agios
    FROM moyennes m JOIN type_compte t ON t.code = m.type_compte
)
SELECT c.id_compte, c.n, c.moyen, c.interets, c.agios,
       IF(c.moyen <=> a.moyen AND c.interets <=> a.interets
          AND c.agios <=> a.agios, 'OK', 'ECHEC') AS resultat
FROM calcul c JOIN attendu a ON a.id_compte = c.id_compte
ORDER BY c.id_compte;

DROP TEMPORARY TABLE attendu;

-- Soldes incoherents : seul le compte 901 doit apparaitre
SELECT c.id_compte, c.solde,
       IFNULL(SUM(IF(o.type_operation='DEPOT', o.montant, -o.montant)),0) AS recalcule
FROM compte c LEFT JOIN operation o ON o.id_compte = c.id_compte
GROUP BY c.id_compte, c.solde
HAVING c.solde <> recalcule;
