"""Traçabilité : liens exigences système → exigences logicielles → cas de test.

Vérifications (toutes déterministes) :
- ORPHAN         : exigence logicielle sans exigence système parente ;
- BROKEN_LINK    : parent cité qui n'existe pas ;
- UNTESTED       : exigence vérifiée par aucun cas de test ;
- ASIL_DOWNGRADE : exigence enfant d'un niveau ASIL inférieur à son parent. En sécurité
  fonctionnelle, un niveau ne peut baisser que par une décomposition ASIL justifiée : l'outil
  ne peut pas le savoir, il demande donc une vérification humaine.
"""

from __future__ import annotations

from .models import ASIL_ORDER, Finding, Project, Severity


def check_traceability(project: Project) -> list[Finding]:
    ids = {r.id for r in project.requirements}
    tested = {rid for t in project.tests for rid in t.verifies}
    by_id = {r.id: r for r in project.requirements}
    out = []
    for r in project.requirements:
        if r.level == "SW" and not r.parents:
            out.append(Finding(requirement_id=r.id, rule="ORPHAN", severity=Severity.ERROR,
                               message="Exigence logicielle sans exigence système parente : d'où vient-elle ?"))
        for p in r.parents:
            if p not in ids:
                out.append(Finding(requirement_id=r.id, rule="BROKEN_LINK", severity=Severity.ERROR, related=[p],
                                   message=f"Parent {p} introuvable dans le référentiel.", evidence=p))
            elif ASIL_ORDER[r.asil] < ASIL_ORDER[by_id[p].asil]:
                out.append(Finding(
                    requirement_id=r.id, rule="ASIL_DOWNGRADE", severity=Severity.WARNING, related=[p],
                    message=f"ASIL {r.asil} sous un parent ASIL {by_id[p].asil} : décomposition à justifier.",
                    evidence=f"{r.asil} < {by_id[p].asil}"))
        if r.id not in tested:
            out.append(Finding(requirement_id=r.id, rule="UNTESTED", severity=Severity.WARNING,
                               message="Aucun cas de test ne vérifie cette exigence."))
    return out


def matrix(project: Project) -> list[dict]:
    """Matrice de traçabilité : une ligne par exigence, avec enfants et tests."""
    children: dict[str, list[str]] = {}
    for r in project.requirements:
        for p in r.parents:
            children.setdefault(p, []).append(r.id)
    tests: dict[str, list[str]] = {}
    for t in project.tests:
        for rid in t.verifies:
            tests.setdefault(rid, []).append(t.id)
    return [{"id": r.id, "level": r.level, "feature": r.feature, "asil": r.asil, "parents": r.parents,
             "children": children.get(r.id, []), "tests": tests.get(r.id, [])} for r in project.requirements]


def coverage(project: Project) -> dict:
    m = matrix(project)
    n = len(m)
    return {
        "requirements": n,
        "tested": sum(1 for row in m if row["tests"]),
        "test_coverage": (sum(1 for row in m if row["tests"]) / n) if n else 0.0,
        "sw_with_parent": sum(1 for row in m if row["level"] == "SW" and row["parents"]),
        "sw_total": sum(1 for row in m if row["level"] == "SW"),
    }
