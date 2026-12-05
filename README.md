# Clotera

Clôture mensuelle bancaire et calcul des intérêts par traitement par lots (MySQL et MongoDB).
Projet 5, module M203 Gestion des données.

Équipe : Abderrahmane Fellah, Ghali Zayd, Rayane Zefri, Othmane El Jabrig.

## Ce que fait le projet

Pour chaque compte actif, la clôture d'un mois calcule le solde moyen, puis les intérêts, les agios et les frais.
Elle doit éviter trois problèmes :

- **Double comptage** : un mois déjà clôturé est refusé.
- **Perte de travail** : après une interruption, la version curseur reprend après le dernier lot enregistré.
- **Un compte en erreur qui bloque tout** : l'erreur est consignée et les autres comptes continuent.

## Contenu du dépôt

| Dossier | Contenu |
| --- | --- |
| `sql/` | Scripts MySQL numérotés (voir ci-dessous) |
| `app/` | Application Tkinter et CustomTkinter (`main.py`, `db.py`, `ui.py`) |
| `mongo/` | Versions MongoDB : `charger.py`, `commun.py`, `m1_pipeline.py`, `m2_bulk.py` |
| `tools/` | `build_db.py` (base de test), `verifier.py` (comparaison), `benchmark.py` (mesures) |
| `tests/` | Tests de connexion et d'animation |
| `docs/` | Résultats des mesures |

| Script SQL | Rôle |
| --- | --- |
| `01_schema.sql` | Création de `clotera_db` et des tables |
| `02_donnees_test.sql` | Données de test (13 comptes, dont 2 anomalies volontaires) |
| `03_fonctions.sql` | `fn_solde_moyen`, `fn_interets` |
| `04_test_fonctions.sql` | Contrôle des fonctions contre des valeurs calculées à la main |
| `10_securite.sql` | Compte technique verrouillé `clotera_definer` et trois rôles |
| `05_procedure.sql` | Clôture par curseur et déclencheurs |
| `06_rapport.sql` | Vues du rapport de clôture |
| `11_droits.sql` | Procédure de modification des taux et droits des rôles |
| `07` à `09` | Tests d'interruption, de clôture et de protections |
| `12_ensembliste.sql` | Version ensembliste (`sp_cloture_ensembliste`) |

## Installation

Prérequis : Windows, Python 3.13, MySQL 8.0.41, MongoDB Server 9.0.8, Git.

```powershell
git clone https://github.com/abderrahmane-fellouli/clotera
cd clotera
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Base MySQL

Exécuter les scripts en tant que root, dans cet ordre :
`01`, `02`, `03`, `04`, `10`, `05`, `06`, `11`.
Les scripts `07`, `08` et `09` sont des tests (voir « Tests »).

### Comptes de l'application

Aucun mot de passe n'est stocké dans le dépôt. Créer trois utilisateurs MySQL avec vos propres mots de passe,
puis leur donner un rôle :

```sql
CREATE USER 'clo_admin'@'localhost' IDENTIFIED BY '<mot de passe>'
  FAILED_LOGIN_ATTEMPTS 3 PASSWORD_LOCK_TIME 1;
