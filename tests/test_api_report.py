from fastapi.testclient import TestClient

from reqpilot.api import app
from reqpilot.cli import main
from reqpilot.evaluate import evaluate_split, to_markdown
from reqpilot.pipeline import analyze
from reqpilot.report import render

client = TestClient(app)


def test_api_review_and_analyze(dev_project, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = client.post("/review", json={"text": "The LKA system shall react quickly."})
    assert r.status_code == 200 and r.json()["findings"][0]["rule"] == "VAGUE"
    r = client.post("/analyze?mode=offline", json=dev_project.model_dump())
    assert r.status_code == 200 and r.json()["summary"]["requirements"] == len(dev_project.requirements)


def test_report_is_self_contained(dev_project):
    page = render(analyze(dev_project, mode="offline"), "# Évaluation\n| a | b |\n|---|---|\n| 1 | 2 |")
    assert page.startswith("<!doctype html>") and "SYS-AEB-001" in page and "<script src" not in page


def test_cli(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert main(["--mode", "offline", "check", "The ECU shall start in less than 300."]) == 0
    assert "MISSING_UNIT" in capsys.readouterr().out
    out = tmp_path / "p.reqif"
    assert main(["--mode", "offline", "export", "data/novadrive_dev.json", str(out)]) == 0 and out.is_file()


def test_evaluation_offline_numbers():
    from pathlib import Path

    res = [evaluate_split(s, "offline", Path("data")) for s in ("dev", "validation", "test")]
    dev, val, test = res
    assert dev["defects"]["micro"]["f1"] == 1.0  # les règles ont été écrites sur dev
    assert val["defects"]["micro"]["f1"] == 1.0  # et corrigées après analyse des erreurs de validation
    assert test["defects"]["micro"]["precision"] == 1.0  # pas de fausse alerte sur le jeu verrouillé
    assert dev["pairs"]["conflicts"]["recall"] == 1.0
    assert dev["triage"]["safety"]["recall"] == 1.0
    assert "Sécurité" in to_markdown(res)
