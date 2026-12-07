# Journal des versions

## 0.2.0

**Méthode**
- Trois jeux : dev, validation (ancien « held-out »), et un **test verrouillé** écrit avant les améliorations, évalué une seule fois. Empreinte dans `data/test_set.sha1`, vérifiée par un test.
- Chiffres v0.1 conservés dans `eval/results/baseline_v0.1.json` pour la comparaison.

**Détection**
- Conflits logiques : « shall » contre « shall not » quand les situations se recouvrent (plages de vitesse, condition incluse). Conflit SYS-AEB-006 / SYS-AEB-009 ajouté à l'annotation du dev (oubli de la v0.1).
- VAGUE : exigence de comportement continu (« keep », « follow », « be visible »…) sans aucune valeur mesurable ; seul le verbe principal est jugé.
- COMPOUND : deux actions dans un même « shall » (« shall log and transmit »).
- Sécurité : une anomalie qui touche la même exigence qu'une anomalie de sécurité, ou qui en est le doublon, part aussi en revue humaine.

**Outils**
- Cache disque des réponses LLM et mode `replay` (résultats LLM reproductibles, sans clé).
- Import CSV : exports DOORS / Polarion (exigences) et Jira (anomalies), dans la CLI (`--issues`) et l'interface Streamlit.

**Résultat honnête** : sur le test verrouillé, les conflits passent de 1/2 à 2/2 ; le rappel des défauts reste à 33 % (les nouvelles règles ne généralisent pas aux tournures du test).

## 0.1.0

Première version : règles, EARS, conflits chiffrés, traçabilité, tri des anomalies, agents LangGraph, ReqIF, API, Streamlit, rapport HTML.