GRANT 'clotera_admin' TO 'clo_admin'@'localhost';
SET DEFAULT ROLE 'clotera_admin' TO 'clo_admin'@'localhost';
```

Répéter pour `clo_operateur` avec `clotera_operateur` et `clo_auditeur` avec `clotera_auditeur`.
Un compte verrouillé se débloque avec `ALTER USER 'nom'@'localhost' ACCOUNT UNLOCK;`.

## Lancer l'application

```powershell
.\.venv\Scripts\python.exe app\main.py
```

| Compte | Peut faire |
| --- | --- |
| Administrateur | Tout : clôtures, taux, audit, rapports, comptes |
| Opérateur | Lancer une clôture, rapports, comptes |
| Auditeur | Consulter rapports, comptes et audit, sans rien modifier |

Les droits sont contrôlés par MySQL (rôles et compte technique), pas seulement par l'interface.
Déconnexion automatique après 5 minutes d'inactivité.

## Règles de calcul

- Période : premier jour du mois. Seul un mois terminé peut être clôturé.
- Comptes éligibles : statut ACTIF, ouverts au plus tard le dernier jour du mois.
- Solde moyen : moyenne des soldes de fin de journée, un seul solde moyen signé.
- Solde moyen positif : intérêts = moyenne × taux créditeur × jours ÷ 365.
- Solde moyen négatif : agios = |moyenne| × taux débiteur × jours ÷ 365.
- Frais fixes appliqués sauf si la moyenne atteint le seuil d'exonération.
- Arrondi à 2 décimales, moitiés vers l'extérieur. Montants en `DECIMAL` (MySQL) et `Decimal128` (MongoDB).
- Taux et frais des données de test : valeurs fictives.

## Quatre versions de la clôture

| Version | Méthode |
| --- | --- |
| MySQL curseur | Un compte à la fois, validation par lots, reprise, erreurs consignées |
| MySQL ensembliste | `INSERT ... SELECT`, `UPDATE` avec jointure, fonction de fenêtrage, une seule transaction |
| MongoDB M1 | Pipeline d'agrégation (`$group`, `$project`, `$merge`) |
| MongoDB M2 | `bulk_write(ordered=False)` par lots de 1 000, index unique sur (compte, période) pour M3 |

### Vérifier sur les données de test (octobre 2026)

La base `clotera_db` doit avoir la clôture d'octobre 2026 terminée (réf. curseur).

```powershell
.\.venv\Scripts\python.exe tools\build_db.py clotera_set
# dans MySQL (root) : USE clotera_set; CALL sp_cloture_ensembliste('2026-10-01');
.\.venv\Scripts\python.exe tools\verifier.py mysql clotera_set

.\.venv\Scripts\python.exe mongo\charger.py clotera_m1
.\.venv\Scripts\python.exe mongo\m1_pipeline.py clotera_m1 2026-10
.\.venv\Scripts\python.exe tools\verifier.py mongo clotera_m1

.\.venv\Scripts\python.exe mongo\charger.py clotera_m2
.\.venv\Scripts\python.exe mongo\m2_bulk.py clotera_m2 2026-10 --sans-appliquer
.\.venv\Scripts\python.exe mongo\m2_bulk.py clotera_m2 2026-10
.\.venv\Scripts\python.exe tools\verifier.py mongo clotera_m2
```

`charger.py` remplace la base MongoDB indiquée : n'utiliser que des noms de test (`clotera_...`).
Résultat attendu : `IDENTIQUE`, 11 résultats, 2 erreurs (comptes 901 et 902), 11 doublons refusés à la seconde exécution de M2.

### Mesures sur 100 000 comptes

```powershell
.\.venv\Scripts\python.exe tools\benchmark.py 100000
```

Le script recrée uniquement les bases `clotera_bench_*`. Résultats : `docs/resultats_benchmark_100000.md`.

| Version | Temps |
| --- | --- |
| MongoDB M2 | 19,1 s |
| MySQL ensembliste | 65,4 s |
| MongoDB M1 | 69,8 s |
| MySQL curseur | 146,0 s |

Une seule exécution par version, sur un seul PC. Les verrous et les journaux de MongoDB n'ont pas été mesurés.

Analyse : la version ensembliste est environ 2,2 fois plus rapide que le curseur, mais elle garde ses verrous
jusqu'à la validation unique (compte témoin bloqué 63,9 s). Le curseur valide par lots, libère ses verrous
et peut reprendre après un arrêt. Cela ne permet pas de conclure que MongoDB est plus rapide que MySQL :
M2 n'utilise pas une transaction pour toute la clôture, et M1 calcule deux fois.

## Tests

| Script | Vérifie |
| --- | --- |
| `04_test_fonctions.sql` | Les fonctions donnent les valeurs attendues (11 comptes) |
| `07_test_interruption.sql` | Un interblocage simulé laisse la clôture PARTIELLE |
| `08_test_cloture.sql` | Reprise, soldes, rapport, refus d'une seconde clôture |
| `09_test_protections.sql` | Opérations antidatées et modifications refusées |

## Limites connues

- Verrouillage après 3 échecs de connexion et déconnexion automatique : configurés, pas encore testés.
- Pas de procédure de sauvegarde automatisée, pas d'authentification MongoDB, pas d'authentification à deux facteurs.
- Les tests de clôture ont été faits avant le passage au compte technique restreint pour la procédure curseur.
