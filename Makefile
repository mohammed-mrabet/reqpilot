PY ?= python
export PYTHONPATH := src

.PHONY: data test lint eval eval-llm eval-replay report app api docker

data:        ## régénère les jeux de données fictifs annotés
	$(PY) scripts/make_dataset.py

test:
	$(PY) -m pytest -q

lint:
	ruff check src tests app.py scripts

eval:        ## évaluation hors ligne (règles)
	$(PY) -m reqpilot.evaluate --mode offline

eval-llm:    ## évaluation avec le LLM (GROQ_API_KEY obligatoire) ; les réponses vont dans llm_cache/
	$(PY) -m reqpilot.evaluate --mode llm

eval-replay: ## rejoue les réponses LLM enregistrées, sans clé ni réseau
	$(PY) -m reqpilot.evaluate --mode replay

report:      ## rapport HTML de démonstration
	$(PY) -m reqpilot.report data/novadrive_dev.json --eval eval/results/report_offline.md --out site/index.html

app:
	streamlit run app.py

api:
	uvicorn reqpilot.api:app --reload

docker:
	docker build -t reqpilot . && docker run --rm -p 8501:8501 reqpilot
