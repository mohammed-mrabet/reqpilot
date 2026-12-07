"""Analyse complète d'un projet : qualité, cohérence, traçabilité et tri des anomalies."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .agents import build_review_graph, confirm_conflict, refine_triage_with_llm, review_requirement
from .consistency import CONFLICT_THRESHOLD, candidate_pairs, check_consistency
from .llm import StructuredLLM, get_llm
from .models import Finding, IssueTriage, Project, RequirementReview, Severity
from .traceability import check_traceability, coverage, matrix
from .triage import effective_asil, triage_offline

LLM_CONFLICT_MIN_SIMILARITY = 0.40  # en mode LLM, on soumet plus de paires au modèle


@dataclass
class Analysis:
    project: Project
    mode: str
    reviews: list[RequirementReview]
    consistency: list[Finding]
    traceability: list[Finding]
    triage: list[IssueTriage]
    coverage: dict
    matrix: list[dict]
    llm_calls: int = 0
    notes: list[str] = field(default_factory=list)

    def findings_for(self, rid: str) -> list[Finding]:
        review = next(r for r in self.reviews if r.requirement_id == rid)
        return review.findings + [f for f in self.consistency + self.traceability if f.requirement_id == rid]

    def summary(self) -> dict:
        all_f = [f for r in self.reviews for f in r.findings] + self.consistency + self.traceability
        errors = [f for f in all_f if f.severity == Severity.ERROR]
        by_rule: dict[str, int] = {}
        for f in all_f:
            if f.severity != Severity.INFO:
                by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
        clean = sum(1 for r in self.project.requirements
                    if not any(f.severity != Severity.INFO for f in self.findings_for(r.id)))
        return {
            "requirements": len(self.project.requirements), "clean_requirements": clean, "errors": len(errors),
            "by_rule": dict(sorted(by_rule.items(), key=lambda kv: -kv[1])), "coverage": self.coverage,
            "issues": len(self.triage), "issues_safety": sum(t.safety_relevant for t in self.triage),
            "issues_human_review": sum(t.human_review_required for t in self.triage),
            "issues_duplicates": sum(1 for t in self.triage if t.duplicate_of), "mode": self.mode,
            "llm_calls": self.llm_calls,
        }

    def to_json(self) -> dict:
        return {
            "project": self.project.name, "summary": self.summary(), "notes": self.notes,
            "requirements": [r.model_dump() | {"text": self.project.requirement(r.requirement_id).text,
                                               "feature": self.project.requirement(r.requirement_id).feature,
                                               "asil": self.project.requirement(r.requirement_id).asil,
                                               "level": self.project.requirement(r.requirement_id).level}
                             for r in self.reviews],
            "consistency": [f.model_dump() for f in self.consistency],
            "traceability": [f.model_dump() for f in self.traceability],
            "matrix": self.matrix,
            "issues": [t.model_dump() | {"title": i.title, "description": i.description}
                       for t, i in zip(self.triage, self.project.issues, strict=True)],
        }


def _llm_conflicts(project: Project, llm: StructuredLLM) -> tuple[list[Finding], list[str]]:
    by_id = {r.id: r for r in project.requirements}
    findings, notes = [], []
    for p in candidate_pairs(project.requirements):
        if not p["differing_units"] or p["similarity"] < LLM_CONFLICT_MIN_SIMILARITY:
            continue
        check = confirm_conflict(by_id[p["a"]], by_id[p["b"]], llm)
        if not check.conflict:
            notes.append(f"{p['a']} / {p['b']} : conflit écarté par le LLM ({check.explanation})")
            continue
        for rid, other in ((p["a"], p["b"]), (p["b"], p["a"])):
            findings.append(Finding(requirement_id=rid, rule="CONFLICT", severity=Severity.ERROR, related=[other],
                                    message=f"Conflit avec {other} : {check.explanation}",
                                    evidence=f"similarité {p['similarity']:.2f}", source="llm"))
    return findings, notes


def analyze(project: Project, mode: str = "auto", llm: StructuredLLM | None = None) -> Analysis:
    llm = llm if llm is not None else get_llm(mode)
    graph = build_review_graph(llm)
    reviews = [review_requirement(r, llm, graph) for r in project.requirements]
    notes = []
    if llm is None:
        consistency = check_consistency(project.requirements)
    else:
        # doublons et conflits logiques (shall / shall not) restent aux règles ; le LLM juge les conflits chiffrés
        dups = [f for f in check_consistency(project.requirements)
                if f.rule == "DUPLICATE" or f.evidence == "shall / shall not"]
        conflicts, notes = _llm_conflicts(project, llm)
        consistency = conflicts + dups
    triage = triage_offline(project)
    if llm is not None and project.issues:
        triage = refine_triage_with_llm(triage, project.issues, project.requirements, llm, effective_asil(project))
    used = ("replay" if getattr(llm, "replay", False) else "llm") if llm else "offline"
    return Analysis(project=project, mode=used, reviews=reviews, consistency=consistency,
                    traceability=check_traceability(project), triage=triage, coverage=coverage(project),
                    matrix=matrix(project), llm_calls=getattr(llm, "calls", 0), notes=notes)


def load_project(path: str | Path, issues: str | Path | None = None) -> Project:
    """Charge un projet JSON, ReqIF ou CSV ; `issues` ajoute des anomalies lues dans un CSV (export Jira)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        from .csv_io import read_project_csv

        return read_project_csv(path, issues)
    if suffix in (".reqif", ".xml"):
        from .reqif import read_reqif

        project = read_reqif(path)
    else:
        project = Project(**json.loads(path.read_text(encoding="utf-8")))
    if issues:
        from .csv_io import read_issues_csv

        project.issues = project.issues + read_issues_csv(issues)
    return project


__all__ = ["Analysis", "analyze", "load_project", "CONFLICT_THRESHOLD"]
