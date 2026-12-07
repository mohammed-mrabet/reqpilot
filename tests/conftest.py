import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from reqpilot.models import Project  # noqa: E402


@pytest.fixture(scope="session")
def dev_project():
    return Project(**json.loads((ROOT / "data" / "novadrive_dev.json").read_text(encoding="utf-8")))


@pytest.fixture(scope="session")
def dev_gold():
    return json.loads((ROOT / "data" / "annotations_dev.json").read_text(encoding="utf-8"))


class FakeLLM:
    """LLM simulé : renvoie des réponses écrites à l'avance, dans l'ordre, par type de schéma."""

    def __init__(self, answers: dict):
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls = 0
        self.prompts = []

    def ask(self, schema, system, user):
        self.calls += 1
        self.prompts.append(user)
        queue = self.answers[schema.__name__]
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        return item(user) if callable(item) else schema.model_validate(item)


@pytest.fixture
def fake_llm():
    return FakeLLM
