from reqpilot.consistency import check_consistency, pairs_from_findings
from reqpilot.models import Project, Requirement, TestCase
from reqpilot.reqif import read_reqif, write_reqif
from reqpilot.traceability import check_traceability, coverage
from reqpilot.triage import effective_asil, triage_offline


def test_conflicts_and_duplicates_on_dev(dev_project, dev_gold):
    f = check_consistency(dev_project.requirements)
    assert pairs_from_findings(f, "CONFLICT") == {tuple(p) for p in dev_gold["conflicts"]}
    assert pairs_from_findings(f, "DUPLICATE") == {tuple(p) for p in dev_gold["duplicates"]}


def test_no_conflict_between_different_levels():
    reqs = [Requirement(id="A", level="SYS", feature="AEB", text="The AEB system shall brake within 200 ms."),
            Requirement(id="B", level="SW", feature="AEB", text="The AEB system shall brake within 500 ms.")]
    assert check_consistency(reqs) == []


def test_traceability_rules():
    p = Project(requirements=[
        Requirement(id="S1", level="SYS", asil="D", text="The AEB system shall brake within 200 ms."),
        Requirement(id="W1", level="SW", asil="B", parents=["S1"], text="The module shall respond within 20 ms."),
        Requirement(id="W2", level="SW", parents=[], text="The module shall log events."),
        Requirement(id="W3", level="SW", parents=["S9"], text="The driver shall publish at 20 Hz."),
    ], tests=[TestCase(id="T1", verifies=["S1", "W1"])])
    got = {(f.requirement_id, f.rule) for f in check_traceability(p)}
    assert ("W1", "ASIL_DOWNGRADE") in got
    assert ("W2", "ORPHAN") in got and ("W2", "UNTESTED") in got
    assert ("W3", "BROKEN_LINK") in got
    assert ("S1", "UNTESTED") not in got
    assert coverage(p)["tested"] == 2
    assert effective_asil(p)["W1"] == "D"  # hérite du parent tant que la décomposition n'est pas justifiée


def test_triage_never_misses_safety_on_dev(dev_project, dev_gold):
    for t in triage_offline(dev_project):
        if dev_gold["issues"][t.issue_id]["safety_relevant"]:
            assert t.safety_relevant and t.human_review_required, t.issue_id


def test_triage_finds_dev_duplicates(dev_project, dev_gold):
    pred = {(t.issue_id, t.duplicate_of) for t in triage_offline(dev_project) if t.duplicate_of}
    gold = {(k, v["duplicate_of"]) for k, v in dev_gold["issues"].items() if v["duplicate_of"]}
    assert gold <= pred


def test_reqif_roundtrip(tmp_path, dev_project):
    path = write_reqif(dev_project, tmp_path / "p.reqif", {"SYS-AEB-003": ["VAGUE"]})
    back = read_reqif(path)
    assert len(back.requirements) == len(dev_project.requirements)
    for a, b in zip(dev_project.requirements, back.requirements, strict=True):
        known = [p for p in a.parents if dev_project.requirement(p)]
        assert (a.id, a.text, a.level, a.feature, a.asil, known) == (b.id, b.text, b.level, b.feature, b.asil, b.parents)
    assert "ReqPilot.Findings" in path.read_text(encoding="utf-8")
