"""API REST (FastAPI) : documentation interactive sur /docs.

    uvicorn reqpilot.api:app --reload
"""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from . import __version__
from .agents import review_requirement
from .llm import get_llm
from .models import Project, Requirement, RequirementReview
from .pipeline import analyze

app = FastAPI(title="ReqPilot", version=__version__,
              description="Revue d'exigences ADAS (qualité, cohérence, traçabilité) et tri d'anomalies.")


class RequirementIn(BaseModel):
    text: str
    id: str = "REQ"
    feature: str = ""
    asil: str = "QM"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "llm": get_llm("auto") is not None}


@app.post("/review", response_model=RequirementReview)
def review(req: RequirementIn, mode: str = "auto") -> RequirementReview:
    return review_requirement(Requirement(**req.model_dump()), get_llm(mode))


@app.post("/analyze")
def analyze_project(project: Project, mode: str = "auto") -> dict:
    return analyze(project, mode=mode).to_json()
