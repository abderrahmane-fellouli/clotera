# Mesures sur 1000 comptes (2026-11-30 12:38)

MySQL 8.0.41. Resultats : 999 comptes calcules, 1 erreurs. Une seule execution par version.

| Version | Temps | Compte temoin bloque (plus longue duree) | Lignes verrouillees (max observe) | Redo log | Binlog | Resultat |
|---|---|---|---|---|---|---|
| MySQL curseur | 3.1 s | 1.4 s | 2960 | 0.5 Mo | 0.6 Mo | reference |
| MySQL ensembliste | 1.7 s | 1.4 s | 1001 | 0.4 Mo | 0.1 Mo | IDENTIQUE |
| MongoDB M1 agregation | 1.3 s | non mesure | non mesure | non mesure | non mesure | IDENTIQUE |
| MongoDB M2 bulkWrite | 0.3 s | non mesure | non mesure | non mesure | non mesure | IDENTIQUE |
