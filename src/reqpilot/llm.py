"""Accès au LLM (Groq) avec sorties structurées, et repli hors ligne.

Le LLM n'est jamais indispensable : sans clé GROQ_API_KEY, ReqPilot tourne en mode « offline »
(règles seules). C'est ce mode qu'utilisent les tests et l'intégration continue.

Variables d'environnement :
- GROQ_API_KEY     : clé gratuite sur https://console.groq.com/keys ;
- REQPILOT_MODEL   : modèle Groq (par défaut openai/gpt-oss-120b) ;
- REQPILOT_RPM     : requêtes par minute autorisées (par défaut 25, sous la limite gratuite).
"""

from __future__ import annotations

import os
import time
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "openai/gpt-oss-120b"


class LLMUnavailable(RuntimeError):
    pass


class StructuredLLM:
    """Appelle le modèle et renvoie un objet Pydantic validé (ou lève une erreur claire)."""

    def __init__(self, model: str | None = None, rpm: int | None = None):
        if not os.getenv("GROQ_API_KEY"):
            raise LLMUnavailable("GROQ_API_KEY absente : mode hors ligne.")
        from langchain_groq import ChatGroq

        self.model_name = model or os.getenv("REQPILOT_MODEL", DEFAULT_MODEL)
        self.chat = ChatGroq(model=self.model_name, temperature=0, max_retries=3)
        self.min_interval = 60.0 / float(rpm or os.getenv("REQPILOT_RPM", 25))
        self._last = 0.0
        self.calls = 0

    def ask(self, schema: type[T], system: str, user: str) -> T:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)  # limiteur de débit : rester sous le quota gratuit
        self._last = time.monotonic()
        self.calls += 1
        structured = self.chat.with_structured_output(schema)
        result = structured.invoke([("system", system), ("user", user)])
        if not isinstance(result, schema):  # certaines versions renvoient un dict
            result = schema.model_validate(result)
        return result


def load_dotenv(path: str = ".env") -> None:
    """Lit un fichier .env (KEY=VALUE) sans dépendance ; les variables déjà définies sont gardées."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if value.strip() and not os.getenv(key.strip()):
                    os.environ[key.strip()] = value.strip().strip('"').strip("'")


def get_llm(mode: str = "auto") -> StructuredLLM | None:
    """mode : 'offline' (jamais de LLM), 'llm' (obligatoire), 'auto' (LLM si une clé est présente)."""
    if mode == "offline":
        return None
    load_dotenv()
    try:
        return StructuredLLM()
    except LLMUnavailable:
        if mode == "llm":
            raise
        return None
