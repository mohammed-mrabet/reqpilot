# Évaluation ReqPilot – mode offline

| Mesure | dev | validation | test |
|---|---|---|---|
| Exigences / anomalies | 47 / 30 | 22 / 12 | 19 / 13 |
| Défauts : précision | 100 % | 100 % | 100 % |
| Défauts : rappel | 100 % | 100 % | 33 % |
| Défauts : F1 | 100 % | 100 % | 50 % |
| Conflits : rappel | 100 % | – | 100 % |
| Conflits : fausses alertes | 0 | 0 | 0 |
| Doublons d'exigences : rappel | 100 % | – | – |
| Anomalie → bonne exigence en tête | 93 % | 92 % | 92 % |
| Liens anomalie-exigence : F1 | 77 % | 89 % | 90 % |
| Doublons d'anomalies : rappel | 100 % | 0 % | 0 % |
| Doublons d'anomalies : fausses alertes | 1 | 0 | 1 |
| **Sécurité : rappel** | **100 %** | **88 %** | **100 %** |
| Sécurité : précision | 88 % | 100 % | 100 % |
| Anomalies envoyées en revue humaine | 16 / 30 | 7 / 12 | 7 / 13 |
| Appels LLM / durée | 0 / 0.1 s | 0 / 0.0 s | 0 / 0.0 s |

## Détail par type de défaut

| Type | dev (P / R) | validation (P / R) | test (P / R) |
|---|---|---|---|
| VAGUE | 100 % / 100 % (6 annotés) | 100 % / 100 % (8 annotés) | 100 % / 0 % (4 annotés) |
| ESCAPE | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) | – |
| OPEN_ENDED | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) | 100 % / 0 % (1 annotés) |
| MISSING_UNIT | 100 % / 100 % (3 annotés) | 100 % / 100 % (1 annotés) | 100 % / 100 % (1 annotés) |
| COMPOUND | 100 % / 100 % (3 annotés) | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) |
| WEAK_MODAL | 100 % / 100 % (3 annotés) | 100 % / 100 % (1 annotés) | 100 % / 100 % (1 annotés) |
| PRONOUN | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) | 100 % / 0 % (1 annotés) |

## Erreurs – dev

- ISS-002 : prédit ['SYS-AEB-009', 'SYS-AEB-008'], attendu ['SW-AEB-101', 'SYS-AEB-001']
- ISS-010 : prédit ['SYS-LKA-005', 'SYS-LKA-001'], attendu ['SW-LKA-303', 'SYS-LKA-001']

## Erreurs – validation

- ISS-104 : prédit ['SYS-ACC-023', 'SYS-ACC-020'], attendu ['SYS-ACC-020'] **(sécurité non signalée)**

## Erreurs – test

- SYS-AEB-042 : manqué ['VAGUE'], en trop –
- SYS-ACC-041 : manqué ['VAGUE'], en trop –
- SYS-ACC-042 : manqué ['VAGUE'], en trop –
- SYS-LKA-042 : manqué ['OPEN_ENDED'], en trop –
- SYS-BSD-041 : manqué ['PRONOUN'], en trop –
- SYS-DIAG-041 : manqué ['VAGUE'], en trop –
- ISS-209 : prédit ['SYS-BSD-040', 'SYS-BSD-041'], attendu ['SYS-BSD-041']
