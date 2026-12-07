"""Interface web de ReqPilot (Streamlit).

    streamlit run app.py

Six vues : tableau de bord, exigences (texte annoté, avant / après), traçabilité (graphe),
anomalies (décision de l'ingénieur), test d'une exigence, exports.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

from reqpilot import __version__, ui  # noqa: E402
from reqpilot.agents import review_requirement  # noqa: E402
from reqpilot.llm import get_llm, load_dotenv  # noqa: E402
from reqpilot.models import Project, Requirement, Severity  # noqa: E402
from reqpilot.pipeline import Analysis, analyze, load_project  # noqa: E402
from reqpilot.report import render  # noqa: E402

DEMOS = {
    "Démo NovaDrive – dev (47 exigences)": ROOT / "data" / "novadrive_dev.json",
    "Démo NovaDrive – validation (22)": ROOT / "data" / "novadrive_validation.json",
    "Démo NovaDrive – test (19)": ROOT / "data" / "novadrive_test.json",
    "Démo CSV – export DOORS + Jira": ROOT / "examples" / "doors_export.csv",
}
MY_FILES = "Mes fichiers (JSON, ReqIF, CSV)"

st.set_page_config(page_title="ReqPilot – revue d'exigences ADAS", page_icon="🚗", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)
load_dotenv(str(ROOT / ".env"))


@st.cache_resource(show_spinner=False)
def _llm():
    return get_llm("auto")


def _saved(f) -> str:
    with tempfile.NamedTemporaryFile(suffix=Path(f.name).suffix, delete=False) as tmp:
        tmp.write(f.getvalue())
    return tmp.name


# --- barre latérale : source, mode, filtres ---------------------------------------------------

with st.sidebar:
    st.markdown(f"### 🚗 ReqPilot <span class='rp-muted'>v{__version__}</span>", unsafe_allow_html=True)
    source = st.selectbox("Projet à analyser", [*DEMOS, MY_FILES])
    project: Project | None = None
    if source == MY_FILES:
        up = st.file_uploader("Exigences", type=["json", "reqif", "xml", "csv"],
                              help="JSON ReqPilot, ReqIF (DOORS, Polarion, Jama) ou CSV exporté.")
        up_issues = st.file_uploader("Anomalies (facultatif)", type=["csv"], help="CSV exporté de Jira.")
        if up is not None:
            try:
                issues_path = _saved(up_issues) if up_issues else None
                if up.name.endswith(".json") and not issues_path:
                    project = Project(**json.loads(up.getvalue()))
                else:
                    project = load_project(_saved(up), issues_path)
            except Exception as e:  # message clair plutôt qu'une trace Python
                st.error(f"Fichier illisible : {e}")
    else:
        path = DEMOS[source]
        issues = ROOT / "examples" / "jira_issues.csv" if path.suffix == ".csv" else None
        project = load_project(path, issues)
        if path.suffix == ".json":
            project.name = f"NovaDrive (fictif) – {path.stem.split('_')[-1]}"

    llm = _llm()
    modes = ["Règles (hors ligne)", "Règles + LLM (Groq)"] if llm else ["Règles (hors ligne)"]
    mode_label = st.radio("Mode d'analyse", modes, help="Le mode LLM ajoute reformulations, questions et "
                          "cas de test. Il demande une clé GROQ_API_KEY dans le fichier .env.")
    use_llm = mode_label.startswith("Règles + LLM")
    if not llm:
        st.caption("Ajoutez `GROQ_API_KEY` dans `.env` pour activer le LLM.")
    run = st.button("Lancer l'analyse LLM", type="primary", width="stretch", disabled=project is None) if use_llm else False

    st.divider()
    st.markdown("**Filtres des exigences**")
    filt_placeholder = st.container()
    st.divider()
    st.caption("Données de démonstration **fictives**. ReqPilot propose, l'ingénieur décide.")


# --- analyse (gardée en mémoire tant que le projet et le mode ne changent pas) ----------------

st.title("Revue d'exigences ADAS")
if project is None:
    st.info("Déposez un fichier d'exigences dans la barre latérale, ou choisissez un projet de démonstration.")
    st.stop()

key = (ui.project_signature(project), use_llm)
cached: Analysis | None = st.session_state.get("analysis") if st.session_state.get("analysis_key") == key else None
if cached is None and (run or not use_llm):  # les règles sont instantanées ; le LLM attend le bouton
    with st.spinner("Analyse en cours… (mode LLM : environ 1 à 2 s par exigence)" if use_llm else "Analyse…"):
        cached = analyze(project, mode="llm" if use_llm else "offline", llm=llm if use_llm else None)
    st.session_state.update(analysis=cached, analysis_key=key, decisions={})
if cached is None:
    st.info(f"**{project.name}** : {len(project.requirements)} exigences, {len(project.issues)} anomalies. "
            "Cliquez sur **Lancer l'analyse** (mode LLM).")
    st.stop()
analysis: Analysis = cached
decisions: dict[str, dict] = st.session_state.setdefault("decisions", {})
for _t in analysis.triage:  # l'état des boutons est relu avant d'afficher la progression
    _d = decisions.setdefault(_t.issue_id, {"decision": "À décider", "links": list(_t.linked_requirements), "comment": ""})
    if f"dec_{_t.issue_id}" in st.session_state:
        _d["decision"] = st.session_state[f"dec_{_t.issue_id}"]
summary = analysis.summary()
req_df = ui.requirements_frame(analysis)
by_id = {r.id: r for r in project.requirements}
reviews = {r.requirement_id: r for r in analysis.reviews}

mode_chip = ui.chip("LLM + règles", "rp-good") if analysis.mode != "offline" else ui.chip("Règles seules")
st.markdown(f"**{project.name}** &nbsp;{mode_chip}"
            f"<span class='rp-muted'>{summary['llm_calls']} appels LLM</span>", unsafe_allow_html=True)

with filt_placeholder:
    f_feat = st.multiselect("Fonction", sorted(req_df["Fonction"].unique()), placeholder="Toutes")
    f_asil = st.multiselect("ASIL", ["QM", "A", "B", "C", "D"], placeholder="Tous")
    f_rule = st.multiselect("Type de défaut", list(ui.RULES), format_func=lambda r: ui.RULES[r][1], placeholder="Tous")
    f_only = st.toggle("Seulement les exigences à revoir")
    f_query = st.text_input("Rechercher (ID ou texte)", placeholder="ex. pedestrian, SYS-AEB")
filtered = ui.filter_requirements(req_df, f_feat, f_asil, f_rule, f_only, f_query)

tab_dash, tab_reqs, tab_trace, tab_issues, tab_one, tab_export = st.tabs(
    ["📊 Tableau de bord", "📝 Exigences", "🔗 Traçabilité", "🐞 Anomalies", "🧪 Tester une exigence", "⬇️ Exports"])


# --- 1. tableau de bord ---------------------------------------------------------------------

with tab_dash:
    n = summary["requirements"] or 1
    done, total, pending_safety = ui.triage_progress(analysis.triage, decisions)
    k = st.columns(5)
    k[0].metric("Exigences", summary["requirements"])
    k[1].metric("Conformes", f"{summary['clean_requirements']}  ({100 * summary['clean_requirements'] / n:.0f} %)")
    k[2].metric("À corriger", int((req_df["Statut"] == "❌ À corriger").sum()))
    k[3].metric("Couverture de test", f"{100 * summary['coverage']['test_coverage']:.0f} %")
    k[4].metric("Anomalies sécurité", f"{summary['issues_safety']} / {summary['issues']}",
                help="Anomalies qui touchent une exigence ASIL C/D ou décrivent un comportement dangereux.")
    if pending_safety:
        st.warning(f"🛡️ {pending_safety} anomalie(s) de sécurité attendent une décision humaine : onglet **Anomalies**.")

    counts = ui.defect_counts(analysis)
    left, right = st.columns([1.1, 1])
    with left:
        st.markdown("##### Défauts par type")
        if counts.empty:
            st.success("Aucun défaut détecté.")
        else:
            by_rule = counts.groupby(["Règle", "Catégorie"]).size().reset_index(name="Exigences")
            order = by_rule.sort_values(["Exigences", "Règle"], ascending=[False, True])["Règle"].tolist()
            base = alt.Chart(by_rule).encode(
                y=alt.Y("Règle:N", sort=order, title=None, axis=alt.Axis(labelOverlap=False, ticks=False, domain=False)))
            bars = base.mark_bar(cornerRadiusEnd=4).encode(
                x=alt.X("Exigences:Q", title=None, axis=None),
                color=alt.Color("Catégorie:N", scale=alt.Scale(domain=list(ui.CATEGORY_COLORS),
                                                                range=list(ui.CATEGORY_COLORS.values())),
                                legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Règle", "Catégorie", alt.Tooltip("Exigences:Q", title="Exigences concernées")])
            labels = base.mark_text(align="left", dx=5, fontSize=12, fontWeight=600, color="#8a8a8a").encode(
                x="Exigences:Q", text="Exigences:Q")
            st.session_state["rule_order"] = order
            st.altair_chart((bars + labels).properties(height=30 * len(by_rule)), width="stretch")
    with right:
        st.markdown("##### Où sont les défauts ? (fonction × type)")
        if not counts.empty:
            order = st.session_state.get("rule_order", None)
            heat = counts.groupby(["Fonction", "Règle"]).size().reset_index(name="Exigences")
            base = alt.Chart(heat).encode(
                x=alt.X("Fonction:N", title=None, axis=alt.Axis(labelAngle=0, ticks=False, domain=False),
                        scale=alt.Scale(paddingInner=0.08)),
                y=alt.Y("Règle:N", title=None, sort=order, axis=alt.Axis(ticks=False, domain=False),
                        scale=alt.Scale(paddingInner=0.12)))
            cells = base.mark_rect(cornerRadius=3).encode(
                color=alt.Color("Exigences:Q", scale=alt.Scale(scheme="blues"), legend=None),
                tooltip=["Fonction", "Règle", "Exigences"])
            text = base.mark_text(fontSize=11).encode(
                text="Exigences:Q",
                color=alt.condition(alt.datum.Exigences >= max(2, heat["Exigences"].max() * 0.6),
                                    alt.value("white"), alt.value("#191919")))
            st.altair_chart((cells + text).properties(height=max(180, 28 * heat["Règle"].nunique())), width="stretch")

    st.markdown("##### ⚠️ Points d'attention")
    points = ui.attention_points(analysis)
    if not points:
        st.success("Rien de bloquant : pas de conflit, de lien cassé ni d'exigence ASIL C/D à corriger.")
    cols = st.columns(2)
    for i, p in enumerate(points[:12]):
        ids = " ".join(f"<span class='rp-req'>{x}</span>" for x in p["ids"])
        cols[i % 2].markdown(f"<div class='rp-card'>{ui.chip(p['kind'], 'rp-warn')} {ids}<br>"
                             f"<span class='rp-muted'>{p['text']}</span></div>", unsafe_allow_html=True)
    if len(points) > 12:
        st.caption(f"… et {len(points) - 12} autres : voir l'onglet Exigences.")


# --- 2. exigences ---------------------------------------------------------------------------

def show_review(req: Requirement, review, findings, key_prefix: str) -> None:
    """Détail d'une exigence : texte annoté, défauts, avant / après, questions, tests."""
    st.markdown(ui.highlight(req.text, findings), unsafe_allow_html=True)
    st.caption(f"Structure EARS : {review.ears_pattern}")
    real = [f for f in findings if f.severity != Severity.INFO]
    if not real:
        st.success("Aucun défaut détecté.")
    for f in real:
        cat, label, why = ui.RULES.get(f.rule, ("Qualité", f.rule, ""))
        src = " · proposé par le LLM" if f.source == "llm" else ""
        st.markdown(f"<div class='rp-card'>{ui.rule_chip(f.rule)}"
                    f"<span class='rp-muted'>{cat} · {why}{src}</span><br>{f.message}</div>", unsafe_allow_html=True)
        for other in f.related:
            if f.rule in ("CONFLICT", "DUPLICATE") and other in by_id:
                st.markdown(f"<span class='rp-muted'>↳ {other} :</span> {by_id[other].text}", unsafe_allow_html=True)

    st.markdown("###### Avant / après")
    a, b = st.columns(2)
    a.markdown("<span class='rp-muted'>Exigence d'origine</span>", unsafe_allow_html=True)
    a.markdown(ui.highlight(req.text, findings), unsafe_allow_html=True)
    b.markdown("<span class='rp-muted'>Reformulation proposée (EARS)</span>", unsafe_allow_html=True)
    if review.rewrite:
        b.markdown(ui.highlight_tbd(review.rewrite), unsafe_allow_html=True)
        if "[TBD" in review.rewrite:
            b.caption("Les zones encadrées sont des informations que seul l'ingénieur système peut fournir.")
    elif not real:
        b.markdown(ui.highlight_tbd(req.text), unsafe_allow_html=True)
        b.caption("Exigence conforme : gardée telle quelle.")
    elif review.mode == "offline":
        b.info("La reformulation est proposée en mode **Règles + LLM**.")
    else:
        b.warning("Aucune reformulation sûre : à réécrire par l'ingénieur.")
    for n in review.critic_notes:
        st.caption(f"🛡️ Critique : {n}")

    q, t = st.columns(2)
    with q:
        st.markdown("###### ❓ Questions à l'ingénieur système")
        for x in review.missing_information or ["Aucune."]:
            st.markdown(f"- {x}")
    with t:
        st.markdown("###### 🧪 Cas de test proposés")
        for x in review.test_cases or ["Aucun : corriger d'abord l'exigence."]:
            st.markdown(f"- {ui.highlight_tbd(x, inline=True)}", unsafe_allow_html=True)


