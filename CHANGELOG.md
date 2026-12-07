# Journal des versions

## 0.3.0 – interface

- Nouvelle interface Streamlit en six vues : tableau de bord (indicateurs, défauts par type et par fonction, points d'attention), exigences (filtres, texte annoté, avant / après), traçabilité (graphe Graphviz), anomalies (décision Valider / Corriger / Rejeter, suivi des anomalies de sécurité, export CSV), test d'une exigence, exports (HTML, ReqIF, CSV, JSON).
- Logique d'interface dans `reqpilot/ui.py`, testée sans navigateur ; démarrage de l'app testé sur chaque projet de démonstration.
- Couleurs validées pour le daltonisme et toujours doublées d'un libellé ; thèmes clair et sombre.
- Hors ligne, un squelette de cas de test n'est plus proposé pour une exigence défectueuse (elle se corrige d'abord).

## 0.2.1

Corrections révélées par les premiers essais en mode LLM :
- Les critères de réussite des cas de test générés ne peuvent plus contenir de valeur absente de l'exigence (remplacée par `[TBD: value]`) ; les valeurs du stimulus restent libres.
- Une exigence sans défaut n'est plus réécrite (le LLM avait changé « below 15 m » en « within 15 m ») et ne coûte plus qu'un appel.
- Une unité manquante peut être demandée par `80 [TBD: unit]` : la critique l'accepte au lieu de rejeter la reformulation.
- Questions à l'ingénieur en français dans les deux modes.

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
