-- Donnees de test (taux et frais fictifs). A executer une seule fois.
SET NAMES utf8mb4;
USE clotera_db;
START TRANSACTION;

INSERT INTO type_compte VALUES
('COURANT','Compte courant', 0.000000, 0.120000, 15.00, 10000.00),
('EPARGNE','Compte épargne', 0.025000, 0.140000,  0.00, NULL);

INSERT INTO parametre VALUES ('taille_lot', 3);

INSERT INTO client VALUES
(1,'ALAMI','Sara','1995-04-12','Rabat'),
(2,'BENNANI','Youssef','1988-11-03','Fes'),
(3,'TAZI','Khadija','2001-01-25','Casablanca'),
(4,'IDRISSI','Omar','1979-08-30','Fes'),
(5,'CHRAIBI','Salma','1992-02-14','Marrakech'),
(6,'BERRADA','Mehdi','1985-06-21','Tanger'),
(7,'FASSI','Nadia','1998-12-05','Meknes');

INSERT INTO compte (id_compte,id_client,type_compte,solde,date_ouverture) VALUES
(101,1,'COURANT',12500.00,'2021-03-15'),
(102,2,'EPARGNE', -300.00,'2019-07-01'),
(103,2,'COURANT',64000.00,'2018-01-20'),
(104,3,'COURANT', 3200.00,'2023-05-10'),
(105,4,'EPARGNE',55000.00,'2015-09-01'),
(106,4,'COURANT', 4800.00,'2020-11-12'),
(107,5,'COURANT',    0.00,'2024-02-01'),
(108,6,'EPARGNE',-1200.00,'2022-08-18'),
(201,1,'COURANT', 4000.00,'2025-01-01'),
(202,3,'COURANT', -600.00,'2025-01-01'),
(203,5,'EPARGNE', 6000.00,'2026-10-17'),
-- 901 : solde incoherent (volontaire)
(901,6,'COURANT',  999.00,'2025-01-01'),
-- 902 : les interets depasseront DECIMAL(12,2) (volontaire)
(902,7,'EPARGNE',9999999999.00,'2025-01-01');

INSERT INTO operation (id_compte,type_operation,montant,date_operation) VALUES
(101,'DEPOT',  15000,'2021-03-15'),
(101,'RETRAIT', 2500,'2021-04-02'),
(102,'RETRAIT',  300,'2019-07-05'),
(103,'DEPOT',  64000,'2018-01-20'),
(104,'DEPOT',   5000,'2023-05-10'),
(104,'RETRAIT', 1800,'2023-06-02'),
(105,'DEPOT',  50000,'2015-09-01'),
(105,'DEPOT',   8000,'2017-03-15'),
(105,'RETRAIT', 3000,'2019-10-20'),
(106,'DEPOT',   6000,'2020-11-12'),
(106,'RETRAIT', 1200,'2021-01-08'),
(108,'RETRAIT', 1500,'2022-08-18'),
(108,'DEPOT',    300,'2022-09-05'),
(201,'DEPOT',   2000,'2025-01-01 10:00:00'),
(201,'DEPOT',   3000,'2026-10-11 10:00:00'),
(201,'RETRAIT', 1000,'2026-10-21 10:00:00'),
(202,'DEPOT',   1000,'2025-01-01 10:00:00'),
(202,'RETRAIT', 1600,'2026-10-16 10:00:00'),
(203,'DEPOT',   6000,'2026-10-17 10:00:00'),
(902,'DEPOT',9999999999.00,'2025-01-01 10:00:00');

COMMIT;
