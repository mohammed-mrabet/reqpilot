"""Interface web (Streamlit) : tester une exigence ou analyser un projet complet.

    streamlit run app.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

from reqpilot.agents import review_requirement  # noqa: E402
from reqpilot.llm import get_llm  # noqa: E402
from reqpilot.models import Project, Requirement, Severity  # noqa: E402
from reqpilot.pipeline import analyze, load_project  # noqa: E402
from reqpilot.report import render  # noqa: E402

DEMO = Path(__file__).parent / "data" / "novadrive_dev.json"

st.set_page_config(page_title="ReqPilot", layout="wide")
st.title("ReqPilot")
st.caption("Agent IA de revue d'exigences ADAS et de tri d'anomalies. Données de démonstration fictives.")
llm = get_llm("auto")
st.sidebar.write("Mode : **LLM (Groq)**" if llm else "Mode : **hors ligne** (règles). Ajoutez GROQ_API_KEY pour le LLM.")

one, project_tab = st.tabs(["Une exigence", "Un projet"])

with one:
    example = "The AEB system shall warn the driver quickly before an emergency braking, if possible."
    text = st.text_area("Exigence (en anglais)", example)
    c1, c2 = st.columns(2)
    feature = c1.text_input("Fonction", "ACC")
    asil = c2.selectbox("ASIL", ["QM", "A", "B", "C", "D"], index=2)
    if st.button("Analyser", type="primary"):
        review = review_requirement(Requirement(id="REQ", text=text, feature=feature, asil=asil), llm)
        st.write(f"**Structure EARS** : {review.ears_pattern}")
        bad = [f for f in review.findings if f.severity != Severity.INFO]
        if not bad:
            st.success("Aucun défaut détecté.")
        for f in review.findings:
            (st.error if f.severity == Severity.ERROR else st.info)(f"{f.rule} – {f.message}")
        if review.rewrite:
            st.write("**Reformulation proposée**")
            st.code(review.rewrite, language=None)
        for q in review.missing_information:
            st.write(f"❓ {q}")
        for t in review.test_cases:
            st.write(f"🧪 {t}")
        for n in review.critic_notes:
            st.warning(n)

with project_tab:
    up = st.file_uploader("Exigences : JSON, ReqIF ou CSV (export DOORS / Polarion)", type=["json", "reqif", "xml", "csv"])
    up_issues = st.file_uploader("Anomalies (facultatif) : CSV (export Jira)", type=["csv"])

    def _saved(f) -> str:
        with tempfile.NamedTemporaryFile(suffix=Path(f.name).suffix, delete=False) as tmp:
            tmp.write(f.getvalue())
        return tmp.name

    issues_path = _saved(up_issues) if up_issues else None
    if up is None:
        st.write("Aucun fichier : le projet de démonstration NovaDrive est utilisé.")
        project = load_project(DEMO, issues_path)
    elif up.name.endswith(".json") and not issues_path:
        project = Project(**json.loads(up.getvalue()))
    else:
        try:
            project = load_project(_saved(up), issues_path)
        except ValueError as e:
            st.error(str(e))
            st.stop()
    if st.button("Lancer l'analyse", type="primary"):
        with st.spinner("Analyse en cours…"):
            analysis = analyze(project, mode="llm" if llm else "offline", llm=llm)
        s = analysis.summary()
        cols = st.columns(4)
        cols[0].metric("Exigences", s["requirements"])
        cols[1].metric("Sans défaut", s["clean_requirements"])
        cols[2].metric("Couverture de test", f"{100 * s['coverage']['test_coverage']:.0f} %")
        cols[3].metric("Anomalies sécurité", f"{s['issues_safety']} / {s['issues']}")
        rows = []
        for r in project.requirements:
            fs = [f.rule for f in analysis.findings_for(r.id) if f.severity != Severity.INFO]
            rows.append({"id": r.id, "ASIL": r.asil, "défauts": ", ".join(fs) or "–", "texte": r.text})
        st.dataframe(rows, width="stretch", hide_index=True)
        st.download_button("Télécharger le rapport HTML", render(analysis), file_name="reqpilot_report.html",
                           mime="text/html")
