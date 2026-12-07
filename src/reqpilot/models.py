"""Modèles de données : exigences, cas de test, anomalies et résultats d'analyse.

Pydantic valide les fichiers d'entrée et sert aussi de schéma de « sortie structurée » au LLM :
le modèle ne peut répondre que dans ces formes, vérifiées avant toute utilisation.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

ASIL_ORDER = {"QM": 0, "A": 1, "B": 2, "C": 3, "D": 4}


class Requirement(BaseModel):
    id: str
    text: str
    level: Literal["SYS", "SW"] = "SYS"
    feature: str = ""
    asil: Literal["QM", "A", "B", "C", "D"] = "QM"
    parents: list[str] = Field(default_factory=list)


class TestCase(BaseModel):
    __test__ = False  # pas une classe de test pytest
    id: str
    verifies: list[str] = Field(default_factory=list)


class Issue(BaseModel):
    id: str
    title: str
    description: str = ""


class Project(BaseModel):
    name: str = "Projet"
    requirements: list[Requirement]
    tests: list[TestCase] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)

    def requirement(self, rid: str) -> Requirement | None:
        return next((r for r in self.requirements if r.id == rid), None)


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class Finding(BaseModel):
    """Un défaut détecté, toujours relié à la règle qui le justifie."""

    requirement_id: str
    rule: str  # VAGUE, COMPOUND, CONFLICT, ORPHAN...
    severity: Severity
    message: str
    evidence: str = ""  # extrait du texte en cause
    related: list[str] = Field(default_factory=list)  # autre exigence (conflit, doublon)
    source: Literal["rules", "llm"] = "rules"


# --- Sorties structurées demandées au LLM -------------------------------------------------

DefectType = Literal["VAGUE", "ESCAPE", "OPEN_ENDED", "MISSING_UNIT", "COMPOUND", "WEAK_MODAL", "PRONOUN"]


class LLMDefect(BaseModel):
    type: DefectType
    evidence: str = Field(description="Mots exacts de l'exigence qui posent problème")
    explanation: str = Field(description="Pourquoi c'est un défaut, en une phrase")


class LLMReview(BaseModel):
    defects: list[LLMDefect] = Field(default_factory=list)
    rewrite: str = Field("", description="Reformulation EARS, une seule exigence, sans inventer de valeur")
    missing_information: list[str] = Field(
        default_factory=list, description="Valeurs à demander à l'ingénieur système, au lieu de les inventer"
    )
    test_cases: list[str] = Field(default_factory=list, description="Cas de test vérifiables, au plus 3")


class LLMConflictCheck(BaseModel):
    conflict: bool
    explanation: str


class LLMIssueLink(BaseModel):
    linked_requirements: list[str] = Field(description="Identifiants choisis parmi les candidats fournis")
    rationale: str


class RequirementReview(BaseModel):
    requirement_id: str
    ears_pattern: str
    findings: list[Finding]
    rewrite: str = ""
    missing_information: list[str] = Field(default_factory=list)
    test_cases: list[str] = Field(default_factory=list)
    critic_notes: list[str] = Field(default_factory=list)
    mode: Literal["offline", "llm"] = "offline"


class IssueTriage(BaseModel):
    issue_id: str
    linked_requirements: list[str]
    candidates: list[tuple[str, float]]
    duplicate_of: str | None = None
    safety_relevant: bool
    human_review_required: bool
    reasons: list[str]
    mode: Literal["offline", "llm"] = "offline"
