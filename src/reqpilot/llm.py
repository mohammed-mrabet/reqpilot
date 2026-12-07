"""Accès au LLM (Groq) avec sorties structurées, et repli hors ligne.

Le LLM n'est jamais indispensable : sans clé GROQ_API_KEY, ReqPilot tourne en mode « offline »
(règles seules). C'est ce mode qu'utilisent les tests et l'intégration continue.

Variables d'environnement :
- GROQ_API_KEY     : clé gratuite sur https://console.groq.com/keys ;
- REQPILOT_MODEL   : modèle Groq (par défaut openai/gpt-oss-120b) ;
- REQPILOT_RPM     : requêtes par minute autorisées (par défaut 25, sous la limite gratuite) ;
- REQPILOT_CACHE   : dossier du cache des réponses (par défaut llm_cache/ ; « off » pour le couper).

Cache : chaque réponse est enregistrée sous l'empreinte SHA-256 de (modèle, schéma, prompts). Avec
une température de 0, relancer la même analyse ne coûte plus aucun appel, et le mode « replay »
rejoue les réponses enregistrées sans clé : l'intégration continue et la démo publique montrent
ainsi de vrais résultats LLM, reproductibles, sans exposer de clé.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "openai/gpt-oss-120b"


class LLMUnavailable(RuntimeError):
    pass


class CacheMiss(LLMUnavailable):
    pass


class ResponseCache:
    """Cache disque des réponses structurées : un fichier JSON par requête, lisible et versionnable."""

    def __init__(self, folder: str | Path | None = None):
        folder = folder or os.getenv("REQPILOT_CACHE", "llm_cache")
        self.folder = None if str(folder).lower() == "off" else Path(folder)
        self.hits = 0

    @staticmethod
    def key(model: str, schema: type[BaseModel], system: str, user: str) -> str:
        blob = json.dumps([model, schema.__name__, schema.model_json_schema(), system, user], sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]

    def get(self, key: str, schema: type[T]) -> T | None:
        if self.folder is None or not (f := self.folder / f"{key}.json").is_file():
            return None
        self.hits += 1
        return schema.model_validate(json.loads(f.read_text(encoding="utf-8"))["response"])

    def put(self, key: str, schema: type[BaseModel], result: BaseModel, model: str) -> None:
        if self.folder is None:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        record = {"model": model, "schema": schema.__name__, "response": result.model_dump(mode="json")}
        (self.folder / f"{key}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")


class StructuredLLM:
    """Appelle le modèle et renvoie un objet Pydantic validé (ou lève une erreur claire)."""

    def __init__(self, model: str | None = None, rpm: int | None = None, replay: bool = False,
                 cache: ResponseCache | None = None):
        self.model_name = model or os.getenv("REQPILOT_MODEL", DEFAULT_MODEL)
        self.cache = cache or ResponseCache()
        self.replay = replay
        self.chat = None
        if replay:
            if self.cache.folder is None or not self.cache.folder.is_dir():
                raise LLMUnavailable("mode replay : aucun cache de réponses trouvé.")
        else:
            if not os.getenv("GROQ_API_KEY"):
                raise LLMUnavailable("GROQ_API_KEY absente : mode hors ligne.")
            from langchain_groq import ChatGroq

            self.chat = ChatGroq(model=self.model_name, temperature=0, max_retries=3)
        self.min_interval = 60.0 / float(rpm or os.getenv("REQPILOT_RPM", 25))
        self._last = 0.0
        self.calls = 0

    def ask(self, schema: type[T], system: str, user: str) -> T:
        key = ResponseCache.key(self.model_name, schema, system, user)
        if (cached := self.cache.get(key, schema)) is not None:
            return cached
        if self.chat is None:
            raise CacheMiss(f"réponse absente du cache ({key}) : relancer avec une clé GROQ_API_KEY.")
        result = self._call(schema, system, user)
        self.cache.put(key, schema, result, self.model_name)
        return result

    def _call(self, schema: type[T], system: str, user: str) -> T:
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
    """mode : 'offline' (jamais de LLM), 'llm' (obligatoire), 'auto' (LLM si une clé est présente),
    'replay' (réponses du cache seulement, sans clé ni réseau)."""
    if mode == "offline":
        return None
    if mode == "replay":
        return StructuredLLM(replay=True)
    load_dotenv()
    try:
        return StructuredLLM()
    except LLMUnavailable:
        if mode == "llm":
            raise
        return None
