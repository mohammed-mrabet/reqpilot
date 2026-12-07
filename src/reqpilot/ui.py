"""Logique de l'interface, séparée de Streamlit pour être testée : textes annotés, tableaux, graphe
de traçabilité, décisions humaines sur les anomalies et exports.

Couleurs : trois catégories de défauts (qualité, cohérence, traçabilité) = les trois premières
couleurs d'une palette catégorielle validée pour le daltonisme. La couleur n'est jamais seule :
chaque défaut surligné porte aussi son nom.
"""

from __future__ import annotations

import csv
import html
import io
import re
import tempfile
from pathlib import Path

import pandas as pd

from .models import Finding, IssueTriage, Project, Severity
from .pipeline import Analysis
from .rules import DEFECT_RULES

CATEGORY_COLORS = {"Qualité": "#257de0", "Cohérence": "#f47230", "Traçabilité": "#00b894"}

RULES = {
    # règle : (catégorie, libellé court, explication pour l'ingénieur)
    "VAGUE": ("Qualité", "Vague", "Terme ou comportement non mesurable"),
    "ESCAPE": ("Qualité", "Échappatoire", "Clause qui rend la vérification impossible"),
    "OPEN_ENDED": ("Qualité", "Liste ouverte", "« etc. », « and similar »…"),
    "MISSING_UNIT": ("Qualité", "Unité manquante", "Valeur sans unité physique"),
    "COMPOUND": ("Qualité", "Composée", "Plusieurs exigences dans une phrase"),
    "WEAK_MODAL": ("Qualité", "Modal faible", "should / will / may au lieu de shall"),
    "PRONOUN": ("Qualité", "Pronom", "Sujet ambigu (it, they, this function)"),
    "CONFLICT": ("Cohérence", "Conflit", "Contredit une autre exigence"),
    "DUPLICATE": ("Cohérence", "Doublon", "Même exigence, autres mots"),
    "ORPHAN": ("Traçabilité", "Orpheline", "Exigence logicielle sans parent"),
    "BROKEN_LINK": ("Traçabilité", "Lien cassé", "Parent introuvable"),
    "UNTESTED": ("Traçabilité", "Non testée", "Aucun cas de test"),
    "ASIL_DOWNGRADE": ("Traçabilité", "ASIL abaissé", "Décomposition ASIL à justifier"),
}

_MARK_BG = {"Qualité": "rgba(37,125,224,.22)", "Cohérence": "rgba(244,114,48,.25)", "Traçabilité": "rgba(0,184,148,.22)"}

CSS = """
<style>
.rp-text{font-size:1.05rem;line-height:2.1;padding:.9rem 1.1rem;border-radius:10px;
  border:1px solid rgba(128,128,128,.25);background:rgba(128,128,128,.06)}
.rp-mark{border-radius:4px;padding:.1rem .25rem;border-bottom:2px solid}
.rp-mark sup{font-size:.62rem;font-weight:700;letter-spacing:.02em;margin-left:.2rem;opacity:.9}
.rp-tbd{background:rgba(242,166,0,.28);border:1px dashed #d28e05;border-radius:4px;padding:0 .25rem;font-weight:600}
.rp-chip{display:inline-block;font-size:.75rem;font-weight:600;padding:.12rem .55rem;border-radius:999px;
  margin:0 .3rem .3rem 0;border:1px solid rgba(128,128,128,.35)}
.rp-dot{display:inline-block;width:.6rem;height:.6rem;border-radius:50%;margin-right:.35rem;vertical-align:middle}
.rp-card{border:1px solid rgba(128,128,128,.25);border-radius:10px;padding:.75rem 1rem;margin-bottom:.6rem}
.rp-muted{opacity:.7;font-size:.88rem}
.rp-req{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.85rem;font-weight:600}
.rp-safety{background:#ec4647;color:#fff;border-color:#ec4647}
.rp-good{background:rgba(0,138,23,.15);border-color:#008a17}
.rp-warn{background:rgba(242,166,0,.18);border-color:#d28e05}
</style>
"""


def category(rule: str) -> str:
    return RULES.get(rule, ("Qualité", rule, ""))[0]


def chip(text: str, cls: str = "", color: str | None = None) -> str:
    dot = f'<span class="rp-dot" style="background:{color}"></span>' if color else ""
    return f'<span class="rp-chip {cls}">{dot}{html.escape(text)}</span>'


def rule_chip(rule: str) -> str:
    cat, label, _ = RULES.get(rule, ("Qualité", rule, ""))
    return chip(label, color=CATEGORY_COLORS[cat])


# --- texte annoté ---------------------------------------------------------------------------

def _spans(text: str, findings: list[Finding]) -> list[tuple[int, int, str]]:
    low, spans = text.lower(), []
    for f in findings:
        if f.rule not in DEFECT_RULES or not f.evidence:
            continue
        for piece in re.split(r"\s*…\s*", f.evidence.lower()):  # « shall … shall » : chaque morceau
            piece = piece.strip()
            if not piece:
                continue
            for m in re.finditer(re.escape(piece), low):
                spans.append((m.start(), m.end(), f.rule))
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    kept, end = [], -1
    for s in spans:
        if s[0] >= end:  # pas de chevauchement : le premier (le plus long) gagne
            kept.append(s)
            end = s[1]
    return kept