with tab_reqs:
    st.caption(f"{len(filtered)} exigence(s) sur {len(req_df)} · cliquez sur une ligne pour voir le détail.")
    shown = filtered.drop(columns=["rules"])
    event = st.dataframe(
        shown, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(shown)),
        on_select="rerun", selection_mode="single-row", key="req_table",
        column_config={
            "Statut": st.column_config.TextColumn(width=125),
            "ID": st.column_config.TextColumn(width=115),
            "Niveau": st.column_config.TextColumn(width=60),
            "Fonction": st.column_config.TextColumn(width=75),
            "ASIL": st.column_config.TextColumn(width=50),
            "Défauts": st.column_config.TextColumn(width=180),
            "Erreurs": st.column_config.NumberColumn(width=65),
            "Texte": st.column_config.TextColumn(width=900),
        })
    rows = event.selection.rows if event and event.selection else []
    if len(shown):
        default = shown[shown["Statut"] != "✅ Conforme"]
        rid = shown.iloc[rows[0]]["ID"] if rows else (default.iloc[0]["ID"] if len(default) else shown.iloc[0]["ID"])
        req = by_id[rid]
        st.divider()
        st.markdown(f"#### {rid} &nbsp;{ui.chip(f'ASIL {req.asil}')}{ui.chip(req.level)}"
                    f"{ui.chip(req.feature or 'sans fonction')}"
                    + (f"<span class='rp-muted'>parents : {', '.join(req.parents)}</span>" if req.parents else ""),
                    unsafe_allow_html=True)
        show_review(req, reviews[rid], analysis.findings_for(rid), "req")
    else:
        st.info("Aucune exigence ne correspond aux filtres.")


