-- Phase 3 : rapport de cloture (vues)
USE clotera_db;

-- Ecart par compte : variation du solde, montants calcules et ecritures
CREATE OR REPLACE VIEW v_ecart_comptes AS
SELECT cc.id_cloture, cc.id_compte,
       cc.solde_apres - cc.solde_avant AS variation,
       ABS((cc.solde_apres - cc.solde_avant) - (cc.interets - cc.agios - cc.frais))
     + ABS(IFNULL(e.total, 0) - (cc.interets - cc.agios - cc.frais)) AS ecart
FROM cloture_compte cc
LEFT JOIN (SELECT id_cloture, id_compte,
                  SUM(IF(type_operation='DEPOT', montant, -montant)) AS total
           FROM operation WHERE id_cloture IS NOT NULL
           GROUP BY id_cloture, id_compte) e
       ON e.id_cloture = cc.id_cloture AND e.id_compte = cc.id_compte;

CREATE OR REPLACE VIEW v_rapport_cloture AS
SELECT m.periode, m.statut, c.type_compte,
       COUNT(*) AS nb_comptes,
       SUM(cc.interets) AS total_interets,
       SUM(cc.agios) AS total_agios,
       SUM(cc.frais) AS total_frais,
       SUM(v.variation) AS variation_soldes,
       SUM(v.ecart) AS ecart_reconciliation
FROM cloture_mensuelle m
JOIN cloture_compte cc ON cc.id_cloture = m.id_cloture
JOIN compte c ON c.id_compte = cc.id_compte
JOIN v_ecart_comptes v ON v.id_cloture = cc.id_cloture AND v.id_compte = cc.id_compte
GROUP BY m.periode, m.statut, c.type_compte;

CREATE OR REPLACE VIEW v_comptes_erreur AS
SELECT m.periode, e.id_compte, e.code_sql, e.code_mysql, e.message, e.date_erreur
FROM cloture_erreur e JOIN cloture_mensuelle m ON m.id_cloture = e.id_cloture;
