# Évaluation ReqPilot – mode offline

| Mesure | dev | heldout |
|---|---|---|
| Exigences / anomalies | 47 / 30 | 22 / 12 |
| Défauts : précision | 100 % | 100 % |
| Défauts : rappel | 100 % | 67 % |
| Défauts : F1 | 100 % | 80 % |
| Conflits : rappel | 100 % | – |
| Conflits : fausses alertes | 0 | 0 |
| Doublons d'exigences : rappel | 100 % | – |
| Anomalie → bonne exigence en tête | 93 % | 92 % |
| Liens anomalie-exigence : F1 | 77 % | 89 % |
| Doublons d'anomalies : rappel | 100 % | 0 % |
| Doublons d'anomalies : fausses alertes | 1 | 0 |
| **Sécurité : rappel** | **100 %** | **75 %** |
| Sécurité : précision | 88 % | 100 % |
| Anomalies envoyées en revue humaine | 16 / 30 | 6 / 12 |
| Appels LLM / durée | 0 / 0.1 s | 0 / 0.0 s |

## Détail par type de défaut

| Type | dev (P / R) | heldout (P / R) |
|---|---|---|
| VAGUE | 100 % / 100 % (6 annotés) | 100 % / 50 % (8 annotés) |
| ESCAPE | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) |
| OPEN_ENDED | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) |
| MISSING_UNIT | 100 % / 100 % (3 annotés) | 100 % / 100 % (1 annotés) |
| COMPOUND | 100 % / 100 % (3 annotés) | 100 % / 50 % (2 annotés) |
| WEAK_MODAL | 100 % / 100 % (3 annotés) | 100 % / 100 % (1 annotés) |
| PRONOUN | 100 % / 100 % (2 annotés) | 100 % / 100 % (1 annotés) |

## Erreurs – dev

- ISS-002 : prédit ['SYS-AEB-009', 'SYS-AEB-008'], attendu ['SW-AEB-101', 'SYS-AEB-001']
- ISS-010 : prédit ['SYS-LKA-005', 'SYS-LKA-001'], attendu ['SW-LKA-303', 'SYS-LKA-001']

## Erreurs – heldout

- SYS-AEB-023 : manqué ['VAGUE'], en trop –
- SYS-LKA-022 : manqué ['VAGUE'], en trop –
- SYS-ACC-023 : manqué ['VAGUE'], en trop –
- SYS-BSD-022 : manqué ['VAGUE'], en trop –
- SYS-DIAG-021 : manqué ['COMPOUND'], en trop –
- ISS-104 : prédit ['SYS-ACC-023', 'SYS-ACC-020'], attendu ['SYS-ACC-020'] **(sécurité non signalée)**
- ISS-110 : prédit ['SYS-DIAG-020'], attendu ['SYS-DIAG-020'] **(sécurité non signalée)**
