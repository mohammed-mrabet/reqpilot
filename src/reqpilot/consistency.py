"""Cohérence entre exigences : conflits de valeurs et doublons.

Idée : deux exigences qui disent « la même chose » avec des chiffres différents sont en conflit ;
avec les mêmes chiffres, ce sont des doublons. Pour comparer « la même chose », on remplace chaque
valeur par un jeton <N> puis on mesure la similarité TF-IDF des textes ainsi masqués.

Exemple de conflit détecté : « … pedestrian … below 15 m … shall trigger emergency braking within
200 ms » et « … within 500 ms » : même phrase, même distance, délai différent.

Les seuils ont été réglés sur le jeu de développement uniquement. En mode LLM, chaque paire
candidate est ensuite soumise au modèle, qui confirme ou écarte le conflit en l'expliquant.
"""

from __future__ import annotations

import re
from collections import defaultdict
from itertools import combinations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .models import Finding, Requirement, Severity
from .rules import _NUM, _UNIT_RE, quantities

CONFLICT_THRESHOLD = 0.55
DUPLICATE_THRESHOLD = 0.55

_MASK = re.compile(rf"{_NUM}\s*(?:{_UNIT_RE})?")


def masked(text: str) -> str:
    return _MASK.sub(" <N> ", text.lower())


def _by_unit(qs: list[tuple[float, str]]) -> dict[str, list[float]]:
    d: dict[str, list[float]] = defaultdict(list)
    for v, u in qs:
        d[u].append(v)
    return d


def similarity_matrix(reqs: list[Requirement]):
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"[a-z<>]+")
    return cosine_similarity(vec.fit_transform([masked(r.text) for r in reqs]))


def candidate_pairs(reqs: list[Requirement]) -> list[dict]:
    """Paires de même fonction et de même niveau, avec similarité et comparaison des valeurs."""
    if len(reqs) < 2:
        return []
    sim = similarity_matrix(reqs)
    pairs = []
    for i, j in combinations(range(len(reqs)), 2):
        a, b = reqs[i], reqs[j]
        if a.feature != b.feature or a.level != b.level:
            continue
        qa, qb = _by_unit(quantities(a.text)), _by_unit(quantities(b.text))
        shared = set(qa) & set(qb)
        if not shared:
            continue
        differing = sorted(u for u in shared if sorted(qa[u]) != sorted(qb[u]))
        pairs.append({"a": a.id, "b": b.id, "similarity": float(sim[i, j]), "shared_units": sorted(shared),
                      "differing_units": differing, "same_units": set(qa) == set(qb)})
    return pairs


def check_consistency(reqs: list[Requirement]) -> list[Finding]:
    findings = []
    for p in candidate_pairs(reqs):
        if p["differing_units"] and p["similarity"] >= CONFLICT_THRESHOLD:
            units = ", ".join(p["differing_units"])
            for rid, other in ((p["a"], p["b"]), (p["b"], p["a"])):
                findings.append(Finding(
                    requirement_id=rid, rule="CONFLICT", severity=Severity.ERROR, related=[other],
                    message=f"Conflit possible avec {other} : même énoncé, valeurs différentes ({units}).",
                    evidence=f"similarité {p['similarity']:.2f}"))
        elif not p["differing_units"] and p["same_units"] and p["similarity"] >= DUPLICATE_THRESHOLD:
            for rid, other in ((p["a"], p["b"]), (p["b"], p["a"])):
                findings.append(Finding(
                    requirement_id=rid, rule="DUPLICATE", severity=Severity.WARNING, related=[other],
                    message=f"Doublon probable de {other} : mêmes valeurs, formulation proche.",
                    evidence=f"similarité {p['similarity']:.2f}"))
    return findings


def pairs_from_findings(findings: list[Finding], rule: str) -> set[tuple[str, ...]]:
    return {tuple(sorted((f.requirement_id, f.related[0]))) for f in findings if f.rule == rule and f.related}
