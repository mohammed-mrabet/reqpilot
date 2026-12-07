"""Agents LangGraph : revue d'une exigence et tri d'une anomalie.

Revue d'une exigence (boucle critique) :

    règles ──► revue LLM ──► critique ──► (rejet, 2 essais max) ──► revue LLM
                                 │
                                 └──► finalisation

La critique est déterministe : la reformulation doit contenir un seul « shall », passer toutes les
règles de qualité, garder toutes les valeurs d'origine et n'en inventer aucune (une valeur
manquante doit apparaître sous la forme « [TBD: …] »). Les défauts proposés par le LLM sont
gardés seulement si leurs mots-preuves figurent vraiment dans l'exigence.

Sans LLM, le même graphe s'exécute en mode hors ligne : règles seules, questions à poser et
squelettes de cas de test déduits de la structure EARS.
"""

from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, StateGraph

from . import prompts
from .llm import StructuredLLM
from .models import (
    ASIL_ORDER,
    Finding,
    Issue,
    IssueTriage,
    LLMConflictCheck,
    LLMIssueLink,
    LLMReview,
    Requirement,
    RequirementReview,
    Severity,
)
from .rules import _QTY, DEFECT_RULES, check_requirement, ears_pattern, quantities

MAX_ATTEMPTS = 2
_TBD = re.compile(r"\[TBD[^\]]*\]", re.I)
_VALUE_TBD = re.compile(r"\d+(?:[.,]\d+)?\s*\[TBD[^\]]*\]", re.I)  # « 80 [TBD: unit] » : unité demandée
_EXPECTED = re.compile(r"expected result|pass criterion|pass if|\bpass\b", re.I)


def guard_test_case(req: Requirement, test: str) -> str:
    """Un critère de réussite ne peut citer que des valeurs de l'exigence. Les valeurs du stimulus
    (entrées de test : « un piéton à 14 m ») sont libres ; dans le résultat attendu, toute valeur
    absente de l'exigence est remplacée par [TBD: value] : la tolérance n'est pas au LLM de la fixer."""
    m = _EXPECTED.search(test)
    if not m:
        return test
    allowed = set(quantities(req.text))
    head, tail = test[: m.start()], test[m.start():]

    def repl(q: re.Match) -> str:
        return q.group(0) if set(quantities(q.group(0))) <= allowed else "[TBD: value]"

    return head + _QTY.sub(repl, tail)


# --- revue d'exigence ----------------------------------------------------------------------

class ReviewState(TypedDict, total=False):
    req: Requirement
    rule_findings: list[Finding]
    llm_review: LLMReview | None
    critic: list[str]
    attempts: int


def critique(req: Requirement, review: LLMReview, compound: bool) -> list[str]:
    """Raisons de rejeter une reformulation (liste vide = acceptée)."""
    text = review.rewrite.strip()
    if not text:
        return ["reformulation vide"]
    problems = []
    if len(re.findall(r"\bshall\b", text, re.I)) != 1:
        problems.append("la reformulation doit contenir exactement un « shall »")
    neutral = _TBD.sub("TBDVALUE", _VALUE_TBD.sub("TBDVALUE", text))
    remaining = {f.rule for f in check_requirement(Requirement(id="x", text=neutral)) if f.rule in DEFECT_RULES}
    if remaining:
        problems.append(f"la reformulation garde des défauts : {', '.join(sorted(remaining))}")
    orig = {(v, u) for v, u in quantities(req.text)}
    new = {(v, u) for v, u in quantities(neutral)}
    if invented := new - orig:
        problems.append("valeurs inventées : " + ", ".join(f"{v:g} {u}" for v, u in sorted(invented)))
    if (lost := orig - new) and not compound:
        problems.append("valeurs d'origine perdues : " + ", ".join(f"{v:g} {u}" for v, u in sorted(lost)))
    return problems


