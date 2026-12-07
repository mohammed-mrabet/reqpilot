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


# --- conflits logiques : « shall » contre « shall not » dans des situations qui se recouvrent ----

_STOP = set("""a an the of to in on at for with by from and or is are be been it its this that when while if then
than shall not system vehicle within after before any each all""".split())
_SPEED = re.compile(r"speed[^,.]*?\b(below|under|above|over|between)\s+(-?\d+(?:[.,]\d+)?)\s*(?:km/h)?"
                    r"(?:\s+and\s+(-?\d+(?:[.,]\d+)?)\s*km/h)?", re.I)


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", _MASK.sub(" ", text.lower())) if w not in _STOP}


def speed_interval(text: str) -> tuple[float, float]:
    """Plage de vitesse où l'exigence s'applique ; sans condition de vitesse : toutes les vitesses."""
    m = _SPEED.search(text)
    if not m or " or " in text[m.start(): m.end() + 25].lower():
        return (float("-inf"), float("inf"))
    kind, x, y = m.group(1).lower(), float(m.group(2).replace(",", ".")), m.group(3)
    if kind in ("below", "under"):
        return (float("-inf"), x)
    if kind in ("above", "over"):
        return (x, float("inf"))
    return (x, float(y.replace(",", "."))) if y else (float("-inf"), float("inf"))


def split_condition(text: str) -> tuple[str, str]:
    """(condition, réponse) : ce qui précède « the X shall » et ce qui suit « shall (not) »."""
    parts = re.split(r"\bshall\b(?:\s+not\b)?", text, maxsplit=1, flags=re.I)
    if len(parts) < 2:
        return "", text
    before, after = parts
    cond = before.rsplit(",", 1)[0] if "," in before else ""
    trailing = re.search(r"\b(when|while|if|after)\b(.*)$", after, re.I)
    if trailing:
        cond += " " + trailing.group(2)
        after = after[: trailing.start()]
    return cond, after


def logical_conflicts(reqs: list[Requirement]) -> list[tuple[str, str, str]]:
    """Paires (interdite, imposée, explication) : une exigence interdit ce qu'une autre impose dans une
    situation qui peut se produire en même temps (vitesses compatibles, condition incluse)."""
    out = []
    for a, b in combinations(reqs, 2):
        if a.feature != b.feature or a.level != b.level:
            continue
        neg_a, neg_b = bool(re.search(r"\bshall not\b", a.text, re.I)), bool(re.search(r"\bshall not\b", b.text, re.I))
        if neg_a == neg_b:
            continue
        neg, pos = (a, b) if neg_a else (b, a)
        cond_n, act_n = split_condition(neg.text)
        _, act_p = split_condition(pos.text)
        wa, wp = _words(act_n), _words(act_p)
        if not wa or len(wa & wp) / len(wa | wp) < 0.5:
            continue
        lo1, hi1 = speed_interval(neg.text)
        lo2, hi2 = speed_interval(pos.text)
        if max(lo1, lo2) >= min(hi1, hi2):
            continue  # plages de vitesse disjointes : pas de situation commune
        cond_words = _words(_SPEED.sub(" ", cond_n))
        if cond_words - _words(pos.text):
            continue  # la situation interdite n'est pas incluse dans celle de l'autre exigence
        out.append((neg.id, pos.id, "situation commune possible"))
    return out


def check_consistency(reqs: list[Requirement]) -> list[Finding]:
    findings = []
    for neg, pos, _ in logical_conflicts(reqs):
        for rid, other in ((neg, pos), (pos, neg)):
            findings.append(Finding(
                requirement_id=rid, rule="CONFLICT", severity=Severity.ERROR, related=[other],
                message=f"Conflit logique avec {other} : l'une impose ce que l'autre interdit dans une situation "
                        "qui peut se produire (vitesses compatibles, condition incluse).",
                evidence="shall / shall not"))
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