# --- 3. traçabilité -------------------------------------------------------------------------

with tab_trace:
    sizes = pd.Series([r.feature for r in project.requirements if r.feature]).value_counts()
    feats = list(sizes.index)  # la fonction la plus fournie d'abord
    c1, c2 = st.columns([1, 3])
    feat = c1.selectbox("Fonction", feats or ["(toutes)"], key="trace_feat")
    feat = None if feat == "(toutes)" else feat
    cov = summary["coverage"]
    tested = ui.chip(f"{cov['tested']}/{cov['requirements']} exigences testées")
    attached = ui.chip(f"{cov['sw_with_parent']}/{cov['sw_total']} exigences logicielles rattachées")
    c2.markdown(f"{tested}{attached}<br><span class='rp-muted'>Bordure : rouge = à corriger, orange = à vérifier, "
                "vert = conforme. Pointillés rouges : parent introuvable. Ellipses : cas de test.</span>",
                unsafe_allow_html=True)
    st.graphviz_chart(ui.trace_dot(analysis, feat), width="content")
    with st.expander("Matrice de traçabilité"):
        st.dataframe(ui.matrix_frame(analysis, feat), hide_index=True, width="stretch")
    trace_issues = [f for f in analysis.traceability if not feat or by_id[f.requirement_id].feature == feat]
    if trace_issues:
        with st.expander(f"Constats de traçabilité ({len(trace_issues)})"):
            for f in trace_issues:
                st.markdown(f"{ui.rule_chip(f.rule)} <span class='rp-req'>{f.requirement_id}</span> {f.message}",
                            unsafe_allow_html=True)


