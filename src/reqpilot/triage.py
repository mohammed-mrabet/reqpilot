"""Tri des anomalies : exigences concernées, doublons et pertinence pour la sécurité.

Règle de conception : l'outil propose, l'humain décide. Toute anomalie qui touche la sécurité
(freinage ou direction non voulus ou absents, exigence ASIL C ou D) part en revue humaine, quel que
soit le niveau de confiance. Un faux positif coûte quelques minutes à un ingénieur ; un faux
négatif peut laisser passer un défaut dangereux.
"""

from __future__ import annotations

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .models import ASIL_ORDER, Issue, IssueTriage, Project
from .retrieval import RequirementIndex, tokenize

DUPLICATE_THRESHOLD = 0.30
LINK_RATIO = 0.75  # une 2e exigence est liée si son score atteint 75 % du meilleur (réglé sur dev)
LOW_CONFIDENCE_SCORE = 5.0

SAFETY_PATTERNS = [
    r"\bno (?:emergency )?braking\b", r"\bdid not brake\b", r"\bwithout (?:any )?braking\b",
    r"\b(?:false|phantom|ghost|unexpected|sudden|unintended) (?:emergency )?braking\b", r"\bbraking triggered\b",
    r"\bbraked\b", r"\bkept (?:steering|braking|accelerating)\b", r"\bdoes not (?:deactivate|release|hand back)\b",
    r"\b(?:stays?|remains?|stayed) (?:active|engaged)\b", r"\bsafe state\b", r"\bsteering torque\b",
    r"\bcorrective (?:steering )?torque\b", r"\bdid not slow\b", r"\bnot classified\b|\bclassified as (?:an )?unknown\b",
]


def safety_keywords(text: str) -> list[str]:
    low = text.lower()
    return [m.group(0) for p in SAFETY_PATTERNS if (m := re.search(p, low))]


def _issue_text(i: Issue) -> str:
    return f"{i.title}. {i.description}"


def find_duplicates(issues: list[Issue], top_links: dict[str, list[str]]) -> dict[str, str]:
    """Doublon = texte proche ET mêmes exigences en tête : l'anomalie la plus ancienne est l'originale."""
    if len(issues) < 2:
        return {}
    vec = TfidfVectorizer(analyzer=lambda t: tokenize(t, expand=True), sublinear_tf=True)
    sim = cosine_similarity(vec.fit_transform([_issue_text(i) for i in issues]))
    dup = {}
    for j, b in enumerate(issues):
        best, best_s = None, DUPLICATE_THRESHOLD
        for i in range(j):
            a = issues[i]
            same_target = bool(set(top_links[a.id][:2]) & set(top_links[b.id][:1]))
            if same_target and sim[i, j] >= best_s and a.id not in dup:
                best, best_s = a.id, sim[i, j]
        if best:
            dup[b.id] = best
    return dup


def effective_asil(project: Project) -> dict[str, str]:
    """ASIL retenu pour la sécurité : le plus élevé entre l'exigence et ses ancêtres.

    Tant qu'une décomposition ASIL n'est pas justifiée, une exigence enfant hérite du niveau de
    son parent (voir la règle ASIL_DOWNGRADE de la traçabilité).
    """
    by_id = {r.id: r for r in project.requirements}
    cache: dict[str, str] = {}

    def level(rid: str, seen: frozenset = frozenset()) -> str:
        if rid in cache:
            return cache[rid]
        r = by_id[rid]
        best = r.asil
        for p in r.parents:
            if p in by_id and p not in seen:
                pl = level(p, seen | {rid})
                if ASIL_ORDER[pl] > ASIL_ORDER[best]:
                    best = pl
        cache[rid] = best
        return best

    return {rid: level(rid) for rid in by_id}


def triage_offline(project: Project) -> list[IssueTriage]:
    index = RequirementIndex(project.requirements)
    asil = effective_asil(project)
    cands = {i.id: index.search_issue(i, k=5) for i in project.issues}
    links = {}
    for iid, c in cands.items():
        top = c[0][1] if c else 0.0
        links[iid] = [rid for rid, s in c[:2] if top > 0 and s >= LINK_RATIO * top]
    dups = find_duplicates(project.issues, {k: [r for r, _ in v] for k, v in cands.items()})

    out = []
    for issue in project.issues:
        linked = links[issue.id]
        kw = safety_keywords(_issue_text(issue))
        high_asil = [r for r in linked if ASIL_ORDER[asil[r]] >= ASIL_ORDER["C"]]
        safety = bool(kw or high_asil)
        top_score = cands[issue.id][0][1] if cands[issue.id] else 0.0
        reasons = []
        if kw:
            reasons.append(f"mots de sécurité : {', '.join(kw)}")
        if high_asil:
            reasons.append(f"exigence ASIL C/D concernée : {', '.join(high_asil)}")
        if top_score < LOW_CONFIDENCE_SCORE:
            reasons.append("lien incertain (score de recherche faible)")
        if issue.id in dups:
            reasons.append(f"doublon probable de {dups[issue.id]}")
        out.append(IssueTriage(
            issue_id=issue.id, linked_requirements=linked, candidates=cands[issue.id][:5],
            duplicate_of=dups.get(issue.id), safety_relevant=safety,
            human_review_required=safety or top_score < LOW_CONFIDENCE_SCORE, reasons=reasons))
    return propagate_safety(out)


def propagate_safety(triages: list[IssueTriage]) -> list[IssueTriage]:
    """Une anomalie qui touche la même exigence principale qu'une anomalie déjà jugée « sécurité »,
    ou qui en est le doublon, est relue comme telle : le même défaut ne change pas de gravité selon
    les mots choisis par le testeur."""
    flagged = {t.issue_id: t for t in triages if t.safety_relevant}
    by_req: dict[str, list[str]] = {}
    for t in flagged.values():
        if t.linked_requirements:
            by_req.setdefault(t.linked_requirements[0], []).append(t.issue_id)
    for t in triages:
        if t.safety_relevant:
            continue
        via = flagged.get(t.duplicate_of or "") and [t.duplicate_of]
        if not via and t.linked_requirements:
            via = by_req.get(t.linked_requirements[0])
        if via:
            t.safety_relevant = True
            t.human_review_required = True
            t.reasons.append(f"même exigence ou doublon qu'une anomalie de sécurité : {', '.join(via)}")
    return triages