def _evidence_ok(req: Requirement, evidence: str) -> bool:
    ev = evidence.strip().strip("\"'«» ").lower()
    return bool(ev) and ev in req.text.lower()


def offline_suggestions(req: Requirement, findings: list[Finding]) -> tuple[list[str], list[str]]:
    """Questions à poser et squelettes de cas de test, sans LLM."""
    questions = []
    for f in findings:
        if f.rule == "VAGUE":
            questions.append(f"Quelle valeur mesurable remplace « {f.evidence} » ?")
        elif f.rule == "MISSING_UNIT":
            questions.append(f"Quelle est l'unité de la valeur {f.evidence} ?")
        elif f.rule == "ESCAPE":
            questions.append(f"Dans quels cas précis « {f.evidence} » s'applique-t-il ?")
        elif f.rule == "OPEN_ENDED":
            questions.append("Quelle est la liste exhaustive des cas couverts ?")
        elif f.rule == "COMPOUND":
            questions.append("Comment découper cette exigence en exigences unitaires ?")
        elif f.rule == "PRONOUN":
            questions.append("Quel composant est désigné par le sujet de la phrase ?")
    tests = []
    if not any(f.rule in DEFECT_RULES for f in findings):  # une exigence défectueuse se corrige avant de se tester
        parts = re.split(r",?\s*\bthen\b\s*|,\s*(?=the\b)", req.text, maxsplit=1, flags=re.I)
        if len(parts) == 2 and re.match(r"\s*(when|while|if|where)\b", parts[0], re.I):
            tests.append(f"Stimulus: {parts[0].strip()}. Pass criterion: {parts[1].strip().rstrip('.')}.")
        else:
            tests.append(f"Verify by test: {req.text}")
    return questions, tests


def build_review_graph(llm: StructuredLLM | None):
    def rules_node(state: ReviewState) -> ReviewState:
        return {"rule_findings": check_requirement(state["req"]), "attempts": 0, "critic": []}

    def llm_node(state: ReviewState) -> ReviewState:
        req = state["req"]
        rf = [f"{f.rule} ('{f.evidence}')" for f in state["rule_findings"] if f.rule in DEFECT_RULES]
        critic = prompts.CRITIC_RETRY.format(reasons="\n".join(f"- {c}" for c in state["critic"])) if state["critic"] else ""
        review = llm.ask(LLMReview, prompts.REVIEW_SYSTEM, prompts.REVIEW_USER.format(
            id=req.id, feature=req.feature, asil=req.asil, text=req.text, rule_findings=rf or "none", critic=critic))
        return {"llm_review": review, "attempts": state["attempts"] + 1}

    def critic_node(state: ReviewState) -> ReviewState:
        compound = any(f.rule == "COMPOUND" for f in state["rule_findings"]) or any(
            d.type == "COMPOUND" for d in state["llm_review"].defects)
        req = state["req"]
        if not any(f.rule in DEFECT_RULES for f in state["rule_findings"]) and not any(
                _evidence_ok(req, d.evidence) for d in state["llm_review"].defects):
            return {"critic": []}  # rien à corriger : pas de reformulation à contrôler, pas de 2e appel
        return {"critic": critique(req, state["llm_review"], compound)}

    def route(state: ReviewState) -> str:
        return "llm" if state["critic"] and state["attempts"] < MAX_ATTEMPTS else END

    g = StateGraph(ReviewState)
    g.add_node("rules", rules_node)
    g.set_entry_point("rules")
    if llm is None:
        g.add_edge("rules", END)
    else:
        g.add_node("llm", llm_node)
        g.add_node("critic", critic_node)
        g.add_edge("rules", "llm")
        g.add_edge("llm", "critic")
        g.add_conditional_edges("critic", route, {"llm": "llm", END: END})
    return g.compile()