# --- 4. anomalies : l'outil propose, l'ingénieur décide -------------------------------------

with tab_issues:
    if not analysis.triage:
        st.info("Ce projet ne contient pas d'anomalies. Ajoutez un export Jira (CSV) dans la barre latérale.")
    else:
        done, total, pending_safety = ui.triage_progress(analysis.triage, decisions)
        st.progress(done / total, text=f"{done} / {total} anomalies décidées"
                    + (f" · 🛡️ {pending_safety} anomalie(s) de sécurité en attente" if pending_safety else ""))
        c1, c2, c3 = st.columns(3)
        only_safety = c1.toggle("Sécurité seulement")
        only_pending = c2.toggle("Sans décision seulement")
        c3.caption("Une anomalie de sécurité exige toujours une décision humaine.")
        first_open = next((t.issue_id for t in analysis.triage
                           if t.safety_relevant and decisions[t.issue_id]["decision"] == "À décider"), None)
        for t, issue in zip(analysis.triage, project.issues, strict=True):
            d = decisions[t.issue_id]
            if (only_safety and not t.safety_relevant) or (only_pending and d["decision"] != "À décider"):
                continue
            icon = {"Valider": "✅", "Corriger": "✏️", "Rejeter": "🚫"}.get(d["decision"], "🛡️" if t.safety_relevant else "•")
            label = f"{icon} {t.issue_id} – {issue.title}" + ("  · SÉCURITÉ" if t.safety_relevant else "")
            with st.expander(label, expanded=t.issue_id == first_open):
                badges = ""
                if t.safety_relevant:
                    badges += ui.chip("🛡️ Sécurité – revue obligatoire", "rp-safety")
                if t.duplicate_of:
                    badges += ui.chip(f"Doublon probable de {t.duplicate_of}", "rp-warn")
                if any("incertain" in r for r in t.reasons):
                    badges += ui.chip("Lien incertain", "rp-warn")
                st.markdown(badges + f"<br>{issue.description}", unsafe_allow_html=True)
                left, right = st.columns([1.3, 1])
                with left:
                    st.markdown("**Exigences proposées**")
                    for rid in t.linked_requirements:
                        st.markdown(f"<span class='rp-req'>{rid}</span> · ASIL {by_id[rid].asil}<br>"
                                    f"<span class='rp-muted'>{by_id[rid].text}</span>", unsafe_allow_html=True)
                    top = max((s for _, s in t.candidates), default=1) or 1
                    st.markdown("<span class='rp-muted'>Autres candidates (score de recherche)</span>",
                                unsafe_allow_html=True)
                    st.dataframe(pd.DataFrame([{"Exigence": c, "Pertinence": s / top}
                                               for c, s in t.candidates if c not in t.linked_requirements]),
                                 hide_index=True, width="stretch",
                                 column_config={"Pertinence": st.column_config.ProgressColumn(
                                     "Pertinence (vs. 1re)", format="%.2f", min_value=0, max_value=1)})
                    st.caption("Pourquoi : " + " · ".join(t.reasons))
                with right:
                    st.markdown("**Décision de l'ingénieur**")
                    choice = st.radio("Décision", ui.DECISIONS, index=ui.DECISIONS.index(d["decision"]),
                                      horizontal=True, key=f"dec_{t.issue_id}", label_visibility="collapsed")
                    links = d["links"]
                    if choice == "Corriger":
                        links = st.multiselect("Exigences retenues", list(by_id), default=d["links"],
                                               key=f"links_{t.issue_id}")
                    comment = st.text_input("Commentaire", d["comment"], key=f"com_{t.issue_id}",
                                            placeholder="ex. confirmé sur banc HIL")
                    decisions[t.issue_id] = {"decision": choice, "links": links, "comment": comment}
        st.download_button("⬇️ Exporter les décisions (CSV)", ui.decisions_frame(analysis, decisions)
                           .to_csv(index=False, sep=";").encode("utf-8-sig"), "reqpilot_decisions.csv", "text/csv")


