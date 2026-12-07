from reqpilot.agents import critique, review_requirement
from reqpilot.models import LLMReview, Project, Requirement
from reqpilot.pipeline import analyze


def test_offline_review_gives_questions_and_tests():
    r = review_requirement(Requirement(id="R", text="The AEB system shall warn the driver quickly."))
    assert r.mode == "offline" and any("quickly" in q for q in r.missing_information)
    clean = review_requirement(Requirement(id="C", text="When the brake pedal is pressed, the ACC system shall deactivate within 100 ms."))
    assert clean.test_cases and clean.test_cases[0].startswith("Stimulus: When the brake pedal is pressed")


def test_critic_rejects_invented_or_lost_values():
    req = Requirement(id="R", text="The AEB system shall warn the driver quickly before braking.")
    assert any("inventées" in p for p in critique(req, LLMReview(rewrite="When braking is requested, the AEB system shall warn the driver 0.8 s before braking."), False))
    assert critique(req, LLMReview(rewrite="When braking is requested, the AEB system shall warn the driver [TBD: time] before braking."), False) == []
    req2 = Requirement(id="R2", text="The ACC system shall stop at 3 m, if possible.")
    assert any("perdues" in p for p in critique(req2, LLMReview(rewrite="The ACC system shall stop at [TBD: distance]."), False))
    assert any("shall" in p for p in critique(req2, LLMReview(rewrite="The ACC system shall stop at 3 m and shall warn."), False))


def test_critic_loop_retries_then_accepts(fake_llm):
    bad = {"defects": [{"type": "VAGUE", "evidence": "quickly", "explanation": "not measurable"}],
           "rewrite": "The AEB system shall warn the driver 1 s before braking.", "test_cases": ["t"]}
    good = {**bad, "rewrite": "The AEB system shall warn the driver [TBD: warning time] before braking.",
            "missing_information": ["warning time"]}
    llm = fake_llm({"LLMReview": [bad, good]})
    r = review_requirement(Requirement(id="R", text="The AEB system shall warn the driver quickly before braking."), llm)
    assert llm.calls == 2 and "previous rewrite was rejected" in llm.prompts[1]
    assert r.rewrite.endswith("before braking.") and "[TBD" in r.rewrite and not r.critic_notes


def test_llm_defect_without_real_evidence_is_dropped(fake_llm):
    answer = {"defects": [{"type": "VAGUE", "evidence": "safe distance", "explanation": "x"},
                          {"type": "PRONOUN", "evidence": "they", "explanation": "invented"}],
              "rewrite": "The ACC system shall select the preceding vehicle as target within [TBD: distance] m."}
    # verbe hors de la liste « comportement continu » : seules les règles du LLM peuvent signaler VAGUE ici
    r = review_requirement(Requirement(id="R", text="The ACC system shall select the preceding vehicle at a safe distance."),
                           fake_llm({"LLMReview": [answer]}))
    rules = {f.rule: f.source for f in r.findings}
    assert rules.get("VAGUE") == "llm" and "PRONOUN" not in rules


def test_llm_pipeline_confirms_or_rejects_conflicts(fake_llm, dev_project):
    small = Project(requirements=[dev_project.requirement(i) for i in ("SYS-AEB-002", "SYS-AEB-006", "SYS-ACC-001", "SYS-ACC-007")])

    def conflict(user):
        from reqpilot.models import LLMConflictCheck
        return LLMConflictCheck(conflict="SYS-AEB-006" in user, explanation="checked")
    llm = fake_llm({"LLMReview": [{"rewrite": ""}], "LLMConflictCheck": [conflict]})
    a = analyze(small, llm=llm)
    pairs = {tuple(sorted((f.requirement_id, f.related[0]))) for f in a.consistency if f.rule == "CONFLICT"}
    assert pairs == {("SYS-AEB-002", "SYS-AEB-006")}
    assert any("écarté" in n for n in a.notes)


def test_llm_links_are_limited_to_candidates(fake_llm, dev_project):
    llm = fake_llm({"LLMReview": [{"rewrite": ""}], "LLMConflictCheck": [{"conflict": True, "explanation": "x"}],
                    "LLMIssueLink": [{"linked_requirements": ["SYS-AEB-001", "NOT-A-REQ"], "rationale": "r"}]})
    a = analyze(dev_project, llm=llm)
    for t in a.triage:
        assert "NOT-A-REQ" not in t.linked_requirements
        assert set(t.linked_requirements) <= {c for c, _ in t.candidates}


def test_pass_criteria_cannot_invent_values():
    from reqpilot.agents import guard_test_case

    req = Requirement(id="R", text="When a pedestrian is detected below 15 m, the AEB system shall brake within 200 ms.")
    t = guard_test_case(req, "Stimulus: pedestrian at 14 m, speed 50 km/h. Expected result: braking within 200 ms and 6 m/s² deceleration.")
    assert "14 m" in t and "50 km/h" in t  # entrées de test : libres
    assert "200 ms" in t and "6 m/s²" not in t and "[TBD: value]" in t  # critère : seulement les valeurs de l'exigence


def test_clean_requirement_is_not_rewritten(fake_llm):
    text = "When a pedestrian is detected below 15 m, the AEB system shall trigger emergency braking within 200 ms."
    answer = {"defects": [], "rewrite": text.replace("below", "within"), "test_cases": []}
    llm = fake_llm({"LLMReview": [answer]})
    r = review_requirement(Requirement(id="R", text=text), llm)
    assert r.rewrite == "" and not r.critic_notes and llm.calls == 1


def test_missing_unit_placeholder_is_accepted():
    from reqpilot.agents import critique
    from reqpilot.models import LLMReview

    req = Requirement(id="R", text="The AEB system should detect stationary vehicles at a distance of 80.")
    ok = LLMReview(rewrite="The AEB system shall detect stationary vehicles at a distance of 80 [TBD: unit].")
    assert critique(req, ok, compound=False) == []
