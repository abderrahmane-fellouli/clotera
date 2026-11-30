# Mesures sur 100000 comptes (2026-11-30 12:49)

MySQL 8.0.41. Resultats : 99990 comptes calcules, 10 erreurs. Une seule execution par version.

| Version | Temps | Compte temoin bloque (plus longue duree) | Lignes verrouillees (max observe) | Redo log | Binlog | Resultat |
|---|---|---|---|---|---|---|
| MySQL curseur | 146.0 s | 0.0 s | 2962 | 36.9 Mo | 50.7 Mo | reference |
| MySQL ensembliste | 65.4 s | 63.9 s | 100001 | 36.7 Mo | 10.7 Mo | IDENTIQUE |
| MongoDB M1 agregation | 69.8 s | non mesure | non mesure | non mesure | non mesure | IDENTIQUE |
| MongoDB M2 bulkWrite | 19.1 s | non mesure | non mesure | non mesure | non mesure | IDENTIQUE |
