"""L'application Streamlit démarre sans erreur sur chaque projet de démonstration."""

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")


@pytest.mark.parametrize("source", [0, 1, 2, 3])
def test_app_runs_on_every_demo(source, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    at = st_testing.AppTest.from_file("../app.py", default_timeout=60).run()
    if source:
        at.selectbox[0].select_index(source).run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.tabs) == 6 and at.metric[0].value.isdigit()