def highlight(text: str, findings: list[Finding]) -> str:
    """Exigence en HTML, mots fautifs surlignés avec le nom du défaut (la couleur n'est jamais seule)."""
    out, pos = [], 0
    for start, end, rule in _spans(text, findings):
        cat, label, why = RULES[rule]
        out.append(html.escape(text[pos:start]))
        out.append(f'<span class="rp-mark" title="{html.escape(why)}" style="background:{_MARK_BG[cat]};'
                   f'border-color:{CATEGORY_COLORS[cat]}">{html.escape(text[start:end])}'
                   f'<sup>{html.escape(label.upper())}</sup></span>')
        pos = end
    out.append(html.escape(text[pos:]))
    return f'<div class="rp-text">{"".join(out)}</div>'


def highlight_tbd(text: str, inline: bool = False) -> str:
    """Reformulation : les informations à fournir par l'ingénieur ([TBD: …]) ressortent."""
    body = re.sub(r"\[TBD[^\]]*\]", lambda m: f'<span class="rp-tbd">{m.group(0)}</span>', html.escape(text))
    return body if inline else f'<div class="rp-text">{body}</div>'


# --- tableaux -------------------------------------------------------------------------------

def status(findings: list[Finding]) -> str:
    if any(f.severity == Severity.ERROR for f in findings):
        return "❌ À corriger"
    if any(f.severity == Severity.WARNING for f in findings):
        return "⚠️ À vérifier"
    return "✅ Conforme"


def requirements_frame(analysis: Analysis) -> pd.DataFrame:
    rows = []
    for r in analysis.project.requirements:
        fs = [f for f in analysis.findings_for(r.id) if f.severity != Severity.INFO]
        rows.append({
            "Statut": status(fs), "ID": r.id, "Niveau": r.level, "Fonction": r.feature or "–", "ASIL": r.asil,
            "Défauts": ", ".join(dict.fromkeys(RULES.get(f.rule, ("", f.rule, ""))[1] for f in fs)) or "–",
            "rules": sorted({f.rule for f in fs}), "Erreurs": sum(f.severity == Severity.ERROR for f in fs),
            "Texte": r.text,
        })
    return pd.DataFrame(rows)


def filter_requirements(df: pd.DataFrame, features=(), asils=(), rules=(), only_defects=False, query="") -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    if features:
        m &= df["Fonction"].isin(features)
    if asils:
        m &= df["ASIL"].isin(asils)
    if rules:
        m &= df["rules"].apply(lambda rs: bool(set(rs) & set(rules)))
    if only_defects:
        m &= df["Statut"] != "✅ Conforme"
    if query:
        q = query.lower()
        m &= df["ID"].str.lower().str.contains(q, regex=False) | df["Texte"].str.lower().str.contains(q, regex=False)
    return df[m]


def defect_counts(analysis: Analysis) -> pd.DataFrame:
    """Un défaut par (exigence, règle) ; un conflit compte une fois par exigence concernée."""
    by_id = {r.id: r for r in analysis.project.requirements}
    seen, rows = set(), []
    for r in analysis.project.requirements:
        for f in analysis.findings_for(r.id):
            if f.severity == Severity.INFO or f.rule not in RULES or (r.id, f.rule) in seen:
                continue
            seen.add((r.id, f.rule))
            cat, label, _ = RULES[f.rule]
            rows.append({"Règle": label, "Catégorie": cat, "Fonction": by_id[r.id].feature or "–", "ID": r.id})
    return pd.DataFrame(rows, columns=["Règle", "Catégorie", "Fonction", "ID"])


def attention_points(analysis: Analysis) -> list[dict]:
    """Ce qu'un responsable doit voir en premier : conflits, ASIL C/D à corriger, liens cassés."""
    by_id = {r.id: r for r in analysis.project.requirements}
    points, pairs = [], set()
    for f in analysis.consistency:
        if f.rule == "CONFLICT" and f.related:
            pair = tuple(sorted((f.requirement_id, f.related[0])))
            if pair not in pairs:
                pairs.add(pair)
                points.append({"kind": "Conflit", "ids": list(pair), "text": f.message})
    for f in analysis.traceability:
        if f.rule in ("BROKEN_LINK", "ORPHAN", "ASIL_DOWNGRADE"):
            points.append({"kind": RULES[f.rule][1], "ids": [f.requirement_id], "text": f.message})
    for r in analysis.reviews:
        req = by_id[r.requirement_id]
        bad = [f for f in r.findings if f.severity == Severity.ERROR]
        if bad and req.asil in ("C", "D"):
            labels = ", ".join(dict.fromkeys(RULES[f.rule][1] for f in bad if f.rule in RULES))
            points.append({"kind": f"ASIL {req.asil} à corriger", "ids": [req.id], "text": labels})
    return points


# --- traçabilité ----------------------------------------------------------------------------