# --- 5. tester une exigence -----------------------------------------------------------------

with tab_one:
    st.caption("Collez une exigence en anglais : ReqPilot la relit comme le ferait un ingénieur qualité.")
    examples = {
        "Exemple vague et conditionnel": "The AEB system shall warn the driver quickly before an emergency braking, if possible.",
        "Exemple sans critère mesurable": "The LKA system shall keep the vehicle in the lane.",
        "Exemple composé": "The ADAS ECU shall log and transmit sensor faults to the gateway.",
        "Exemple unité manquante": "The AEB system should detect stationary vehicles at a distance of 80.",
        "Exemple conforme": "When a pedestrian is detected below 15 m, "
                            "the AEB system shall trigger emergency braking within 200 ms.",
    }
    pick = st.selectbox("Partir d'un exemple", list(examples))
    text = st.text_area("Exigence", examples[pick], height=90)
    c1, c2, c3 = st.columns([1, 1, 1])
    feature = c1.text_input("Fonction", "AEB")
    asil = c2.selectbox("ASIL", ["QM", "A", "B", "C", "D"], index=2)
    one_llm = c3.toggle("Utiliser le LLM", value=bool(llm), disabled=not llm)
    if st.button("Analyser l'exigence", type="primary"):
        req = Requirement(id="REQ", text=text.strip(), feature=feature, asil=asil)
        with st.spinner("Relecture…"):
            st.session_state["one"] = (req, review_requirement(req, llm if one_llm else None))
    if "one" in st.session_state:
        req, review = st.session_state["one"]
        show_review(req, review, review.findings, "one")


