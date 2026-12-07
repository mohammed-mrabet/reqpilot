import pytest

from reqpilot.models import Requirement
from reqpilot.rules import DEFECT_RULES, check_requirement, ears_pattern, quantities, unitless_numbers


def rules(text):
    return {f.rule for f in check_requirement(Requirement(id="R", text=text)) if f.rule in DEFECT_RULES}


@pytest.mark.parametrize("text,expected", [
    ("The AEB system shall brake quickly.", {"VAGUE"}),
    ("The ACC system shall stop the vehicle at 3 m, if possible.", {"ESCAPE"}),
    ("The BSD system shall warn for cars, trucks, etc.", {"OPEN_ENDED"}),
    ("The AEB system should brake at 6 m/s².", {"WEAK_MODAL"}),
    ("It shall send the status every 100 ms.", {"PRONOUN"}),
    ("The ECU shall start in less than 300.", {"MISSING_UNIT"}),
    ("The HMI shall show A and shall show B.", {"COMPOUND"}),
    ("The ACC system shall limit the acceleration to 2 m/s² and the deceleration to 3.5 m/s².", {"COMPOUND"}),
])
def test_each_rule(text, expected):
    assert rules(text) == expected


@pytest.mark.parametrize("text", [
    "When a pedestrian is detected below 15 m and the speed is between 10 km/h and 60 km/h, the AEB system shall brake within 200 ms.",
    "While ACC is active, the ACC system shall keep the time gap between 1.0 s and 2.5 s.",
    "The ACC software shall reject activation below 30 km/h or above 160 km/h.",
    "The fusion module shall associate camera and radar objects within 30 ms.",
    "The BSD tracker shall discard targets with a confidence below 0.7.",
    "The blockage detector shall report a blockage when the power stays below -90 dBm for 5 s.",
    "While the vehicle speed is below 5 km/h, the AEB system shall not trigger emergency braking.",
])
def test_clean_requirements_have_no_defect(text):
    assert rules(text) == set()


def test_ranges_and_units():
    assert quantities("between 1.0 s and 2.5 s") == [(1.0, "s"), (2.5, "s")]
    assert quantities("between 30 and 160 km/h") == [(30.0, "km/h"), (160.0, "km/h")]
    assert quantities("at least 6 m/s² within 200 ms") == [(6.0, "m/s²"), (200.0, "ms")]
    assert unitless_numbers("a distance of 80.") == ["80"]
    assert unitless_numbers("SYS-AEB-001 at 50 km/h") == []


@pytest.mark.parametrize("text,pattern", [
    ("When X happens, the AEB system shall brake.", "événement"),
    ("While ACC is active, the ACC system shall keep the gap.", "état"),
    ("If the radar fails, then the AEB system shall warn.", "indésirable"),
    ("If the radar fails the AEB system shall warn.", "indésirable incomplet (sans « then »)"),
    ("Where a camera is fitted, the LKA system shall be available.", "option"),
    ("The ECU shall store a DTC when a fault occurs.", "ubiquitaire (condition en fin de phrase)"),
    ("The ECU shall start in 300 ms.", "ubiquitaire"),
])
def test_ears_patterns(text, pattern):
    assert ears_pattern(text) == pattern


def test_every_finding_quotes_its_evidence():
    r = Requirement(id="R", text="The AEB system shall warn the driver quickly, if possible.")
    for f in check_requirement(r):
        if f.rule in ("VAGUE", "ESCAPE"):
            assert f.evidence and f.evidence in r.text.lower()


def test_rules_match_dev_annotations(dev_project, dev_gold):
    for r in dev_project.requirements:
        assert {f.rule for f in check_requirement(r) if f.rule in DEFECT_RULES} == set(dev_gold["requirements"][r.id]), r.id
