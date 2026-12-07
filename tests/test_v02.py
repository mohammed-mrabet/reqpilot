"""Nouveautés v0.2 : conflits logiques, critères non mesurables, sécurité propagée, cache LLM, CSV."""

from reqpilot.consistency import logical_conflicts, speed_interval
from reqpilot.csv_io import read_issues_csv, read_project_csv
from reqpilot.llm import CacheMiss, ResponseCache, StructuredLLM
from reqpilot.models import Issue, LLMConflictCheck, Project, Requirement
from reqpilot.rules import check_requirement
from reqpilot.triage import triage_offline


def _req(rid, text, **kw):
    return Requirement(id=rid, text=text, feature=kw.get("feature", "AEB"), level=kw.get("level", "SYS"), asil=kw.get("asil", "QM"))


def _rules(text):
    return {f.rule for f in check_requirement(_req("R", text))}


def test_speed_interval():
    assert speed_interval("While the vehicle speed is below 5 km/h, the AEB system shall not brake.") == (float("-inf"), 5.0)
    assert speed_interval("When the speed is between 10 km/h and 60 km/h, the system shall brake.") == (10.0, 60.0)
    assert speed_interval("The system shall brake.") == (float("-inf"), float("inf"))


def test_logical_conflict_needs_a_common_situation():
    forbid = _req("A", "While the vehicle speed is below 5 km/h, the AEB system shall not trigger emergency braking.")
    overlap = _req("B", "When a pedestrian is detected below 10 m, the AEB system shall trigger emergency braking within 200 ms.")
    disjoint = _req("C", "When a pedestrian is detected and the vehicle speed is between 10 km/h and 60 km/h, "
                         "the AEB system shall trigger emergency braking within 200 ms.")
    found = {(n, p) for n, p, _ in logical_conflicts([forbid, overlap, disjoint])}
    assert found == {("A", "B")}


def test_logical_conflict_ignores_other_features_and_levels():
    a = _req("A", "The AEB system shall not trigger emergency braking.")
    b = _req("B", "The AEB system shall trigger emergency braking within 200 ms.", feature="ACC")
    c = _req("C", "The AEB system shall trigger emergency braking within 200 ms.", level="SW")
    assert logical_conflicts([a, b, c]) == []


def test_no_measurable_criterion():
    assert "VAGUE" in _rules("The LKA system shall keep the vehicle in the lane.")
    assert "VAGUE" in _rules("The warning icon shall be visible to the driver.")
    assert "VAGUE" not in _rules("The LKA system shall keep the lateral deviation below 0.3 m.")
    # « brake » dans la condition ne compte pas : seul le verbe principal est jugé
    assert "VAGUE" not in _rules("The state machine shall switch to STANDBY when the brake pedal signal is received.")


def test_two_actions_are_compound():
    assert "COMPOUND" in _rules("The ADAS ECU shall log and transmit sensor faults to the gateway.")
    assert "COMPOUND" not in _rules("The ADAS ECU shall transmit sensor faults to the gateway within 100 ms.")


def test_safety_propagates_to_issues_on_the_same_requirement():
    reqs = [_req("SYS-1", "When an obstacle is detected, the AEB system shall brake with 5 m/s² within 200 ms.", asil="A")]
    issues = [Issue(id="I-1", title="Collision: AEB did not brake", description="The car hit the obstacle."),
              Issue(id="I-2", title="AEB did not brake on obstacle", description="Deceleration missing.")]
    t = {x.issue_id: x for x in triage_offline(Project(requirements=reqs, issues=issues))}
    assert t["I-1"].safety_relevant and t["I-2"].safety_relevant
    assert any("I-1" in r for r in t["I-2"].reasons)


def test_cache_replays_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    cache = ResponseCache(tmp_path)
    key = ResponseCache.key("m", LLMConflictCheck, "sys", "user")
    cache.put(key, LLMConflictCheck, LLMConflictCheck(conflict=True, explanation="cached"), "m")
    llm = StructuredLLM(model="m", replay=True, cache=cache)
    assert llm.ask(LLMConflictCheck, "sys", "user").explanation == "cached"
    assert llm.calls == 0 and cache.hits == 1
    try:
        llm.ask(LLMConflictCheck, "sys", "other prompt")
        raise AssertionError("un prompt absent du cache doit lever CacheMiss")
    except CacheMiss:
        pass


def test_cache_key_changes_with_prompt_and_model():
    k = ResponseCache.key("m", LLMConflictCheck, "s", "u")
    assert k != ResponseCache.key("m2", LLMConflictCheck, "s", "u")
    assert k != ResponseCache.key("m", LLMConflictCheck, "s", "u2")


def test_csv_import_doors_and_jira(tmp_path):
    reqs = tmp_path / "doors.csv"
    reqs.write_text("﻿Object Identifier;Object Text;Object Type;ASIL;Derived From;Verified By\n"
                    "SYS-1;The system shall brake within 200 ms.;System;ASIL D;;TC-1\n"
                    ";Chapter heading;;;;\n"
                    "SW-1;The module shall send the request within 20 ms.;Software;D;SYS-1;TC-1, TC-2\n", encoding="utf-8")
    issues = tmp_path / "jira.csv"
    issues.write_text('Issue key,Summary,Description\nP-1,Late brake,"Braked after 400 ms, too late."\n', encoding="utf-8")
    p = read_project_csv(reqs, issues)
    assert [r.id for r in p.requirements] == ["SYS-1", "SW-1"]
    assert p.requirements[0].asil == "D" and p.requirements[1].level == "SW" and p.requirements[1].parents == ["SYS-1"]
    assert {t.id: t.verifies for t in p.tests} == {"TC-1": ["SYS-1", "SW-1"], "TC-2": ["SW-1"]}
    assert read_issues_csv(issues)[0].description == "Braked after 400 ms, too late."


def test_csv_missing_column_is_explained(tmp_path):
    f = tmp_path / "bad.csv"
    f.write_text("Name,Owner\nx,y\n", encoding="utf-8")
    try:
        read_project_csv(f)
        raise AssertionError("colonne manquante non signalée")
    except ValueError as e:
        assert "introuvable" in str(e)


def test_example_csv_files_load():
    from reqpilot.pipeline import load_project

    p = load_project("examples/doors_export.csv", "examples/jira_issues.csv")
    assert len(p.requirements) == 4 and len(p.issues) == 2


def test_locked_test_set_is_unchanged():
    """Le jeu de test a été écrit avant les améliorations de la v0.2 : toute modification doit se voir."""
    import hashlib
    from pathlib import Path

    for line in Path("data/test_set.sha1").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha1(Path(name).read_bytes()).hexdigest() == digest, f"{name} a changé"
