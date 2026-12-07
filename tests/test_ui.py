"""Logique de l'interface (sans Streamlit) : surlignage, filtres, graphe, décisions, exports."""

import pytest

from reqpilot import ui
from reqpilot.models import Finding, Severity
from reqpilot.pipeline import analyze, load_project


@pytest.fixture(scope="module")
def analysis():
    return analyze(load_project("data/novadrive_dev.json"), mode="offline")


def _f(rule, evidence):
    return Finding(requirement_id="R", rule=rule, severity=Severity.ERROR, message="m", evidence=evidence)


def test_highlight_marks_evidence_with_its_name_and_escapes_html():
    out = ui.highlight("The <AEB> shall warn quickly, if possible.", [_f("VAGUE", "quickly"), _f("ESCAPE", "if possible")])
    assert "&lt;AEB&gt;" in out and "<AEB>" not in out
    assert out.count('class="rp-mark"') == 2 and "VAGUE" in out and "ÉCHAPPATOIRE" in out


def test_highlight_splits_compound_evidence_and_ignores_overlaps():
    out = ui.highlight("A shall x and B shall y.", [_f("COMPOUND", "shall … shall"), _f("WEAK_MODAL", "shall x")])
    assert out.count('class="rp-mark"') == 2  # « shall x » et le second « shall », sans chevauchement


def test_tbd_placeholders_stand_out():
    assert 'class="rp-tbd"' in ui.highlight_tbd("within [TBD: delay] ms")
    assert ui.highlight_tbd("no placeholder", inline=True) == "no placeholder"


def test_requirements_frame_and_filters(analysis):
    df = ui.requirements_frame(analysis)
    assert len(df) == 47 and set(df["Statut"]) <= {"❌ À corriger", "⚠️ À vérifier", "✅ Conforme"}
    assert (ui.filter_requirements(df, rules=["VAGUE"])["rules"].apply(lambda r: "VAGUE" in r)).all()
    assert set(ui.filter_requirements(df, features=["ACC"], asils=["B"])["ASIL"]) == {"B"}
    assert len(ui.filter_requirements(df, query="sys-aeb-003")) == 1
    assert "✅ Conforme" not in set(ui.filter_requirements(df, only_defects=True)["Statut"])


def test_defect_counts_and_attention_points(analysis):
    counts = ui.defect_counts(analysis)
    assert not counts.duplicated(["ID", "Règle"]).any()
    kinds = {p["kind"] for p in ui.attention_points(analysis)}
    assert "Conflit" in kinds and "Lien cassé" in kinds


def test_trace_graph_shows_missing_parent(analysis):
    dot = ui.trace_dot(analysis, "ACC")
    assert dot.startswith("digraph") and "introuvable" in dot and "SYS-AEB" not in dot


def test_decisions_drive_progress_and_export(analysis):
    first, second = analysis.triage[0], analysis.triage[1]
    decisions = {first.issue_id: {"decision": "Valider", "links": [], "comment": "ok"},
                 second.issue_id: {"decision": "Corriger", "links": ["SYS-AEB-001"], "comment": ""}}
    done, total, pending = ui.triage_progress(analysis.triage, decisions)
    safety = sum(t.safety_relevant for t in analysis.triage)
    assert (done, total) == (2, 30) and pending == safety - first.safety_relevant - second.safety_relevant
    df = ui.decisions_frame(analysis, decisions).set_index("Anomalie")
    assert df.loc[first.issue_id, "Liens retenus"] == ", ".join(first.linked_requirements)
    assert df.loc[second.issue_id, "Liens retenus"] == "SYS-AEB-001"


def test_exports(analysis):
    csv_text = ui.findings_csv(analysis)
    assert csv_text.startswith("﻿") and "SYS-AEB-003;VAGUE;Qualité" in csv_text
    assert b"ReqPilot.Findings" in ui.reqif_bytes(analysis)
