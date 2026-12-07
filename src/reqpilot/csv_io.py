"""Import CSV : exigences et anomalies exportées d'un outil (DOORS, Polarion, Jira, Excel).

Chaque outil nomme ses colonnes à sa façon ; on reconnaît les noms courants sans tenir compte de la
casse, des espaces ni des accents (« Object Text », « Summary », « Issue key »…). Le séparateur
(virgule, point-virgule, tabulation) est détecté, et le BOM d'Excel est ignoré.

    reqpilot analyze exigences.csv --issues anomalies.csv

Colonnes des exigences : id, texte (obligatoires), niveau, fonction, ASIL, parents, tests.
Colonnes des anomalies : id, titre (obligatoires), description.
Les listes (parents, tests) acceptent « ; », « , », « | » ou des espaces comme séparateurs.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from .models import Issue, Project, Requirement, TestCase

REQ_COLUMNS = {
    "id": ["id", "req id", "requirement id", "object identifier", "absolute number", "key", "issue key", "identifiant"],
    "text": ["text", "object text", "requirement", "requirement text", "description", "texte", "exigence", "summary"],
    "level": ["level", "type", "object type", "niveau"],
    "feature": ["feature", "function", "component", "module", "fonction", "composant"],
    "asil": ["asil", "safety level", "asil level", "niveau asil"],
    "parents": ["parents", "parent", "derived from", "satisfies", "links", "parent id", "trace", "exigences parentes"],
    "tests": ["tests", "test cases", "verified by", "validated by", "test", "cas de test"],
}
ISSUE_COLUMNS = {
    "id": ["id", "issue key", "key", "issue id", "defect id", "identifiant"],
    "title": ["title", "summary", "titre", "resume", "subject"],
    "description": ["description", "details", "steps to reproduce", "comment"],
}


class CSVFormatError(ValueError):
    pass


def _norm(name: str) -> str:
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[\s_\-]+", " ", name).strip().lower()


def _rows(path: str | Path) -> list[dict[str, str]]:
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    return [{_norm(k): (v or "").strip() for k, v in row.items() if k} for row in reader]


def _resolve(header: list[str], aliases: dict[str, list[str]], required: list[str], path) -> dict[str, str]:
    found = {}
    for field, names in aliases.items():
        col = next((n for n in names if n in header), None)
        if col and col not in found.values():
            found[field] = col
    missing = [f for f in required if f not in found]
    if missing:
        raise CSVFormatError(f"{path} : colonne(s) introuvable(s) {missing} ; colonnes lues : {header}")
    return found


def _split(value: str) -> list[str]:
    return [v for v in re.split(r"[;,|\s]+", value) if v]


def _level(value: str) -> str:
    v = value.upper()
    return "SW" if v.startswith(("SW", "SOFT", "LOG")) else "SYS"


def _asil(value: str) -> str:
    v = value.upper().replace("ASIL", "").strip(" -")
    return v if v in ("QM", "A", "B", "C", "D") else "QM"


def read_requirements_csv(path: str | Path) -> tuple[list[Requirement], list[TestCase]]:
    rows = _rows(path)
    if not rows:
        return [], []
    col = _resolve(list(rows[0]), REQ_COLUMNS, ["id", "text"], path)
    reqs, verifies = [], {}
    for row in rows:
        rid, text = row[col["id"]], row[col["text"]]
        if not rid or not text:
            continue  # titres de chapitre DOORS, lignes vides
        reqs.append(Requirement(
            id=rid, text=text,
            level=_level(row.get(col.get("level", ""), "")),
            feature=row.get(col.get("feature", ""), ""),
            asil=_asil(row.get(col.get("asil", ""), "")),
            parents=_split(row.get(col.get("parents", ""), "")),
        ))
        for tid in _split(row.get(col.get("tests", ""), "")):
            verifies.setdefault(tid, []).append(rid)
    return reqs, [TestCase(id=t, verifies=r) for t, r in verifies.items()]


def read_issues_csv(path: str | Path) -> list[Issue]:
    rows = _rows(path)
    if not rows:
        return []
    col = _resolve(list(rows[0]), ISSUE_COLUMNS, ["id", "title"], path)
    return [Issue(id=row[col["id"]], title=row[col["title"]], description=row.get(col.get("description", ""), ""))
            for row in rows if row[col["id"]] and row[col["title"]]]


def read_project_csv(requirements: str | Path, issues: str | Path | None = None, name: str | None = None) -> Project:
    reqs, tests = read_requirements_csv(requirements)
    return Project(name=name or Path(requirements).stem, requirements=reqs, tests=tests,
                   issues=read_issues_csv(issues) if issues else [])
