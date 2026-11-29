-- Clotera : creation de la base (MySQL 8.0.19+)
-- Aucun DROP : le script echoue si la base existe deja.
SET NAMES utf8mb4;
CREATE DATABASE clotera_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE clotera_db;

CREATE TABLE client (
    id_client       INT AUTO_INCREMENT PRIMARY KEY,
    nom             VARCHAR(50) NOT NULL,
    prenom          VARCHAR(50) NOT NULL,
    date_naissance  DATE        NOT NULL,
    ville           VARCHAR(50)
) ENGINE=InnoDB;

-- Taux annuels en fraction : 0.025000 = 2,5 %
CREATE TABLE type_compte (
    code              VARCHAR(20) PRIMARY KEY,
    libelle           VARCHAR(50)   NOT NULL,
    taux_crediteur    DECIMAL(8,6)  NOT NULL,
    taux_debiteur     DECIMAL(8,6)  NOT NULL,
    frais_fixes       DECIMAL(12,2) NOT NULL,
    seuil_exoneration DECIMAL(12,2) NULL,      -- NULL = jamais exonere
    CONSTRAINT ck_type_valeurs CHECK
        (taux_crediteur >= 0 AND taux_debiteur >= 0 AND frais_fixes >= 0)
) ENGINE=InnoDB;

CREATE TABLE compte (
    id_compte       INT AUTO_INCREMENT PRIMARY KEY,
    id_client       INT NOT NULL,
    type_compte     VARCHAR(20) NOT NULL,
    solde           DECIMAL(12,2) NOT NULL DEFAULT 0,
    date_ouverture  DATE NOT NULL,
    statut          ENUM('ACTIF','BLOQUE','FERME') NOT NULL DEFAULT 'ACTIF',
    CONSTRAINT fk_compte_client FOREIGN KEY (id_client) REFERENCES client(id_client),
    CONSTRAINT fk_compte_type FOREIGN KEY (type_compte) REFERENCES type_compte(code),
    INDEX idx_compte_statut (statut, id_compte)
) ENGINE=InnoDB;

CREATE TABLE cloture_mensuelle (
    id_cloture        INT AUTO_INCREMENT PRIMARY KEY,
    periode           DATE NOT NULL,           -- 1er jour du mois
    statut            ENUM('EN_COURS','PARTIELLE','TERMINEE') NOT NULL DEFAULT 'EN_COURS',
    dernier_id_compte INT NOT NULL DEFAULT 0,  -- point de reprise
    nb_comptes        INT NOT NULL DEFAULT 0,
    nb_traites        INT NOT NULL DEFAULT 0,
    nb_erreurs        INT NOT NULL DEFAULT 0,
    date_debut        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    date_fin          DATETIME NULL,
    lance_par         VARCHAR(288) NOT NULL,
    CONSTRAINT uq_cloture_periode UNIQUE (periode),
    CONSTRAINT ck_cloture_periode CHECK (DAYOFMONTH(periode) = 1)
) ENGINE=InnoDB;

CREATE TABLE operation (
    id_operation    INT AUTO_INCREMENT PRIMARY KEY,
    id_compte       INT NOT NULL,
    type_operation  ENUM('DEPOT','RETRAIT') NOT NULL,
    motif           ENUM('NORMALE','INTERET','AGIOS','FRAIS') NOT NULL DEFAULT 'NORMALE',
    montant         DECIMAL(12,2) NOT NULL,
    date_operation  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_cloture      INT NULL,
    CONSTRAINT ck_operation_montant CHECK (montant > 0),
    CONSTRAINT ck_operation_motif CHECK (
        (motif = 'NORMALE' AND id_cloture IS NULL) OR
        (motif = 'INTERET' AND type_operation = 'DEPOT' AND id_cloture IS NOT NULL) OR
        (motif IN ('AGIOS','FRAIS') AND type_operation = 'RETRAIT' AND id_cloture IS NOT NULL)
    ),
    CONSTRAINT uq_operation_cloture UNIQUE (id_cloture, id_compte, motif),
    CONSTRAINT fk_operation_compte FOREIGN KEY (id_compte) REFERENCES compte(id_compte),
    CONSTRAINT fk_operation_cloture FOREIGN KEY (id_cloture)
        REFERENCES cloture_mensuelle(id_cloture),
    INDEX idx_operation_compte_date (id_compte, date_operation)
) ENGINE=InnoDB;

CREATE TABLE cloture_compte (
    id_cloture    INT NOT NULL,
    id_compte     INT NOT NULL,
    nb_jours      TINYINT UNSIGNED NOT NULL,
    solde_moyen   DECIMAL(14,2) NOT NULL,
    taux_applique DECIMAL(8,6)  NOT NULL,
    interets      DECIMAL(12,2) NOT NULL,
    agios         DECIMAL(12,2) NOT NULL,
    frais         DECIMAL(12,2) NOT NULL,
    solde_avant   DECIMAL(12,2) NOT NULL,
    solde_apres   DECIMAL(12,2) NOT NULL,
    PRIMARY KEY (id_cloture, id_compte),
    CONSTRAINT fk_cc_cloture FOREIGN KEY (id_cloture)
        REFERENCES cloture_mensuelle(id_cloture),
    CONSTRAINT fk_cc_compte FOREIGN KEY (id_compte) REFERENCES compte(id_compte)
) ENGINE=InnoDB;

-- Pas de FK sur id_compte : le journal doit accepter toute anomalie
CREATE TABLE cloture_erreur (
    id_erreur    BIGINT AUTO_INCREMENT PRIMARY KEY,
    id_cloture   INT NOT NULL,
    id_compte    INT NULL,
    code_sql     CHAR(5),
    code_mysql   INT,
    message      TEXT,
    date_erreur  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_erreur_cloture FOREIGN KEY (id_cloture)
        REFERENCES cloture_mensuelle(id_cloture),
    INDEX idx_erreur_cloture (id_cloture, id_compte)
) ENGINE=InnoDB;

CREATE TABLE parametre (
    nom     VARCHAR(50) PRIMARY KEY,
    valeur  INT NOT NULL,
    CONSTRAINT ck_parametre CHECK (valeur > 0)
) ENGINE=InnoDB;

CREATE TABLE journal_audit (
    id_audit     BIGINT AUTO_INCREMENT PRIMARY KEY,
    utilisateur  VARCHAR(288) NOT NULL,
    action       VARCHAR(50)  NOT NULL,
    details      TEXT,
    date_action  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
