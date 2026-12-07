# 🚗 ReqPilot – Agent IA de revue des exigences ADAS et de tri des anomalies

![CI](https://github.com/mohammed-mrabet/reqpilot/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![LangGraph](https://img.shields.io/badge/agents-LangGraph-1C3C3C) ![Groq](https://img.shields.io/badge/LLM-Groq-orange) ![ReqIF](https://img.shields.io/badge/import%2Fexport-ReqIF-6b7280) ![Licence](https://img.shields.io/badge/licence-MIT-475569)

> **EN** — AI agent for automotive ADAS requirements engineering: checks each requirement against writing rules and the EARS syntax, finds conflicting and duplicated requirements, audits traceability (orphans, broken links, untested requirements, ASIL downgrades), and triages test anomalies (linked requirements, duplicates, safety relevance with mandatory human review). Deterministic rules form a safe baseline; an LLM (Groq, LangGraph) adds understanding under a deterministic critic that forbids invented values. ReqIF import/export (DOORS, Polarion).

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
| **Doublons** | SYS-LKA-001 et SYS-LKA-005 : même exigence, autres mots | similarité |
| **Traçabilité** | exigence logicielle orpheline, parent inexistant, exigence sans test | graphe |
| **Sécurité fonctionnelle** | SW-AEB-105 en ASIL B sous un parent ASIL D → décomposition à justifier | graphe |
| **Tri des anomalies** | « Phantom braking on motorway overpass » → SYS-AEB-005, doublon de ISS-004, **sécurité**, revue humaine | BM25 + glossaire + LLM |
| **Reformulation et tests** | reformulation EARS, questions à poser, cas de test vérifiables | LLM sous critique |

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

Évaluation sur 69 exigences et 42 anomalies annotées à la main, séparées en deux jeux :
- **dev** (47 exigences, 30 anomalies) : sert à écrire les règles, le glossaire et les seuils ;
- **held-out** (22 exigences, 12 anomalies) : autres tournures, jamais utilisé pour régler l'outil. Il contient aussi des défauts **sans mot-clé** (« at a safe distance », « in the centre of the lane », « visible to the driver ») qu'une liste de termes ne peut pas voir.

| Mesure | Règles – dev | Règles – held-out | LLM – dev | LLM – held-out |
|---|---|---|---|---|
| Défauts d'exigence : précision | 100 % | 100 % | à mesurer | à mesurer |
| Défauts d'exigence : rappel | 100 % | **67 %** | à mesurer | à mesurer |
| Conflits trouvés / fausses alertes | 2 sur 2 / 0 | – / 0 | à mesurer | à mesurer |
| Anomalie → bonne exigence en tête | 93 % | 92 % | à mesurer | à mesurer |
| Doublons d'anomalies trouvés | 4 sur 4 (1 fausse alerte) | **0 sur 2** | à mesurer | à mesurer |
| **Anomalies de sécurité signalées (rappel)** | **100 %** | **75 %** | à mesurer | à mesurer |

Rapport complet : [`eval/results/report_offline.md`](eval/results/report_offline.md). La colonne LLM se remplit avec `make eval-llm` (clé Groq gratuite).

**Ce que montrent ces chiffres**
- **Les règles sont précises mais ne généralisent pas tout.** Aucune fausse alerte, mais sur le held-out elles ratent les 4 exigences vagues sans mot-clé et l'exigence composée sans second « shall » : rappel de 67 %. C'est exactement le rôle prévu pour le LLM.
- **Le point le plus important : 2 anomalies de sécurité manquées sur le held-out.** Ce sont deux doublons reformulés (« Cut-in vehicle ignored by ACC », « Undervoltage reaction missing ») que la similarité de texte ne rapproche pas de leur original. Un outil de tri ne doit pas être mis en production avec un rappel sécurité de 75 % : c'est la première chose à mesurer en mode LLM.
- **Biais à connaître.** Le jeu de données est fictif et petit, et le même auteur a écrit les deux jeux. Le held-out mesure la généralisation de façon encore optimiste ; seul un vrai référentiel d'exigences donnerait une mesure fiable.

## Démarrage rapide

```bash
git clone https://github.com/mohammed-mrabet/reqpilot.git && cd reqpilot
pip install -e ".[app,dev]"
cp .env.example .env        # facultatif : clé Groq gratuite (https://console.groq.com/keys)

reqpilot check "The LKA system shall keep the vehicle in the centre of the lane."
reqpilot analyze data/novadrive_dev.json --json out.json
reqpilot export data/novadrive_dev.json reviewed.reqif   # ReqIF avec un attribut ReqPilot.Findings
streamlit run app.py        # interface web : une exigence ou un projet (JSON ou ReqIF)
uvicorn reqpilot.api:app    # API REST, documentation sur /docs
make test                   # 41 tests
make eval                   # évaluation hors ligne -> eval/results/
make eval-llm               # évaluation LLM (GROQ_API_KEY)
```

Sans clé, `reqpilot` passe automatiquement en mode hors ligne. Avec Docker : `make docker`.

## Formats

- **JSON** : voir [`data/novadrive_dev.json`](data/novadrive_dev.json) (exigences, tests, anomalies).
- **ReqIF** (OMG 1.2), format d'échange de DOORS, Polarion ou Jama : import des objets, des attributs texte et XHTML et des relations « derived from » ; export avec les défauts trouvés dans l'attribut `ReqPilot.Findings`, pour les réimporter dans l'outil d'origine.

## Structure

```
src/reqpilot/
  rules.py          règles de qualité et structure EARS (déterministes, avec preuves)
  consistency.py    conflits et doublons (valeurs masquées + similarité TF-IDF)
  traceability.py   orphelines, liens cassés, exigences sans test, ASIL dégradé
  retrieval.py      recherche BM25 + glossaire terrain -> spécification
  triage.py         tri des anomalies : liens, doublons, sécurité, ASIL hérité
  agents.py         graphes LangGraph : revue avec boucle critique, liens par LLM
  llm.py · prompts.py   Groq en sortie structurée, limiteur de débit, mode hors ligne
  reqif.py          import / export ReqIF
  pipeline.py       analyse complète d'un projet
  evaluate.py       évaluation chiffrée dev / held-out
  report.py         rapport HTML autonome (la démo en ligne)
  api.py · cli.py   API FastAPI et ligne de commande
app.py              interface Streamlit
data/               jeux fictifs annotés (générés par scripts/make_dataset.py)
tests/              41 tests, dont les agents avec un LLM simulé
```

## Limites et suite

- Exigences en anglais uniquement (c'est la langue habituelle des spécifications automobiles).
- Pas de lien avec un outil réel (Jira, Polarion) : seulement des fichiers JSON et ReqIF.
- La détection de conflits ne voit que les contradictions chiffrées entre exigences proches. Les conflits logiques (« shall brake » contre « shall not brake » dans des états qui se recouvrent) demanderaient une modélisation formelle.
- Suite possible : évaluation du mode LLM, recherche sémantique (embeddings) pour les doublons d'anomalies reformulés, prise en compte des normes internes du client.

---

Projet réalisé par **Mohammed MRABET** (Master Ingénierie Informatique, FS Oujda), avec l'aide d'un assistant IA (Claude) pour l'architecture, le code, les tests et la documentation. J'ai relu le code et je peux expliquer chaque choix technique.