def review_requirement(req: Requirement, llm: StructuredLLM | None = None, graph=None) -> RequirementReview:
    graph = graph or build_review_graph(llm)
    state = graph.invoke({"req": req})
    findings = list(state["rule_findings"])
    if llm is None or state.get("llm_review") is None:
        questions, tests = offline_suggestions(req, findings)
        return RequirementReview(requirement_id=req.id, ears_pattern=ears_pattern(req.text), findings=findings,
                                 missing_information=questions, test_cases=tests, mode="offline")
    review: LLMReview = state["llm_review"]
    known = {f.rule for f in findings}
    for d in review.defects:
        if d.type not in known and _evidence_ok(req, d.evidence):
            findings.append(Finding(requirement_id=req.id, rule=d.type, severity=Severity.ERROR, message=d.explanation,
                                    evidence=d.evidence, source="llm"))
            known.add(d.type)
    notes = state.get("critic") or []
    if not any(f.rule in DEFECT_RULES for f in findings):
        notes = []  # exigence sans défaut : on ne la réécrit pas (une reformulation peut en changer le sens)
        rewrite = ""
    else:
        rewrite = review.rewrite if not notes else ""
    return RequirementReview(
        requirement_id=req.id, ears_pattern=ears_pattern(req.text), findings=findings,
        rewrite=rewrite, missing_information=review.missing_information,
        test_cases=[guard_test_case(req, t) for t in review.test_cases[:3]],
        critic_notes=[f"reformulation rejetée après {state['attempts']} essais : {n}" for n in notes],
        mode="llm")


# --- conflits ------------------------------------------------------------------------------

def confirm_conflict(a: Requirement, b: Requirement, llm: StructuredLLM) -> LLMConflictCheck:
    return llm.ask(LLMConflictCheck, prompts.CONFLICT_SYSTEM,
                   prompts.CONFLICT_USER.format(a_id=a.id, a_text=a.text, b_id=b.id, b_text=b.text))


# --- tri d'une anomalie --------------------------------------------------------------------

def llm_link(issue: Issue, candidates: list[tuple[str, float]], reqs: dict[str, Requirement],
             llm: StructuredLLM) -> tuple[list[str], str]:
    listing = "\n".join(f"- {rid} [{reqs[rid].feature}, ASIL {reqs[rid].asil}]: {reqs[rid].text}" for rid, _ in candidates)
    ans = llm.ask(LLMIssueLink, prompts.LINK_SYSTEM, prompts.LINK_USER.format(
        id=issue.id, title=issue.title, description=issue.description, candidates=listing))
    valid = [r for r in ans.linked_requirements if r in {c for c, _ in candidates}][:2]
    return valid, ans.rationale


def refine_triage_with_llm(triage: list[IssueTriage], issues: list[Issue], reqs: list[Requirement],
                           llm: StructuredLLM, asil: dict[str, str]) -> list[IssueTriage]:
    """Le LLM choisit les exigences parmi les 5 candidats de la recherche ; la sécurité reste
    décidée par des règles (mots-clés et ASIL), jamais par le seul LLM."""
    by_req = {r.id: r for r in reqs}
    by_issue = {i.id: i for i in issues}
    out = []
    for t in triage:
        issue = by_issue[t.issue_id]
        cands = t.candidates
        linked, why = llm_link(issue, cands, by_req, llm) if cands else ([], "")
        linked = linked or t.linked_requirements
        high = [r for r in linked if ASIL_ORDER[asil[r]] >= ASIL_ORDER["C"]]
        safety = t.safety_relevant or bool(high)
        reasons = [r for r in t.reasons if not r.startswith("exigence ASIL")]
        if high:
            reasons.append(f"exigence ASIL C/D concernée : {', '.join(high)}")
        if why:
            reasons.append(f"LLM : {why}")
        out.append(t.model_copy(update={"linked_requirements": linked, "safety_relevant": safety,
                                        "human_review_required": t.human_review_required or safety,
                                        "reasons": reasons, "mode": "llm"}))
    return out
