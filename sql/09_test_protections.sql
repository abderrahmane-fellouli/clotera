-- Test 3 : les deux commandes doivent etre REFUSEES
USE clotera_db;
START TRANSACTION;
INSERT INTO operation (id_compte,type_operation,montant,date_operation)
VALUES (101,'DEPOT',1,'2026-10-15');
UPDATE operation SET montant = montant + 1 WHERE id_operation = 1;
ROLLBACK;