def trace_dot(analysis: Analysis, feature: str | None = None) -> str:
    """Graphe exigence système → logicielle → test (Graphviz DOT), coloré par statut."""
    project = analysis.project
    reqs = [r for r in project.requirements if not feature or r.feature == feature]
    ids = {r.id for r in project.requirements}
    shown = {r.id for r in reqs}
    colors = {"❌": "#ec4647", "⚠️": "#f2a600", "✅": "#008a17"}
    lines = ['digraph G {', 'rankdir=LR; bgcolor="transparent"; nodesep=0.25; ranksep=0.9;',
             'node [fontname="Helvetica" fontsize=10 style="rounded,filled" fillcolor="white" penwidth=2];',
             'edge [color="#8a8a8a" arrowsize=0.6];']
    for r in reqs:
        st = status([f for f in analysis.findings_for(r.id) if f.severity != Severity.INFO])
        shape = "box" if r.level == "SYS" else "box"
        fill = "#eef4fd" if r.level == "SYS" else "#f6f6f6"
        lines.append(f'"{r.id}" [shape={shape} color="{colors[st.split()[0]]}" fillcolor="{fill}" '
                     f'label="{r.id}\\nASIL {r.asil}" tooltip="{html.escape(r.text)}"];')
        for p in r.parents:
            if p not in ids:
                lines.append(f'"{p}" [shape=box style="dashed" color="#ec4647" fontcolor="#ec4647" label="{p}\\nintrouvable"];')
                lines.append(f'"{p}" -> "{r.id}" [color="#ec4647" style=dashed];')
            elif p in shown:
                lines.append(f'"{p}" -> "{r.id}";')
    for t in project.tests:
        targets = [rid for rid in t.verifies if rid in shown]
        if targets:
            lines.append(f'"{t.id}" [shape=ellipse style="filled" fillcolor="#f2f2f2" color="#9c9c9c" penwidth=1];')
            lines.extend(f'"{rid}" -> "{t.id}" [style=dotted];' for rid in targets)
    lines.append("}")
    return "\n".join(lines)


def matrix_frame(analysis: Analysis, feature: str | None = None) -> pd.DataFrame:
    rows = [{"ID": m["id"], "Niveau": m["level"], "ASIL": m["asil"], "Parents": ", ".join(m["parents"]) or "–",
             "Enfants": ", ".join(m["children"]) or "–", "Tests": ", ".join(m["tests"]) or "⚠️ aucun"}
            for m in analysis.matrix if not feature or m["feature"] == feature]
    return pd.DataFrame(rows)


# --- décisions humaines sur les anomalies ---------------------------------------------------

DECISIONS = ["À décider", "Valider", "Corriger", "Rejeter"]


def decisions_frame(analysis: Analysis, decisions: dict[str, dict]) -> pd.DataFrame:
    """Une ligne par anomalie : proposition de l'outil et décision de l'ingénieur."""
    rows = []
    for t, issue in zip(analysis.triage, analysis.project.issues, strict=True):
        d = decisions.get(t.issue_id, {})
        choice = d.get("decision", "À décider")
        final = d.get("links") if choice == "Corriger" else (t.linked_requirements if choice == "Valider" else [])
        rows.append({
            "Anomalie": t.issue_id, "Titre": issue.title, "Sécurité": "oui" if t.safety_relevant else "non",
            "Liens proposés": ", ".join(t.linked_requirements), "Doublon proposé": t.duplicate_of or "",
            "Décision": choice, "Liens retenus": ", ".join(final or []), "Commentaire": d.get("comment", ""),
        })
    return pd.DataFrame(rows)


def triage_progress(triage: list[IssueTriage], decisions: dict[str, dict]) -> tuple[int, int, int]:
    """(décidées, total, anomalies de sécurité encore sans décision)."""
    done = {k for k, v in decisions.items() if v.get("decision", "À décider") != "À décider"}
    pending_safety = sum(1 for t in triage if t.safety_relevant and t.issue_id not in done)
    return len(done & {t.issue_id for t in triage}), len(triage), pending_safety


# --- exports --------------------------------------------------------------------------------

def findings_csv(analysis: Analysis) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["requirement_id", "rule", "category", "severity", "evidence", "related", "source", "message"])
    for r in analysis.project.requirements:
        for f in analysis.findings_for(r.id):
            w.writerow([r.id, f.rule, category(f.rule), f.severity.value, f.evidence, " ".join(f.related), f.source,
                        f.message])
    return "﻿" + buf.getvalue()  # BOM : Excel ouvre les accents correctement


def reqif_bytes(analysis: Analysis) -> bytes:
    from .reqif import write_reqif

    findings = {r.id: [f.rule for f in analysis.findings_for(r.id) if f.severity != Severity.INFO]
                for r in analysis.project.requirements}
    with tempfile.TemporaryDirectory() as tmp:
        path = write_reqif(analysis.project, Path(tmp) / "reqpilot.reqif", findings)
        return Path(path).read_bytes()


def project_signature(project: Project) -> str:
    import hashlib

    return hashlib.sha1(project.model_dump_json().encode("utf-8")).hexdigest()[:16]
