# 🚗 ReqPilot – Agent IA de revue des exigences ADAS et de tri des anomalies

![CI](https://github.com/mohammed-mrabet/reqpilot/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![LangGraph](https://img.shields.io/badge/agents-LangGraph-1C3C3C) ![Groq](https://img.shields.io/badge/LLM-Groq-orange) ![ReqIF](https://img.shields.io/badge/import%2Fexport-ReqIF-6b7280) ![Licence](https://img.shields.io/badge/licence-MIT-475569)

> **EN** — AI agent for automotive ADAS requirements engineering: checks each requirement against writing rules and the EARS syntax, finds conflicting and duplicated requirements, audits traceability (orphans, broken links, untested requirements, ASIL downgrades), and triages test anomalies (linked requirements, duplicates, safety relevance with mandatory human review). Deterministic rules form a safe baseline; an LLM (Groq, LangGraph) adds understanding under a deterministic critic that forbids invented values. ReqIF and CSV import (DOORS, Polarion, Jira); disk cache of LLM answers for reproducible, key-free replays. Evaluated on dev / validation / locked test splits.

### 👉 [Voir la démo en ligne](https://mohammed-mrabet.github.io/reqpilot/) — s'ouvre instantanément, sans compte

Un système ADAS est décrit par des centaines d'exigences, et les campagnes de test produisent des dizaines d'anomalies. Relire chaque exigence, vérifier les liens et rattacher chaque anomalie à la bonne exigence prend des jours, et les erreurs coûtent cher : une exigence ambiguë donne un test impossible, une anomalie de sécurité mal triée peut passer inaperçue.

ReqPilot fait une première passe automatique et **laisse toujours la décision à l'ingénieur**.

> ⚠️ Le programme « NovaDrive », ses exigences, ses tests et ses anomalies sont **entièrement fictifs**. Les niveaux ASIL sont plausibles mais ne viennent d'aucune analyse de risques réelle. ReqPilot n'est pas un outil qualifié ISO 26262.

## Ce que fait l'outil

| Analyse | Exemple détecté dans le jeu de démonstration | Méthode |
|---|---|---|
| **Qualité d'une exigence** | « The AEB system shall warn the driver *quickly* » → VAGUE | règles + LLM |
| | « …at a distance of *80*. » → MISSING_UNIT | règles |
| | « The AEB system *should* detect… » → WEAK_MODAL | règles |
| **Structure EARS** | When / While / If-then / Where / ubiquitaire, condition mal placée | règles |
| **Conflits** | SYS-AEB-002 (freinage piéton en 200 ms) contre SYS-AEB-006 (même cas, 500 ms) | similarité + LLM |
| | SYS-AEB-009 (« shall not brake » sous 5 km/h) contre SYS-AEB-006 (freiner pour un piéton à moins de 15 m, sans limite de vitesse) | logique : shall / shall not |
| **Doublons** | SYS-LKA-001 et SYS-LKA-005 : même exigence, autres mots | similarité |
| **Traçabilité** | exigence logicielle orpheline, parent inexistant, exigence sans test | graphe |
| **Sécurité fonctionnelle** | SW-AEB-105 en ASIL B sous un parent ASIL D → décomposition à justifier | graphe |
| **Tri des anomalies** | « Phantom braking on motorway overpass » → SYS-AEB-005, doublon de ISS-004, **sécurité**, revue humaine | BM25 + glossaire + LLM |
| **Reformulation et tests** | reformulation EARS, questions à poser, cas de test vérifiables | LLM sous critique |

## L'interface

`streamlit run app.py` ouvre une application en six vues, en thème clair ou sombre :

| | |
|---|---|
| ![Tableau de bord](docs/img/dashboard.png) | ![Détail d'une exigence](docs/img/exigence.png) |
| **Tableau de bord** : indicateurs, défauts par type et par fonction, points d'attention (conflits, liens cassés, exigences ASIL C/D à corriger). | **Exigences** : tableau filtrable (fonction, ASIL, type de défaut, recherche) ; le détail surligne les mots fautifs avec le nom du défaut, et place l'exigence d'origine à côté de la reformulation, où les `[TBD]` à compléter ressortent. |
| ![Tri des anomalies](docs/img/anomalies.png) | ![Traçabilité](docs/img/tracabilite.png) |
| **Anomalies** : l'outil propose, l'ingénieur décide. Pour chaque anomalie : Valider, Corriger le lien ou Rejeter, avec commentaire ; une barre suit les anomalies de sécurité encore sans décision. Les décisions s'exportent en CSV. | **Traçabilité** : graphe exigence système → logicielle → test, bordure colorée par statut, parent introuvable en pointillés rouges ; matrice et constats en dessous. |

Deux vues de plus : **Tester une exigence** (une phrase, avec exemples prêts) et **Exports** (rapport HTML, ReqIF annoté à réimporter dans DOORS ou Polarion, défauts en CSV pour Excel, analyse JSON). Chaque couleur est doublée d'un libellé : l'information ne dépend jamais de la seule couleur.

## Le principe : les règles garantissent, le LLM comprend, la critique contrôle

```mermaid
flowchart LR
    A[Exigence] --> R[Règles déterministes<br/>EARS, vague, unités, modal...]
    R --> L[Agent LLM<br/>sortie structurée Pydantic]
    L --> C{Critique déterministe}
    C -- valeur inventée, défaut restant,<br/>plusieurs « shall » --> L
    C -- acceptée --> F[Revue : défauts prouvés,<br/>reformulation EARS, cas de test]
    I[Anomalie] --> B[Recherche BM25 + glossaire<br/>5 exigences candidates]
    B --> K[Agent LLM : choix parmi<br/>les candidates seulement]
    K --> S{Sécurité ?<br/>mots-clés + ASIL hérité}
    S -- oui --> H[Revue humaine obligatoire]
    S -- non --> T[Lien proposé]
```

- **Le LLM n'invente jamais une valeur.** S'il manque un seuil, il écrit `[TBD: …]` et pose la question à l'ingénieur système. La critique rejette toute reformulation qui ajoute ou perd une valeur, garde un défaut ou contient plusieurs « shall » (2 essais, puis abandon signalé).
- **Chaque défaut est prouvé** par les mots exacts de l'exigence. Un défaut proposé par le LLM dont la « preuve » n'existe pas dans le texte est écarté.
- **La sécurité n'est jamais décidée par le seul LLM.** Une anomalie qui touche une exigence ASIL C/D (niveau **hérité** du parent tant qu'une décomposition n'est pas justifiée) ou qui décrit un freinage ou une direction non voulus part en revue humaine.
- **Sans clé API, tout fonctionne** en mode hors ligne (règles seules) : c'est ce que vérifient les tests et l'intégration continue.

## Résultats

Évaluation sur 88 exigences et 55 anomalies annotées à la main, en trois jeux, comme pour un modèle d'apprentissage :
- **dev** (47 exigences, 30 anomalies) : sert à écrire les règles, le glossaire et les seuils ;
- **validation** (22 / 12) : autres tournures, dont des défauts **sans mot-clé** (« at a safe distance », « visible to the driver »). Appelé « held-out » en v0.1 ; ses erreurs ont ensuite servi à choisir les améliorations de la v0.2, il ne mesure donc plus la généralisation ;
- **test** (19 / 13) : écrit **avant** les améliorations de la v0.2, jamais regardé pendant le réglage, évalué une seule fois à la fin. **C'est le seul chiffre de généralisation à retenir.** Son empreinte SHA-1 est enregistrée dans [`data/test_set.sha1`](data/test_set.sha1) et vérifiée par un test : on ne peut pas le retoucher sans que ça se voie.

Mode hors ligne (règles seules), v0.1 → v0.2 :

| Mesure | dev | validation (réglage) | **test (verrouillé)** |
|---|---|---|---|
| Défauts d'exigence : précision | 100 % → 100 % | 100 % → 100 % | **100 % → 100 %** |
| Défauts d'exigence : rappel | 100 % → 100 % | 67 % → 100 % | **33 % → 33 %** |
| Conflits trouvés (fausses alertes) | 2/3 → 3/3 (0) | – (0) | **1/2 → 2/2 (0)** |
| Anomalie → bonne exigence en tête | 93 % | 92 % | **92 %** |
| Doublons d'anomalies trouvés | 4/4 (1 fausse alerte) | 0/2 | **0/2 (1 fausse alerte)** |
| **Anomalies de sécurité signalées (rappel)** | 100 % → 100 % | 75 % → 88 % | **100 % → 100 %** |
| Sécurité : précision | 88 % | 100 % | **100 %** |

Rapport complet : [`eval/results/report_offline.md`](eval/results/report_offline.md) ; chiffres v0.1 : [`eval/results/baseline_v0.1.json`](eval/results/baseline_v0.1.json). Le mode LLM se mesure avec `make eval-llm` (clé Groq gratuite).

**Ce que montrent ces chiffres**
- **Les conflits logiques généralisent.** La nouvelle détection « shall » contre « shall not » dans des situations qui se recouvrent (plages de vitesse compatibles, condition incluse) trouve les 2 conflits du test sans fausse alerte. Elle a aussi révélé un conflit réel que j'avais oublié d'annoter dans le dev (SYS-AEB-006 / SYS-AEB-009) : l'annotation a été corrigée et le changement est expliqué dans `make_dataset.py`.
- **Les nouvelles règles de défauts ne généralisent pas.** Elles corrigent toutes les erreurs de la validation (67 % → 100 %) mais le rappel du test reste à 33 % : « adapt to the traffic situation », « decelerate gently », « monitor permanently » utilisent d'autres mots. Une liste de termes atteint vite sa limite ; c'est le rôle du LLM. **Je n'ai rien modifié après avoir vu ces erreurs** : toute correction demanderait un nouveau jeu de test.
- **Aucune fausse alerte sur les défauts, dans aucun jeu.** Pour un outil de relecture, c'est ce qui le rend utilisable : un ingénieur ignore vite un outil qui crie au loup.
- **Sécurité.** Une anomalie qui touche la même exigence qu'une anomalie de sécurité est désormais traitée comme telle (le même défaut ne change pas de gravité selon les mots du testeur). Reste un oubli en validation : un doublon reformulé rattaché à une autre exigence.
- **Doublons d'anomalies reformulés : non résolus.** Un vrai doublon reformulé a une similarité de mots de 0,13, alors que deux anomalies différentes sur la même exigence atteignent 0,32 dans le dev. Aucun seuil ne les sépare : je n'ai pas forcé un réglage qui aurait cassé le dev. Il faut une similarité de sens (embeddings ou LLM).
- **Biais à connaître.** Les données sont fictives et petites, et le même auteur a écrit les trois jeux. Même le test reste optimiste ; seul un vrai référentiel d'exigences donnerait une mesure fiable.

## Démarrage rapide

```bash
git clone https://github.com/mohammed-mrabet/reqpilot.git && cd reqpilot
pip install -e ".[app,dev]"
cp .env.example .env        # facultatif : clé Groq gratuite (https://console.groq.com/keys)

reqpilot check "The LKA system shall keep the vehicle in the centre of the lane."
reqpilot analyze data/novadrive_dev.json --json out.json
reqpilot export data/novadrive_dev.json reviewed.reqif   # ReqIF avec un attribut ReqPilot.Findings
reqpilot analyze examples/doors_export.csv --issues examples/jira_issues.csv   # exports CSV
streamlit run app.py        # interface web : tableau de bord, exigences, traçabilité, anomalies, exports
uvicorn reqpilot.api:app    # API REST, documentation sur /docs
make test                   # 68 tests
make eval                   # évaluation hors ligne -> eval/results/
make eval-llm               # évaluation LLM (GROQ_API_KEY) ; réponses enregistrées dans llm_cache/
make eval-replay            # rejoue llm_cache/ sans clé ni réseau
```

Sans clé, `reqpilot` passe automatiquement en mode hors ligne. Avec Docker : `make docker`.

## Formats

- **JSON** : voir [`data/novadrive_dev.json`](data/novadrive_dev.json) (exigences, tests, anomalies).
- **CSV** : exports DOORS, Polarion, Excel (exigences) et Jira (anomalies). Les noms de colonnes courants sont reconnus (« Object Text », « Summary », « Issue key », « Derived From »…), ainsi que le séparateur (`,` `;` tabulation). Exemples dans [`examples/`](examples/).
- **ReqIF** (OMG 1.2), format d'échange de DOORS, Polarion ou Jama : import des objets, des attributs texte et XHTML et des relations « derived from » ; export avec les défauts trouvés dans l'attribut `ReqPilot.Findings`, pour les réimporter dans l'outil d'origine.

## Structure

```
src/reqpilot/
  rules.py          règles de qualité et structure EARS (déterministes, avec preuves)
  consistency.py    conflits chiffrés, conflits logiques (shall / shall not) et doublons
  traceability.py   orphelines, liens cassés, exigences sans test, ASIL dégradé
  retrieval.py      recherche BM25 + glossaire terrain -> spécification
  triage.py         tri des anomalies : liens, doublons, sécurité, ASIL hérité
  agents.py         graphes LangGraph : revue avec boucle critique, liens par LLM
  llm.py · prompts.py   Groq en sortie structurée, limiteur de débit, cache disque, modes offline / replay
  reqif.py          import / export ReqIF
  csv_io.py         import CSV (DOORS, Polarion, Jira)
  pipeline.py       analyse complète d'un projet
  evaluate.py       évaluation chiffrée dev / validation / test
  report.py         rapport HTML autonome (la démo en ligne)
  ui.py             logique de l'interface : surlignage, filtres, graphe, décisions, exports
  api.py · cli.py   API FastAPI et ligne de commande
app.py              interface Streamlit (6 vues)
docs/img/           captures d'écran
data/               jeux fictifs annotés dev / validation / test (scripts/make_dataset.py)
examples/           exports CSV d'exemple (DOORS, Jira)
tests/              68 tests : règles, agents (LLM simulé), cache, CSV, logique d'interface, démarrage de l'app
```

## Limites et suite

- Exigences en anglais uniquement (c'est la langue habituelle des spécifications automobiles).
- Pas de connexion directe à un outil (API Jira, Polarion) : import de fichiers JSON, ReqIF et CSV.
- Les conflits logiques ne comparent que la plage de vitesse et les mots de la condition. Des états plus riches (modes, signaux, durées) demanderaient une modélisation formelle.
- **Cache LLM** : chaque réponse est enregistrée sous l'empreinte de (modèle, schéma, prompts). Avec une température de 0, relancer une analyse ne coûte aucun appel, et `--mode replay` rejoue les réponses sans clé : on peut publier des résultats LLM reproductibles. Si un prompt change, la réponse n'est plus dans le cache et il faut relancer avec une clé.
- Suite possible : évaluation du mode LLM sur le test verrouillé, similarité de sens (embeddings) pour les doublons d'anomalies, nouveau jeu de test écrit par une autre personne.

---

Projet réalisé par **Mohammed MRABET** (Master Ingénierie Informatique, FS Oujda), avec l'aide d'un assistant IA (Claude) pour l'architecture, le code, les tests et la documentation. J'ai relu le code et je peux expliquer chaque choix technique.