# --- 6. exports -----------------------------------------------------------------------------

with tab_export:
    st.markdown("Les résultats repartent dans les outils de l'équipe : l'ingénieur garde la main sur la décision.")
    e1, e2 = st.columns(2)
    with e1:
        st.markdown("<div class='rp-card'><b>Rapport HTML</b><br><span class='rp-muted'>Une page autonome à partager "
                    "(synthèse, exigences, traçabilité, anomalies).</span></div>", unsafe_allow_html=True)
        st.download_button("⬇️ reqpilot_report.html", render(analysis), "reqpilot_report.html", "text/html",
                           width="stretch")
        st.markdown("<div class='rp-card'><b>ReqIF annoté</b><br><span class='rp-muted'>À réimporter dans DOORS ou "
                    "Polarion : les défauts sont dans l'attribut ReqPilot.Findings.</span></div>", unsafe_allow_html=True)
        st.download_button("⬇️ reqpilot.reqif", ui.reqif_bytes(analysis), "reqpilot.reqif", "application/xml",
                           width="stretch")
    with e2:
        st.markdown("<div class='rp-card'><b>Défauts (CSV)</b><br><span class='rp-muted'>Une ligne par défaut, "
                    "s'ouvre dans Excel.</span></div>", unsafe_allow_html=True)
        st.download_button("⬇️ reqpilot_defauts.csv", ui.findings_csv(analysis).encode("utf-8"),
                           "reqpilot_defauts.csv", "text/csv", width="stretch")
        st.markdown("<div class='rp-card'><b>Analyse complète (JSON)</b><br><span class='rp-muted'>Pour une "
                    "intégration (API, scripts).</span></div>", unsafe_allow_html=True)
        st.download_button("⬇️ reqpilot_analyse.json", json.dumps(analysis.to_json(), ensure_ascii=False, indent=1),
                           "reqpilot_analyse.json", "application/json", width="stretch")
